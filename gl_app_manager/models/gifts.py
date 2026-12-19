"""Paid, single-use, account-bound gifts. Donor sale/invoice stays the donor's.
New admission gifts use the original Odoo ticket sale line. Legacy gifts remain redeemable.
"""
import secrets
from datetime import timedelta
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from .preorder import paid_amount, settings
from .gift_catalog import ticket_eligible

class GiftOffer(models.Model):
    _name='gl.app.gift.offer'
    _description='Groundlift App Geschenkangebot'
    _order='sequence,id'
    name=fields.Char(required=True,string='Name')
    active=fields.Boolean(default=True)
    sequence=fields.Integer(default=10)
    company_id=fields.Many2one('res.company',required=True,default=lambda self:self.env.company)
    kind=fields.Selection([('bar','Getränk / Snack / Sachgeschenk'),('ticket','Eintritt für eine Veranstaltung')],required=True,default='bar')
    product_id=fields.Many2one('product.product',required=True,ondelete='restrict',string='Verkaufsprodukt',domain="[('sale_ok','=',True)]")
    bar_id=fields.Many2one('gl.app.preorder.bar',ondelete='restrict',string='Ausgabestelle')
    ticket_id=fields.Many2one('event.event.ticket',ondelete='restrict',string='Veranstaltung / Ticketart')
    description=fields.Text(string='Beschreibung')

    def _gl_available(self,now):
        self.ensure_one()
        p=self.product_id.with_company(self.company_id)
        if not self.active or not p.active or not p.sale_ok or p.lst_price<=0 or (p.company_id and p.company_id!=self.company_id):return False
        # Separate non-event gift product; otherwise Odoo can create a second registration.
        if getattr(p,'service_tracking',False) in ('event','event_registration'):return False
        if self.kind=='bar':return bool(self.bar_id and self.bar_id.active and (not self.bar_id.company_id or self.bar_id.company_id==self.company_id))
        t=self.ticket_id;e=t.event_id
        return bool(t and e and e.active and e.kanban_state!='cancel' and not e.is_multi_slots and e.date_end and e.date_end>now and (not e.company_id or e.company_id==self.company_id)
            and not (e.seats_limited and e.seats_available<=0) and not (t.seats_limited and t.seats_available<=0)
            and not getattr(t,'is_expired',False) and not getattr(t,'is_sold_out',False)
            and not getattr(e,'event_registrations_sold_out',False)
            and p.type=='service')

    @api.constrains('kind','product_id','bar_id','ticket_id','company_id')
    def _check_gift_offer(self):
        for r in self:
            if r.product_id.company_id and r.product_id.company_id!=r.company_id:raise ValidationError('Produkt gehört zu einer anderen Firma.')
            if getattr(r.product_id,'service_tracking',False) in ('event','event_registration'):raise ValidationError('Bitte separates Geschenk-Verkaufsprodukt ohne automatische Event-Registrierung nutzen.')
            if r.kind=='bar' and (not r.bar_id or (r.bar_id.company_id and r.bar_id.company_id!=r.company_id)):raise ValidationError('Bitte gültige Ausgabestelle angeben.')
            if r.kind=='ticket' and (not r.ticket_id or r.product_id.type!='service' or (r.ticket_id.event_id.company_id and r.ticket_id.event_id.company_id!=r.company_id) or r.ticket_id.event_id.is_multi_slots):raise ValidationError('Eintrittsgeschenk: separates Dienstleistungsprodukt und Ticket einer Veranstaltung ohne Zeitslots erforderlich.')


class Settings(models.Model):
    _inherit='gl.app.settings'
    gift_enabled=fields.Boolean(default=False,string='Geschenke in der App anbieten')


class SaleOrder(models.Model):
    _inherit='sale.order'
    gl_gift_offer_id=fields.Many2one('gl.app.gift.offer',ondelete='restrict',copy=False,readonly=True,index=True)
    gl_gift_kind=fields.Selection([('bar','Getränk / Snack'),('ticket','Eintritt')],copy=False,readonly=True)
    gl_gift_native_ticket=fields.Boolean(copy=False,readonly=True,index=True,string='Regulärer Ticketverkauf als Geschenk')
    gl_gift_website_id=fields.Many2one('website',ondelete='restrict',copy=False,readonly=True,string='Geschenk-Webseite')
    gl_gift_slot_id=fields.Many2one('event.slot',ondelete='restrict',copy=False,readonly=True)
    gl_gift_free=fields.Boolean(copy=False,readonly=True,string='Kostenlose Ticketbuchung')
    gl_gift_title=fields.Char(copy=False,readonly=True)
    gl_gift_checkout_key=fields.Char(copy=False,readonly=True,index=True)
    gl_gift_token=fields.Char(copy=False,readonly=True,index=True,groups='base.group_system')
    gl_gift_recipient_id=fields.Many2one('res.partner',ondelete='restrict',copy=False,readonly=True,index=True,string='Beschenkter')
    gl_gift_claimed_at=fields.Datetime(copy=False,readonly=True)
    gl_gift_ticket_id=fields.Many2one('event.event.ticket',ondelete='restrict',copy=False,readonly=True)
    gl_gift_registration_id=fields.Many2one('event.registration',ondelete='restrict',copy=False,readonly=True)
    gl_gift_reserved_at=fields.Datetime(copy=False,readonly=True)
    gl_gift_pickup_requested=fields.Boolean(copy=False,readonly=True,index=True)
    _gl_gift_checkout_unique=models.Constraint('UNIQUE(gl_gift_checkout_key)','Dieser Geschenk-Kauf wurde bereits gestartet.')
    _gl_gift_token_unique=models.Constraint('UNIQUE(gl_gift_token)','Geschenkcode bereits vorhanden.')

    def _gl_preorder_paid(self):
        self.ensure_one()
        if self.gl_gift_kind:
            return bool(self.gl_gift_kind=='bar' and self.gl_gift_pickup_requested and self.gl_gift_recipient_id and self.gl_preorder_number and self._gl_gift_paid())
        return super()._gl_preorder_paid()

    def _gl_preorder_preparable(self,now=None):
        self.ensure_one()
        if self.gl_gift_kind:
            return bool(not self.gl_preorder_collected_at and self.gl_preorder_bar_id and self._gl_preorder_paid())
        return super()._gl_preorder_preparable(now)

    def _gl_gift_paid(self):
        self.ensure_one()
        if not self.gl_gift_kind or self.state!='sale' or self.amount_total<0:return False
        lines=self.order_line.filtered(lambda l:not l.display_type and not l.is_downpayment)
        if len(lines)!=1 or lines.product_uom_qty!=1:return False
        if self.gl_gift_native_ticket and (
            self.gl_gift_kind!='ticket' or lines.event_ticket_id!=self.gl_gift_ticket_id
            or lines.event_slot_id!=self.gl_gift_slot_id
            or lines.event_id!=self.gl_gift_ticket_id.event_id
        ):return False
        if self.invoice_ids.filtered(lambda m:m.state=='posted' and m.move_type=='out_refund'):return False
        if self.currency_id.is_zero(self.amount_total):
            return bool(self.gl_gift_native_ticket and self.gl_gift_free)
        allow_test=self.env['ir.config_parameter'].sudo().get_param('gl_app.preorder_allow_test_payments','0')=='1'
        txs=self.transaction_ids
        txs|=txs.mapped('child_transaction_ids').filtered(lambda t:t.operation=='refund')
        return self.currency_id.compare_amounts(paid_amount(txs,self.currency_id,allow_test),self.amount_total)>=0

    def _gl_gift_reserve(self,now):
        self.ensure_one()
        if self.gl_gift_kind!='ticket':return
        t=self.gl_gift_ticket_id;e=t.event_id;slot=self.gl_gift_slot_id
        if not t or not e:raise ValidationError('Veranstaltung nicht verfügbar.')
        # Serialize gift allocation. Native Odoo's registration constraint
        # also validates the actual seat, including slot quotas.
        self.env.cr.execute('UPDATE event_event SET gl_preorder_allocation_counter=COALESCE(gl_preorder_allocation_counter,0)+1 WHERE id=%s',(e.id,))
        e.invalidate_recordset();t.invalidate_recordset()
        if slot:slot.invalidate_recordset()
        r=self.gl_gift_registration_id
        reserved=bool(r and r.state=='open' and r.event_id==e and r.event_ticket_id==t and r.event_slot_id==slot and r.gl_gift_order_id==self)
        if self.gl_gift_native_ticket:
            if not ticket_eligible(t,slot,self.gl_gift_website_id,now,reserved=reserved):
                raise ValidationError('Dieses Ticket ist nicht mehr verfügbar.')
        elif not reserved and not self.gl_gift_offer_id._gl_available(now):
            raise ValidationError('Keine Plätze mehr verfügbar.')
        if reserved:
            if e.date_end<=now or not e.active or e.kanban_state=='cancel':raise ValidationError('Veranstaltung nicht mehr verfügbar.')
            return
        if r and r.state!='cancel':
            raise ValidationError('Die bestehende Ticketreservierung muss geprüft werden.')
        # Reserve a real place before handing over to the payment provider.
        # Link to native sale line at confirmation, when Odoo won't turn the
        # reservation into draft or create an additional registration.
        reg=self.env['event.registration'].sudo().create({'event_id':e.id,'event_ticket_id':t.id,'event_slot_id':slot.id or False,
            'name':'Geschenk – noch nicht eingelöst','partner_id':False,'email':False,'phone':False,
            'state':'open','gl_gift_order_id':self.id,'gl_app_purchase':bool(self.gl_gift_native_ticket)})
        self.write({'gl_gift_registration_id':reg.id,'gl_gift_reserved_at':now})

    @api.model
    def _cron_gl_gifts(self):
        now=fields.Datetime.now()
        orders=self.sudo().search([('gl_gift_kind','=','ticket'),('gl_gift_registration_id','!=',False),('gl_gift_registration_id.state','=','open')])
        for o in orders:
            self.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE SKIP LOCKED',(o.id,))
            if not self.env.cr.fetchone():continue
            o.invalidate_recordset()
            if o.gl_gift_registration_id.state!='open':continue
            if o._gl_gift_paid():continue
            live=o.transaction_ids.filtered(lambda t:t.state in ('draft','pending','authorized','done'))
            if live.filtered(lambda t:t.state in ('draft','pending','authorized')):continue
            aged=o.gl_gift_reserved_at and o.gl_gift_reserved_at<now-timedelta(minutes=30)
            if o.state=='cancel' or (aged and (o.state=='sale' or not live)):
                # Don't cancel a possible live payment. A paid but refunded
                # unused seat is cancelled, retaining the financial documents.
                o.gl_gift_registration_id.write({'state':'cancel'})


class Registration(models.Model):
    _inherit='event.registration'
    gl_gift_order_id=fields.Many2one('sale.order',ondelete='restrict',copy=False,index=True,readonly=True)
    def _gl_gift_ticket_valid(self):
        self.ensure_one()
        o=self.gl_gift_order_id
        return not o or bool(o.gl_gift_recipient_id and o.gl_gift_recipient_id==self.partner_id and o.gl_gift_registration_id==self and o._gl_gift_paid()
                             and (not getattr(o,'gl_gift_native_ticket',False) or (self.sale_order_id==o and self.sale_order_line_id and self.sale_order_line_id.event_ticket_id==o.gl_gift_ticket_id)))


    @api.constrains('active','state','event_id','event_slot_id','event_ticket_id')
    def _check_seats_availability(self):
        # Serialize actual seat changes across gift and ordinary registrations
        # while gifting is enabled. Keep the existing Odoo capacity checks;
        # do not change capacities or the standard checkout UI.
        c=settings(self.env)
        if c and c.gift_enabled and c.gift_ticket_enabled:
            events=self.filtered(lambda r:r.active and r.state in ('open','done')).mapped('event_id')
            for eid in sorted(events.ids):
                self.env.cr.execute('UPDATE event_event SET gl_preorder_allocation_counter=COALESCE(gl_preorder_allocation_counter,0)+1 WHERE id=%s',(eid,))
            events.invalidate_recordset(['seats_available','seats_reserved','seats_used'],flush=False)
            events.event_ticket_ids.invalidate_recordset(['seats_available','seats_reserved','seats_used'],flush=False)
            events.event_slot_ids.invalidate_recordset(['seats_available','seats_reserved','seats_used'],flush=False)
        return super()._check_seats_availability()

    def _synchronize_so_line_values(self, so_line):
        vals=super()._synchronize_so_line_values(so_line)
        if so_line and so_line.order_id.gl_gift_native_ticket:
            # Standard event_sale sets the purchaser as attendee; never
            # expose attendance or ticket delivery to the donor.
            vals['partner_id']=so_line.order_id.gl_gift_recipient_id.id or False
        return vals

    def _update_mail_schedulers(self):
        # Unclaimed gifts have no recipient. Regular ticket mails are unchanged.
        allowed=self.filtered(lambda r:not r.gl_gift_order_id or r.gl_gift_order_id.gl_gift_recipient_id)
        return super(Registration,allowed)._update_mail_schedulers()

    def write(self,vals):
        # Gift attendee ownership cannot be overwritten by standard sale-order
        # partner synchronization (e.g. invoice address edits).
        if vals.get('state')=='done' and any(r.gl_gift_order_id and (not r._gl_gift_ticket_valid() or not r.event_end_date or r.event_end_date<=fields.Datetime.now()) for r in self):
            raise ValidationError('Dieses Geschenk wurde noch nicht gültig angenommen oder die Zahlung ist nicht gültig.')
        if 'partner_id' in vals:
            linked=self.filtered(lambda r:r.gl_gift_order_id and r.gl_gift_order_id.gl_gift_native_ticket)
            if linked and any((r.gl_gift_order_id.gl_gift_recipient_id.id or False)!=(vals['partner_id'] or False) for r in linked):
                result=super(Registration,self-linked).write(vals)
                safe={k:v for k,v in vals.items() if k!='partner_id'}
                return (super(Registration,linked).write(safe) if safe else True) and result
        return super().write(vals)

    @api.model
    def register_attendee(self,barcode,event_id):
        # Even if an unclaimed barcode was seen in the backend, it must
        # never be usable. Claim rotates the barcode as an additional guard.
        r=self.sudo().search([('barcode','=',barcode),('gl_gift_order_id','!=',False)],limit=1)
        if r and (not r._gl_gift_ticket_valid() or not r.event_end_date or r.event_end_date<=fields.Datetime.now()):
            return {'error':'invalid_ticket'}
        return super().register_attendee(barcode,event_id)


class SaleOrderLine(models.Model):
    _inherit='sale.order.line'

    def _init_registrations(self):
        # Odoo event_sale calls this at SO confirmation, before its usual
        # auto-creation. Attach the one previously reserved attendee to the
        # real sale line instead. Normal orders follow the original method.
        gift_lines=self.filtered(lambda l:l.order_id.gl_gift_native_ticket and l.event_ticket_id)
        for line in gift_lines:
            o=line.order_id
            r=o.gl_gift_registration_id
            if (not r or r.state!='open' or r.gl_gift_order_id!=o
                    or r.event_id!=line.event_id or r.event_ticket_id!=line.event_ticket_id
                    or r.event_slot_id!=line.event_slot_id or line.product_uom_qty!=1
                    or len(o.order_line.filtered(lambda l:not l.display_type and not l.is_downpayment))!=1):
                raise ValidationError('Geschenkticket: gültige Reservierung fehlt. Bitte Groundlift kontaktieren.')
            if r.sale_order_line_id and r.sale_order_line_id!=line:
                raise ValidationError('Geschenkticket wurde bereits einem anderen Auftrag zugeordnet.')
            if not r.sale_order_line_id:
                r.sudo().write({'sale_order_line_id':line.id,'sale_order_id':o.id})
        return super(SaleOrderLine,self-gift_lines)._init_registrations()
