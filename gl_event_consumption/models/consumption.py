from collections import defaultdict
from math import isfinite
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo
from odoo import api, fields, models, Command
from odoo.exceptions import UserError, AccessError, ValidationError
from odoo.tools.float_utils import float_round
from .event_tax import EVENT_GROSS_KEY


def require_operator(env):
    if not env.user.has_group('stock.group_stock_user'):
        raise AccessError('Für Strichliste und Entnahmen werden Lagerbenutzer-Rechte benötigt.')


def require_manager(env):
    if not env.user.has_group('stock.group_stock_manager'):
        raise AccessError('Nur Lagerverantwortliche dürfen diese Aktion ausführen.')


def token_check(token):
    try:
        if str(UUID(token)) != token:
            raise ValueError()
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError('Ungültige Buchungskennung.') from exc


def _legacy_tax_signature(taxes):
    return [[t.id,t.amount,t.amount_type,t.price_include,t.include_base_amount,t.has_negative_factor] for t in taxes.sorted('id')]


def tax_signature(taxes):
    # New rows also freeze the children of tax groups and their order. Old rows
    # keep their original snapshot format; no data migration or reset.
    return {'version': 2, 'taxes': _legacy_tax_signature(taxes),
            'effective': [[t.id,t.amount,t.amount_type,t.price_include,t.include_base_amount,
                           t.has_negative_factor,t.sequence,t.is_base_affected]
                          for t in taxes.flatten_taxes_hierarchy()]}


def tax_signature_matches(taxes, saved):
    return (_legacy_tax_signature(taxes) if isinstance(saved, list) else tax_signature(taxes)) == saved



def invoice_unit_price(taxes, product, currency, mode, net_unit, gross_unit):
    """Find the native invoice input for the frozen target unit amount.

    Odoo's normal tax engine handles included/excluded, groups, division,
    fixed and cascading taxes. The usual tax functions are affine in price;
    check the result rather than assuming a tax rate or dropping any tax.
    Only the existing GL simple-tax case uses its fixed-gross computation key.
    """
    target = gross_unit if mode == 'gross' else net_unit
    if not taxes:
        return target, {}
    key = 'total_included' if mode == 'gross' else 'total_excluded'
    def evaluate(price):
        return taxes._get_tax_details(
            price, 1.0, precision_rounding=currency.rounding,
            rounding_method='round_globally', product=product,
            special_mode=False, product_uom=product.uom_id,
        )[key]
    # Use two well-separated inputs to reduce floating-point cancellation.
    base, high = evaluate(0.0), evaluate(100.0)
    slope = (high - base) / 100.0
    if not all(isfinite(x) for x in (base, high, slope)) or abs(slope) < 1e-10:
        raise ValueError('Der Steuerbetrag lässt keine eindeutige Preisberechnung zu.')
    price = (target - base) / slope
    if not isfinite(price) or price < -1e-8:
        raise ValueError('Der gespeicherte Preis liegt unter dem durch die Steuern erforderlichen Mindestbetrag.')
    price = max(0.0, price)
    calculated = evaluate(price)
    if not isfinite(calculated) or abs(calculated - target) > 1e-6:
        raise ValueError('Die Odoo-Steuerberechnung kann den gespeicherten Einzelpreis nicht exakt abbilden.')
    extra = {}
    if (mode == 'gross' and len(taxes) == 1 and taxes.amount_type == 'percent'
            and taxes.amount >= 0 and not taxes.price_include
            and not taxes.include_base_amount and not taxes.has_negative_factor):
        extra = {'computation_key': 'gl_pos_fixed_gross_v1'}
    elif mode == 'gross':
        leaf = taxes.flatten_taxes_hierarchy()
        if (len(leaf) == 1 and leaf.amount_type == 'percent' and leaf.amount >= 0
                and not leaf.price_include and not leaf.has_negative_factor
                and abs(price * (1 + leaf.amount / 100) - target) <= 0.00001):
            extra = {'computation_key': EVENT_GROSS_KEY}
    return price, extra


class Settings(models.Model):
    _name = 'gl.consume.config'
    _description = 'Strichliste – Einrichtung'
    _check_company_auto = True
    name = fields.Char(required=True, default='Sudhaus')
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda s:s.env.company)
    pos_id = fields.Many2one('pos.config', required=True, check_company=True, ondelete='restrict', string='Kasse')
    source_id = fields.Many2one('stock.location', required=True, check_company=True, ondelete='restrict', string='Bestandslager', domain="[('usage','=','internal'),('company_id','=',company_id)]")
    internal_id = fields.Many2one('stock.location', required=True, check_company=True, ondelete='restrict', string='Virtueller Eigenverbrauch', domain="[('usage','=','inventory'),('company_id','=',company_id)]")
    category_ids = fields.Many2many('pos.category', string='Erlaubte POS-Kategorien', required=True)
    _unique_pos = models.Constraint('UNIQUE(pos_id)', 'Für diese Kasse gibt es bereits eine Einrichtung.')

    @api.constrains('source_id','internal_id','company_id','category_ids','pos_id')
    def _validate(self):
        for r in self:
            if r.source_id.usage != 'internal' or r.internal_id.usage != 'inventory' or r.source_id.company_id != r.company_id or r.internal_id.company_id != r.company_id or r.pos_id.company_id != r.company_id or not r.category_ids:
                raise ValidationError('Bitte Lagerorte derselben Firma und die Getränke-/Snackkategorien auswählen.')
            if r.pos_id.currency_id != r.company_id.currency_id:
                raise ValidationError('Nur Kassen in Firmenwährung werden unterstützt.')

    def _products(self):
        self.ensure_one()
        cats = self.env['pos.category'].search([('id','child_of',self.category_ids.ids)])
        if self.pos_id.limit_categories:
            cats &= self.env['pos.category'].search([('id','child_of',self.pos_id.iface_available_categ_ids.ids)])
        return self.env['product.product'].search([('available_in_pos','=',True),('sale_ok','=',True),('type','=','consu'),('company_id','in',[False,self.company_id.id]),('pos_categ_ids','in',cats.ids)], order='name,id')

    def _price(self, product, order=False):
        self.ensure_one()
        company = self.company_id
        currency = company.currency_id
        p = product.with_company(company)
        pricelist = self.pos_id.pricelist_id if self.pos_id.use_pricelist else False
        raw = pricelist._get_product_price(p, 1.0, currency=currency) if pricelist else p.lst_price
        taxes = p.taxes_id._filter_taxes_by_company(company)
        managed = p.product_tmpl_id.gl_gross_price_managed
        # GROUNDLIFT stores the authoritative catalog price as gross and list_price as exact net.
        basis = 'total_excluded' if managed else False
        source = taxes._get_tax_details(raw,1.0,precision_rounding=currency.rounding,rounding_method='round_globally',product=p,special_mode=basis)
        if order and order.fiscal_position_id:
            taxes = order.fiscal_position_id.map_tax(taxes)
            details = taxes._get_tax_details(source['total_excluded'],1.0,precision_rounding=currency.rounding,rounding_method='round_globally',product=p,special_mode='total_excluded')
        else:
            details = source
        return currency.round(details['total_excluded']), currency.round(details['total_included']), taxes

    def write(self, vals):
        if set(vals) & {'source_id','internal_id','company_id','pos_id','category_ids','active'}:
            for config in self:
                self.env.cr.execute('SELECT id FROM gl_consume_config WHERE id=%s FOR UPDATE',[config.id])
                if self.env['gl.consume.event'].search_count([('config_id','=',config.id),('state','=','open')]):
                    raise UserError('Während einer laufenden Strichliste kann die Einrichtung nicht geändert werden.')
        return super().write(vals)

    def _components(self, product, qty):
        self.ensure_one()
        p = product.with_company(self.company_id)
        # Read only BOM data after validating the allowed POS product. Operators need no MRP admin rights.
        bom = self.env['mrp.bom'].sudo().with_company(self.company_id)._bom_find(p.sudo(), company_id=self.company_id.id,bom_type='phantom')[p.sudo()]
        if bom:
            factor = p.uom_id._compute_quantity(qty,bom.product_uom_id,round=False)/bom.product_qty
            _, leaves = bom.explode(p.sudo(),factor)
            amounts = defaultdict(float)
            for leaf, data in leaves:
                component = leaf.product_id
                amounts[component.id] += leaf.product_uom_id._compute_quantity(data['qty'],component.uom_id,round=False)
        else:
            amounts = {p.id:qty}
        result = []
        for pid, amount in sorted(amounts.items()):
            comp = self.env['product.product'].browse(pid).with_company(self.company_id)
            if not comp.is_storable or comp.tracking != 'none' or (comp.company_id and comp.company_id != self.company_id):
                raise UserError('%s: Bitte Bestandsverfolgung bzw. eine lagergeführte, chargenfreie Kit-Stückliste einrichten.' % comp.display_name)
            rounded = float_round(amount,precision_rounding=comp.uom_id.rounding)
            if amount <= 0 or abs(rounded-amount)>max(1e-10,comp.uom_id.rounding*1e-8):
                raise UserError('%s: Rezeptmenge passt nicht zur Einheit/Rundung.' % comp.display_name)
            # Standard cost snapshot, not sale price. Read cost only for authorized stock users.
            result.append((comp,rounded,comp.sudo().standard_price))
        if not result:
            raise UserError('Leere Stückliste.')
        return result

    def _book(self, components, destination, origin, partner=False):
        self.ensure_one()
        require_operator(self.env)
        self._validate()
        company = self.company_id
        if destination.usage not in ('customer','inventory') or destination.company_id and destination.company_id != company:
            raise UserError('Ungültiger Verbrauchslagerort.')
        # Standalone native stock moves. No procurement, POS order or sale line is created.
        Move = self.env['stock.move'].with_company(company)
        moves = Move.create([{'company_id':company.id,'product_id':p.id,'product_uom':p.uom_id.id,'product_uom_qty':qty,'location_id':self.source_id.id,'location_dest_id':destination.id,'origin':origin,'partner_id':partner.id if partner else False,'procure_method':'make_to_stock','gl_consume_kind':'internal' if destination.usage=='inventory' else 'event'} for p,qty,cost in components])
        # Components are already exploded; no second kit expansion should occur.
        confirmed = moves._action_confirm(merge=False)
        if set(confirmed.ids)!=set(moves.ids) or any(m.state in ('done','cancel') for m in moves):
            raise UserError('Eine Lagerregel hat die Verbrauchsbuchung verändert. Buchung abgebrochen.')
        moves.move_line_ids.unlink()
        self.env['stock.move.line'].with_company(company).create([{'move_id':m.id,'company_id':company.id,'product_id':m.product_id.id,'product_uom_id':m.product_uom.id,'location_id':self.source_id.id,'location_dest_id':destination.id,'quantity':m.product_uom_qty,'picked':True} for m in moves])
        moves.picked = True
        moves._action_done(cancel_backorder=True)
        if any(m.state!='done' for m in moves):
            raise UserError('Lagerabgang nicht vollständig gebucht.')
        return moves

    def _take(self, product, token):
        self.ensure_one(); require_operator(self.env); token_check(token)
        # Serialize retries for the same configuration. Unique constraint is a second guard.
        self.env.cr.execute('SELECT id FROM gl_consume_config WHERE id=%s FOR UPDATE',[self.id])
        self.invalidate_recordset()
        Log = self.env['gl.consume.log']
        old = Log.search([('token','=',token)],limit=1)
        if old:
            if old.config_id!=self or old.product_id!=product or old.kind!='internal' or old.user_id!=self.env.user:
                raise UserError('Buchungskennung bereits vergeben.')
            return old
        if not self.active or product not in self._products():
            raise UserError('Produkt nicht für diese Entnahme freigegeben.')
        components = self._components(product,1)
        moves = self._book(components,self.internal_id,'GL Eigenverbrauch – '+product.display_name)
        return Log._record(self,product,token,'internal',1,components=components,moves=moves)


class Event(models.Model):
    _name = 'gl.consume.event'
    _description = 'Digitale Strichliste'
    _order = 'id desc'
    _check_company_auto = True
    name = fields.Char(required=True, readonly=True)
    project_id = fields.Many2one('project.project', required=True, ondelete='restrict', check_company=True, readonly=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda s:s.env.company, readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    config_id = fields.Many2one('gl.consume.config', required=True, check_company=True, ondelete='restrict', string='Kassenkonfiguration')
    order_id = fields.Many2one('sale.order', check_company=True, ondelete='restrict', string='Angebot / Auftrag')
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False, ondelete='restrict', check_company=True)
    target_invoice_id = fields.Many2one('account.move', check_company=True, string='Rechnungsentwurf', domain="[('move_type','=','out_invoice'),('state','=','draft'),('company_id','=',company_id)]")
    mode = fields.Selection([('net','Verbrauch netto'),('gross','Verbrauch brutto'),('flat','Pauschale')], default='gross', required=True)
    state = fields.Selection([('draft','Einrichtung'),('open','Laufend'),('closed','Abgeschlossen')], default='draft', required=True, readonly=True)
    persons = fields.Integer(string='Personen')
    flat_price = fields.Monetary(string='Pauschale pro Person')
    line_ids = fields.One2many('gl.consume.line','event_id', readonly=True)
    log_ids = fields.One2many('gl.consume.log','event_id', readonly=True)
    net_total = fields.Monetary(compute='_totals',store=True,string='Warenwert netto')
    gross_total = fields.Monetary(compute='_totals',store=True,string='Warenwert brutto')
    cost_total = fields.Monetary(compute='_totals',store=True,string='Wareneinsatz')
    flat_total = fields.Monetary(compute='_totals',store=True,string='Vereinbarte Pauschale')
    closed_at = fields.Datetime(readonly=True)
    closed_by = fields.Many2one('res.users',readonly=True)
    _unique_project = models.Constraint('UNIQUE(project_id)','Dieses Projekt besitzt bereits eine Strichliste.')

    @api.depends('line_ids.qty','line_ids.net_unit','line_ids.gross_unit','line_ids.cost','persons','flat_price')
    def _totals(self):
        for e in self:
            e.net_total = sum(l.qty*l.net_unit for l in e.line_ids)
            e.gross_total = sum(l.qty*l.gross_unit for l in e.line_ids)
            e.cost_total = sum(e.line_ids.mapped('cost'))
            e.flat_total = e.persons*e.flat_price

    def _lock(self):
        self.ensure_one()
        self.env.cr.execute('SELECT id FROM gl_consume_event WHERE id=%s FOR UPDATE',[self.id])
        self.invalidate_recordset()

    def _check_operator(self):
        self.ensure_one(); require_operator(self.env); self.check_access('read'); self.project_id.check_access('read')
        if self.company_id != self.env.company:
            raise AccessError('Bitte zuerst die passende Firma aktivieren.')

    @api.model_create_multi
    def create(self, vals_list):
        require_manager(self.env)
        for vals in vals_list:
            project = self.env['project.project'].browse(vals.get('project_id')).exists()
            project.ensure_one(); project.check_access('write')
            vals.update(name=project.name,company_id=(project.company_id or self.env.company).id,state='draft')
            if set(vals)&{'line_ids','log_ids','invoice_id','closed_at','closed_by','net_total','gross_total','cost_total','flat_total'}:
                raise AccessError('Verbrauchsprotokoll kann nicht manuell angelegt werden.')
        return super().create(vals_list)

    def write(self, vals):
        require_manager(self.env)
        for e in self:
            e._lock()
            if set(vals)-({'target_invoice_id'} if e.state=='closed' else {'config_id','order_id','mode','persons','flat_price','target_invoice_id'} if e.state=='draft' else set()):
                raise UserError('Die Strichliste ist bereits aktiviert. Historie und Preise bleiben unverändert.')
        return super().write(vals)

    def unlink(self):
        raise UserError('Strichlisten bleiben zur Nachvollziehbarkeit erhalten.')

    def action_start(self):
        require_manager(self.env); self.ensure_one(); self._check_operator(); self._lock()
        if self.state!='draft': raise UserError('Bereits aktiviert.')
        self.env.cr.execute('SELECT id FROM gl_consume_config WHERE id=%s FOR UPDATE',[self.config_id.id])
        self.config_id.invalidate_recordset()
        if not self.config_id.active or self.config_id.company_id!=self.company_id: raise UserError('Kassenkonfiguration prüfen.')
        self.config_id._validate()
        if self.mode!='flat' and not self.order_id: raise UserError('Bitte ein Angebot auswählen.')
        if self.order_id:
            self.order_id.check_access('read')
            if self.order_id.state=='cancel' or self.order_id.currency_id!=self.currency_id or (self.project_id.partner_id and self.project_id.partner_id.commercial_partner_id!=self.order_id.partner_id.commercial_partner_id):
                raise UserError('Angebot, Kunde und Währung müssen zum Projekt passen.')
        if self.mode=='flat' and (self.persons<=0 or self.flat_price<0): raise UserError('Personenzahl und Pauschale prüfen.')
        super(Event,self).write({'state':'open'})
        return self.action_screen()

    def action_screen(self):
        self._check_operator()
        return {'type':'ir.actions.act_url','url':'/gl-consume/event/%d'%self.id,'target':'new'}

    def _tap(self, product, delta, token):
        self._check_operator(); token_check(token); self._lock()
        Log = self.env['gl.consume.log']
        old = Log.search([('token','=',token)],limit=1)
        if old:
            if old.event_id!=self or old.product_id!=product or old.qty!=delta or old.user_id!=self.env.user: raise UserError('Buchungskennung bereits vergeben.')
            return
        if self.state!='open' or type(delta) is not int or not (delta == 1 or -100000 <= delta <= -1): raise UserError('Strichliste nicht offen oder Menge ungültig.')
        line = self.line_ids.filtered(lambda l:l.product_id==product)
        if delta>0 and product not in self.config_id._products(): raise UserError('Produkt nicht freigegeben.')
        if not line:
            if delta<0: raise UserError('Menge ist bereits null.')
            # Validate recipe now, then freeze component recipe and cost when first selected.
            comp = self.config_id._components(product,1)
            net,gross,taxes = self.config_id._price(product,self.order_id.sudo() if self.order_id else False)
            line = self.env['gl.consume.line'].sudo().create({'event_id':self.id,'product_id':product.id,'label':product.display_name,'net_unit':net,'gross_unit':gross,'tax_ids':[Command.set(taxes.ids)],'tax_signature':tax_signature(taxes),'recipe':[{'id':p.id,'qty':q,'cost':c} for p,q,c in comp]})
        if not 0 <= line.qty+delta <= 100000: raise UserError('Menge außerhalb des zulässigen Bereichs.')
        line.sudo().write({'qty':line.qty+delta})
        Log._record(self.config_id,product,token,'event',delta,event=self)
        self.invalidate_recordset()

    def action_close(self):
        self._check_operator(); require_manager(self.env); self._lock()
        if self.state=='closed': return True
        if self.state!='open': raise UserError('Strichliste zunächst aktivieren.')
        lines = self.line_ids.filtered(lambda l:l.qty>0)
        if not lines: raise UserError('Keine Getränke erfasst.')
        partner = self.order_id.sudo().partner_shipping_id if self.order_id else self.project_id.partner_id
        dest = partner.with_company(self.company_id).property_stock_customer if partner else self.env.ref('stock.stock_location_customers')
        totals=defaultdict(float); costs={}
        for line in lines:
            for c in line.recipe:
                p=self.env['product.product'].browse(c['id']).exists()
                if not p or not p.is_storable or p.tracking!='none' or p.company_id and p.company_id!=self.company_id: raise UserError('Rezeptbestandteil wurde geändert; bitte Lagerverantwortlichen kontaktieren.')
                totals[p.id]+=c['qty']*line.qty; costs[p.id]=c['cost']
        components=[(self.env['product.product'].browse(pid),q,costs[pid]) for pid,q in sorted(totals.items())]
        moves=self.config_id._book(components,dest,'GL Strichliste – '+self.name,partner)
        for line in lines:
            line.sudo().write({'cost':sum(c['qty']*c['cost']*line.qty for c in line.recipe),'move_ids':[Command.set(moves.filtered(lambda m:m.product_id.id in [c['id'] for c in line.recipe]).ids)]})
        super(Event,self).write({'state':'closed','closed_at':fields.Datetime.now(),'closed_by':self.env.uid})
        return True

    def action_transfer(self):
        require_manager(self.env); self._check_operator(); self._lock()
        if self.invoice_id:
            raise UserError('Diese Strichliste wurde bereits in die Rechnung %s übernommen. Eine zweite Übernahme ist nicht möglich.' % self.invoice_id.display_name)
        if self.state != 'closed':
            raise UserError('Bitte zuerst die Veranstaltung abschließen. Erst danach kann die Strichliste in die Rechnung übernommen werden.')
        if self.mode == 'flat':
            raise UserError('Bei einer Getränkepauschale wird der Verbrauch nur intern gespeichert. Es werden keine zusätzlichen Getränke berechnet.')
        order=self.order_id
        if not order: raise UserError('Bitte zuerst das zugehörige Angebot bzw. den Verkaufsauftrag in der Strichliste hinterlegen.')
        order.check_access('read')
        inv=self.target_invoice_id
        if not inv:
            choices=order.invoice_ids.filtered(lambda m:m.state=='draft' and m.move_type=='out_invoice')
            if len(choices)!=1: raise UserError('Für den Auftrag %s wurden %s passende Rechnungsentwürfe gefunden. Bitte aus dem Auftrag eine Rechnung erstellen bzw. den gewünschten Entwurf im Feld Rechnungsentwurf auswählen.' % (order.display_name, len(choices)))
            inv=choices
        inv.check_access('write')
        self.env.cr.execute('SELECT id FROM account_move WHERE id=%s FOR UPDATE',[inv.id]); inv.invalidate_recordset()
        if inv not in order.invoice_ids or inv.state!='draft' or inv.move_type!='out_invoice' or inv.currency_id!=self.currency_id or inv.company_id!=self.company_id or inv.partner_id.commercial_partner_id!=order.partner_id.commercial_partner_id or inv.fiscal_position_id!=order.fiscal_position_id:
            raise UserError('Rechnung muss ein passender Entwurf aus dem ausgewählten Auftrag sein.')
        lines=self.line_ids.filtered(lambda l:l.qty>0)
        if inv.invoice_line_ids.filtered(lambda l:l.gl_consume_event_id==self): raise UserError('Strichliste bereits in Rechnung enthalten.')
        before=inv.amount_total if self.mode=='gross' else inv.amount_untaxed
        vals=[Command.create({'display_type':'line_section','name':'Getränkeverbrauch – '+self.name})]
        for l in lines:
            taxes=l.tax_ids
            if not tax_signature_matches(taxes, l.tax_signature):
                raise UserError('Die Steuerdefinition für „%s“ hat sich seit der Erfassung geändert (aktuell: %s). Bitte die Buchhaltung prüfen lassen. Es wurden keine Rechnungspositionen übernommen.' % (l.label, ', '.join(taxes.mapped('display_name')) or 'keine'))
            try:
                price, extra = invoice_unit_price(taxes, l.product_id, self.currency_id,
                                                  self.mode, l.net_unit, l.gross_unit)
            except (ValueError, ArithmeticError) as exc:
                raise UserError(
                    'Die Rechnungsposition „%s“ konnte nicht berechnet werden.\n'
                    'Menge: %s · Gespeichert: %.2f netto / %.2f brutto %s\n'
                    'Odoo-Steuern: %s\nGrund: %s\n'
                    'Bitte diese Produktsteuern prüfen. Rechnung und Strichliste wurden nicht geändert; '
                    'der bereits gebuchte Warenabgang bleibt bestehen.' % (
                        l.label, l.qty, l.net_unit, l.gross_unit, self.currency_id.name,
                        ', '.join(taxes.mapped('display_name')) or 'keine', str(exc))) from exc
            vals.append(Command.create({'product_id':l.product_id.id,'name':l.label,'quantity':l.qty,'product_uom_id':l.product_id.uom_id.id,'price_unit':price,'discount':0,'tax_ids':[Command.set(taxes.ids)],'extra_tax_data':extra,'gl_consume_event_id':self.id}))
        with self.env.cr.savepoint():
            inv.write({'invoice_line_ids':vals})
            actual=(inv.amount_total if self.mode=='gross' else inv.amount_untaxed)-before
            expected=self.gross_total if self.mode=='gross' else self.net_total
            if self.currency_id.compare_amounts(actual,expected)!=0:
                details = '\n'.join('%s × %s: %s' % (l.qty, l.label, ', '.join(l.tax_ids.mapped('display_name')) or 'keine Steuer') for l in lines)
                raise UserError('Die berechnete Rechnungssumme stimmt nicht mit der Strichliste überein.\n'
                                'Abrechnungsart: %s\nErwarteter Mehrbetrag: %.2f %s\n'
                                'Von Odoo berechneter Mehrbetrag: %.2f %s\nAbweichung: %+.2f %s\n\n'
                                'Betroffene Positionen und Steuern:\n%s\n\n'
                                'Keine Übernahme erfolgt. Die Rechnung bleibt unverändert. '
                                'Der bereits gebuchte Lagerabgang bleibt bestehen. Bitte die Preis- und Steuerrundung prüfen.' % (
                                    'Brutto' if self.mode == 'gross' else 'Netto', expected, self.currency_id.name,
                                    actual, self.currency_id.name, actual-expected, self.currency_id.name, details))
            super(Event,self).write({'invoice_id':inv.id,'target_invoice_id':inv.id})
        return {'type':'ir.actions.act_window','res_model':'account.move','res_id':inv.id,'view_mode':'form','target':'current'}


class Line(models.Model):
    _name='gl.consume.line'
    _description='Strichlistenposition'
    event_id=fields.Many2one('gl.consume.event',required=True,ondelete='restrict',index=True)
    company_id=fields.Many2one(related='event_id.company_id',store=True,index=True)
    currency_id=fields.Many2one(related='company_id.currency_id')
    product_id=fields.Many2one('product.product',required=True,ondelete='restrict')
    label=fields.Char(required=True)
    qty=fields.Integer(default=0,string='Menge')
    net_unit=fields.Monetary(string='Netto / Stück')
    gross_unit=fields.Monetary(string='Brutto / Stück')
    cost=fields.Monetary(string='Wareneinsatz')
    tax_ids=fields.Many2many('account.tax')
    recipe=fields.Json(readonly=True)
    tax_signature=fields.Json(readonly=True)
    move_ids=fields.Many2many('stock.move',readonly=True)
    _unique_product=models.Constraint('UNIQUE(event_id,product_id)','Produkt bereits in Strichliste.')
    _positive=models.Constraint('CHECK(qty >= 0)','Menge darf nicht negativ sein.')


class Log(models.Model):
    _name='gl.consume.log'
    _description='Verbrauchsprotokoll'
    _order='id desc'
    company_id=fields.Many2one('res.company',required=True,index=True)
    currency_id=fields.Many2one(related='company_id.currency_id')
    config_id=fields.Many2one('gl.consume.config',required=True,ondelete='restrict')
    event_id=fields.Many2one('gl.consume.event',ondelete='restrict',index=True)
    product_id=fields.Many2one('product.product',required=True,ondelete='restrict')
    user_id=fields.Many2one('res.users',required=True)
    token=fields.Char(required=True,copy=False,index=True)
    kind=fields.Selection([('internal','Eigenverbrauch'),('event','Strichliste')],required=True,index=True)
    qty=fields.Integer(required=True,string='Menge')
    cost=fields.Monetary(string='Einstandswert')
    booked_at=fields.Datetime(required=True,index=True)
    month=fields.Char(required=True,index=True,string='Monat (Berlin)')
    recipe=fields.Json(readonly=True)
    move_ids=fields.Many2many('stock.move',readonly=True)
    _unique_token=models.Constraint('UNIQUE(token)','Buchung bereits vorhanden.')

    @api.model
    def _record(self,config,product,token,kind,qty,event=False,components=(),moves=False):
        now=fields.Datetime.now()
        month=now.replace(tzinfo=ZoneInfo('UTC')).astimezone(ZoneInfo('Europe/Berlin')).strftime('%Y-%m')
        return self.sudo().create({'company_id':config.company_id.id,'config_id':config.id,'event_id':event.id if event else False,'product_id':product.id,'user_id':self.env.uid,'token':token,'kind':kind,'qty':qty,'booked_at':now,'month':month,'cost':sum(q*c for p,q,c in components),'recipe':[{'id':p.id,'qty':q,'cost':c} for p,q,c in components],'move_ids':[Command.set(moves.ids if moves else [])]})


class Project(models.Model):
    _inherit='project.project'
    gl_consume_event_ids=fields.One2many('gl.consume.event','project_id',string='Strichliste')
    def action_gl_consume(self):
        self.ensure_one(); require_manager(self.env); self.check_access('write')
        self.env.cr.execute('SELECT id FROM project_project WHERE id=%s FOR UPDATE',[self.id])
        self.invalidate_recordset(['gl_consume_event_ids'])
        event=self.gl_consume_event_ids
        if not event:
            config=self.env['gl.consume.config'].search([('company_id','=',(self.company_id or self.env.company).id)],limit=1)
            if not config: raise UserError('Bitte zuerst unter Strichliste → Einrichtung eine Kassenkonfiguration anlegen.')
            event=self.env['gl.consume.event'].create({'project_id':self.id,'config_id':config.id})
        return {'type':'ir.actions.act_window','res_model':'gl.consume.event','res_id':event.id,'view_mode':'form','target':'current'}


class InvoiceLine(models.Model):
    _inherit='account.move.line'
    gl_consume_event_id=fields.Many2one('gl.consume.event',copy=False,ondelete='restrict',readonly=True,index=True)


class StockMove(models.Model):
    _inherit='stock.move'
    gl_consume_kind=fields.Selection([('internal','Eigenverbrauch'),('event','Strichliste')],copy=False,index=True,readonly=True)


class InventoryLine(models.Model):
    _inherit='gl.inventory.line'
    gl_event_consumed=fields.Float(string='Events',compute='_gl_consumed',digits='Product Unit')
    gl_internal_consumed=fields.Float(string='Eigenverbrauch',compute='_gl_consumed',digits='Product Unit')

    @api.depends('product_id','location_id','company_id','period_start','boundary_move_ids')
    def _gl_consumed(self):
        groups=defaultdict(lambda:self.browse())
        for row in self:
            row.gl_event_consumed=row.gl_internal_consumed=0.0
            if row.product_id and row.location_id and row.period_start:
                groups[(row.company_id.id,row.location_id.id,row.period_start)] |= row
        for (company,location,start),rows in groups.items():
            base=[('company_id','=',company),('state','=','done'),('product_id','in',rows.product_id.ids),('move_id.date','>=',start),('move_id','not in',rows.boundary_move_ids.ids)]
            for kind,field in [('event','gl_event_consumed'),('internal','gl_internal_consumed')]:
                domain=base+[('move_id.gl_consume_kind','=',kind),('location_id','=',location),('location_dest_id','!=',location)]
                vals={p.id:q or 0 for p,q in self.env['stock.move.line']._read_group(domain,['product_id'],['quantity_product_uom:sum'])}
                for row in rows: row[field]=vals.get(row.product_id.id,0)
