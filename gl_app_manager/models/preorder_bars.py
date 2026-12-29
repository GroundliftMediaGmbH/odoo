"""Pickup locations are independent from POS configurations.

Explicit multi-bar menus replace the legacy product list. A sale order has
one immutable-at-checkout pickup location, even if a product occurs on several menus.
"""
import re
import secrets
from odoo import api, fields, models
from odoo.exceptions import ValidationError, AccessError

KITCHEN_GROUPS = ('gl_app_manager.group_app_kitchen','gl_app_manager.group_app_manager','base.group_system')
DEFAULT_BAR_XMLID = 'gl_app_manager.preorder_bar_sudhaus'
BAR_PATH = '/groundlift/app/visit'


def default_bar(env):
    return env.ref(DEFAULT_BAR_XMLID, raise_if_not_found=False)


def effective_company(event):
    return event.company_id or event.env.company


def eligible_bar(bar, company):
    return bool(bar and bar.active and (not bar.company_id or bar.company_id == company))


def eligible_products(products, company):
    # Filter in the event's company (website company can differ).
    return products.filtered(lambda p: p.active and p.sale_ok and p.type == 'consu'
        and (not p.company_id or p.company_id == company) and p.with_company(company).lst_price > 0)


def bar_menus(event):
    """Only currently orderable pairs, with no silent fallback in multi-bar mode."""
    company = effective_company(event)
    offer_mode=getattr(event,'gl_preorder_offer_mode','custom')
    if offer_mode=='off':return []
    if offer_mode=='standard':
        rows=event.env['gl.app.preorder.default.menu'].sudo().search([('company_id','=',company.id)],order='id')
        candidates=[(row.bar_id,row.product_ids) for row in rows]
    elif event.gl_preorder_bar_mode == 'multiple':
        candidates = [(row.bar_id, row.product_ids) for row in event.gl_preorder_bar_menu_ids]
    else:
        candidates = [(event.gl_preorder_bar_id or default_bar(event.env), event.gl_preorder_products)]
    result = []
    for bar, products in candidates:
        if eligible_bar(bar, company):
            items = eligible_products(products, company)
            if items:
                result.append((bar, items))
    return sorted(result, key=lambda pair: (pair[0].sequence, pair[0].name.casefold(), pair[0].id))


def menu_for_bar(event, bar_id):
    return next(((bar, items) for bar, items in bar_menus(event) if bar.id == bar_id), (None, None))


def order_bar_name(order):
    return order.gl_preorder_bar_name or order.gl_preorder_bar_id.name or 'Sudhausbar'


def ready_text(template, title, number, bar, append_location=False):
    values = {'title': title or '', 'number': number or '', 'bar': bar or ''}
    msg = re.sub(r'\{(title|number|bar)\}', lambda m: values[m.group(1)], template or '')
    if append_location and '{bar}' not in (template or ''):
        msg = 'Abholung: ' + (bar or '') + ('\n' + msg if msg else '')
    return msg


def next_number(used):
    """4 digits; preserve all numbers already allocated to this event."""
    taken=set(used)
    return next((f'{n:04d}' for n in range(1,10000) if f'{n:04d}' not in taken), None)


class PreorderBar(models.Model):
    _name = 'gl.app.preorder.bar'
    _description = 'Groundlift App Ausgabestelle'
    _order = 'sequence, name, id'

    name = fields.Char(required=True, string='Ausgabestelle', size=100)
    pickup_hint = fields.Char(string='Abholhinweis', size=250, help='Optional, z. B. links neben dem Theatereingang.')
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one('res.company', string='Unternehmen', index=True, help='Leer = gemeinsame Ausgabestelle.')
    display_key = fields.Char(default=lambda self: secrets.token_urlsafe(32), required=True, copy=False,
        readonly=True, index=True, groups='gl_app_manager.group_app_manager,gl_app_manager.group_app_kitchen,base.group_system')
    # A real row update serializes allocations across concurrent events sharing a bar.
    allocation_counter = fields.Integer(default=0, readonly=True, copy=False)
    kitchen_url = fields.Char(compute='_compute_kitchen_url', string='Zubereitungsdisplay')
    board_url = fields.Char(compute='_compute_board_url',compute_sudo=True, string='Abholanzeige (TV)', groups='gl_app_manager.group_app_manager,gl_app_manager.group_app_kitchen,base.group_system')
    _unique_display_key = models.Constraint('UNIQUE(display_key)', 'Der Display-Schlüssel muss eindeutig sein.')

    def _compute_kitchen_url(self):
        base=(self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        for bar in self:
            bar.kitchen_url = base + BAR_PATH + '/kitchen?bar_id=' + str(bar.id) if bar.id else False

    @api.depends('display_key')
    def _compute_board_url(self):
        base=(self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        for bar in self:
            bar.board_url = base + BAR_PATH + '/board/' + bar.display_key if bar.id and bar.display_key else False

    @api.constrains('name')
    def _check_name(self):
        for bar in self:
            if not (bar.name or '').strip():
                raise ValidationError('Bitte eine Bezeichnung der Ausgabestelle eingeben.')

    def action_open_kitchen(self):
        self.ensure_one()
        return {'type':'ir.actions.act_url','url':BAR_PATH+'/kitchen?bar_id='+str(self.id),'target':'new'}

    def action_open_board(self):
        self.ensure_one()
        if not any(self.env.user.has_group(g) for g in KITCHEN_GROUPS):
            raise AccessError('Nur autorisierte Mitarbeiter dürfen die Display-Adresse öffnen.')
        self.check_access('read')
        return {'type':'ir.actions.act_url','url':BAR_PATH+'/board/'+self.sudo().display_key,'target':'new'}

    def action_rotate_display_key(self):
        if not (self.env.user.has_group('gl_app_manager.group_app_manager') or self.env.user.has_group('base.group_system')):
            raise AccessError('Nur App-Manager dürfen Display-Adressen erneuern.')
        for bar in self:
            bar.write({'display_key':secrets.token_urlsafe(32)})
        return False

    def write(self, vals):
        if 'name' in vals:
            for bar in self:
                if bar.name != vals['name'] and self.env['sale.order'].sudo().search_count([
                    ('gl_preorder_bar_id','=',bar.id),('state','!=','cancel'),('gl_preorder_collected_at','=',False),
                    ('gl_preorder_event_id.date_end','>',fields.Datetime.now())],limit=1):
                    raise ValidationError('Diese Ausgabestelle hat noch offene Bestellungen. Bitte den Namen erst nach deren Abholung bzw. Veranstaltungsende ändern.')
        if 'company_id' in vals:
            # Do not silently hide orders at a display by moving an existing bar to another company.
            for bar in self:
                if (bar.company_id.id or False) != (vals['company_id'] or False) and self.env['sale.order'].sudo().search_count([('gl_preorder_bar_id','=',bar.id)],limit=1):
                    raise ValidationError('Diese Ausgabestelle hat bereits Bestellungen. Bitte eine neue Ausgabestelle für das andere Unternehmen anlegen.')
        return super().write(vals)


class PreorderMenu(models.Model):
    _name = 'gl.app.preorder.menu'
    _description = 'App-Vorbestellprodukte pro Veranstaltung und Ausgabestelle'
    _order = 'id'

    event_id = fields.Many2one('event.event', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='event_id.company_id', store=True, index=True)
    bar_id = fields.Many2one('gl.app.preorder.bar', required=True, ondelete='restrict', string='Ausgabestelle')
    product_ids = fields.Many2many('product.product','gl_app_preorder_menu_product_rel','menu_id','product_id',
        string='Produkte', domain="[('sale_ok','=',True),('type','=','consu')]")
    _unique_event_bar = models.Constraint('UNIQUE(event_id,bar_id)', 'Ausgabestelle bereits für diese Veranstaltung definiert. Bitte die Produkte in der vorhandenen Zeile ergänzen.')

    @api.constrains('event_id','bar_id')
    def _check_bar_company(self):
        for row in self:
            if row.bar_id.company_id and row.bar_id.company_id != effective_company(row.event_id):
                raise ValidationError('Die Ausgabestelle gehört zu einem anderen Unternehmen.')


class DefaultPreorderMenu(models.Model):
    _name='gl.app.preorder.default.menu'
    _description='Standardangebot für App-Vorbestellungen'
    _order='company_id,bar_id,id'
    company_id=fields.Many2one('res.company',required=True,default=lambda self:self.env.company,index=True,ondelete='cascade')
    bar_id=fields.Many2one('gl.app.preorder.bar',required=True,ondelete='restrict',string='Ausgabestelle')
    product_ids=fields.Many2many('product.product','gl_app_default_menu_product_rel','menu_id','product_id',string='Standardprodukte',domain="[('sale_ok','=',True),('type','=','consu')]")
    active=fields.Boolean(default=True)
    _unique_company_bar=models.Constraint('UNIQUE(company_id,bar_id)','Diese Ausgabestelle ist für das Unternehmen bereits definiert.')
    @api.constrains('company_id','bar_id','product_ids')
    def _check_company(self):
        for row in self:
            if row.bar_id.company_id and row.bar_id.company_id!=row.company_id:
                raise ValidationError('Die Ausgabestelle gehört zu einem anderen Unternehmen.')
            if any(p.company_id and p.company_id!=row.company_id for p in row.product_ids):
                raise ValidationError('Ein Produkt gehört zu einem anderen Unternehmen.')


class Event(models.Model):
    _inherit = 'event.event'
    gl_preorder_offer_mode=fields.Selection([('standard','Standardangebot verwenden'),('custom','Individuell für diese Veranstaltung'),('off','Keine neuen Vorbestellungen')],default='standard',required=True,copy=True,string='Getränke-/Snackangebot',help='Standardangebot aus dem App Manager; individuell: nur die hier ausgewählten Produkte und Bars. Bestehende bezahlte Bestellungen bleiben gültig.')
    gl_preorder_allocation_counter = fields.Integer(default=0, readonly=True, copy=False)
    gl_preorder_bar_mode = fields.Selection([('single','Eine Ausgabestelle'),('multiple','Produkte je Ausgabestelle')], default='single', required=True, string='Ausgabe')
    gl_preorder_bar_id = fields.Many2one('gl.app.preorder.bar', string='Ausgabestelle', ondelete='restrict',
        default=lambda self: default_bar(self.env) or False, help='Standard für die bisherige Produktliste: Sudhausbar.')
    gl_preorder_bar_menu_ids = fields.One2many('gl.app.preorder.menu','event_id',string='Ausgabestellen / Produkte',copy=True)

    @api.constrains('gl_preorder_bar_id','company_id')
    def _check_single_bar_company(self):
        for event in self:
            if event.gl_preorder_bar_id.company_id and event.gl_preorder_bar_id.company_id != effective_company(event):
                raise ValidationError('Die Ausgabestelle gehört zu einem anderen Unternehmen.')


class SaleOrder(models.Model):
    _inherit = 'sale.order'
    gl_preorder_bar_id = fields.Many2one('gl.app.preorder.bar', string='App-Ausgabestelle', ondelete='restrict', copy=False, readonly=True, index=True)
    gl_preorder_bar_name = fields.Char(string='Ausgabestelle bei Bestellung', copy=False, readonly=True)
    gl_preorder_bar_hint = fields.Char(string='Abholhinweis bei Bestellung', copy=False, readonly=True)
