"""Product credit ledger. Original paid orders remain immutable financial records."""
import logging
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from .preorder import settings, ticket_domain
from .preorder_bars import bar_menus, next_number

_logger=logging.getLogger(__name__)


def allocate_pickup_number(model,event,bar,now):
    if event:
        model.env.cr.execute('UPDATE event_event SET gl_preorder_allocation_counter=COALESCE(gl_preorder_allocation_counter,0)+1 WHERE id=%s RETURNING id',(event.id,))
        if not model.env.cr.fetchone():raise ValidationError('Veranstaltung nicht verfügbar.')
    model.env.cr.execute('UPDATE gl_app_preorder_bar SET allocation_counter=COALESCE(allocation_counter,0)+1 WHERE id=%s RETURNING id',(bar.id,))
    if not model.env.cr.fetchone():raise ValidationError('Ausgabestelle nicht verfügbar.')
    # Retain every number in the current event; for other events reserve only
    # currently live orders at this bar. Historic detached gifts cannot clog it.
    active=[('gl_preorder_number','!=',False),('gl_preorder_bar_id','=',bar.id),('state','!=','cancel'),('gl_preorder_collected_at','=',False),('gl_credit_detached','=',False),'|',('gl_preorder_event_id.date_end','>',now),('gl_gift_pickup_requested','=',True)]
    used=model.search(active).mapped('gl_preorder_number')
    if event:used+=model.search([('gl_preorder_event_id','=',event.id),('gl_preorder_number','!=',False)]).mapped('gl_preorder_number')
    pickups=model.env['gl.app.credit.pickup'].sudo()
    used+=pickups.search([('gl_preorder_bar_id','=',bar.id),('gl_preorder_event_id.date_end','>',now),('gl_preorder_collected_at','=',False),('returned_at','=',False)]).mapped('gl_preorder_number')
    if event:used+=pickups.search([('gl_preorder_event_id','=',event.id)]).mapped('gl_preorder_number')
    number=next_number(used)
    if not number:raise ValidationError('Alle Abholnummern für diese Ausgabestelle sind vergeben.')
    return number


def compatible_bar(event,order):
    wanted=set(order.order_line.filtered(lambda l:not l.display_type and not l.is_downpayment).mapped('product_id').ids)
    matches=[bar for bar,products in bar_menus(event) if wanted and wanted.issubset(set(products.ids))]
    return next((bar for bar in matches if bar==order.gl_preorder_bar_id),matches[0] if matches else None)



class SaleOrder(models.Model):
    _inherit='sale.order'
    gl_preorder_original_event_id=fields.Many2one('event.event',readonly=True,copy=False,ondelete='restrict',string='Ursprüngliche Veranstaltung')
    gl_preorder_transfer_count=fields.Integer(readonly=True,copy=False,string='Übertragungen')
    gl_preorder_transferred_at=fields.Datetime(readonly=True,copy=False,string='Zuletzt übertragen')
    gl_credit_detached=fields.Boolean(readonly=True,copy=False,index=True,string='Im Produktguthaben')
    gl_credit_returned_at=fields.Datetime(readonly=True,copy=False,string='Vom Kunden ins Guthaben zurückgelegt')

    def _gl_preorder_is_credit(self,now=None):
        self.ensure_one()
        now=now or fields.Datetime.now()
        e=self.gl_preorder_event_id
        if self.gl_preorder_collected_at:return False
        if self.gl_gift_kind=='bar':
            return bool(self.gl_gift_recipient_id and self._gl_gift_paid())
        return bool(e and (self.gl_credit_detached or self.gl_preorder_transfer_count or not e.active or e.kanban_state=='cancel' or (e.date_end and e.date_end<=now)) and self._gl_preorder_paid())

    def _gl_preorder_preparable(self,now=None):
        if self.gl_credit_detached or self._gl_preorder_is_credit(now):return False
        return super()._gl_preorder_preparable(now)

    @api.model
    def _cron_gl_carryover(self):
        # Historic auto-transfers also become credit; do not mutate paid sales.
        now=fields.Datetime.now()
        orders=self.sudo().search([('gl_credit_detached','=',False),('gl_preorder_collected_at','=',False),('state','=','sale'),'|',('gl_preorder_event_id','!=',False),('gl_gift_kind','=','bar')])
        for o in orders:
            self.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE SKIP LOCKED',(o.id,))
            if not self.env.cr.fetchone():continue
            o.invalidate_recordset()
            if o._gl_preorder_is_credit(now):o.gl_credit_detached=True


class CreditPartner(models.Model):
    _inherit='res.partner'
    gl_credit_revision=fields.Integer(default=0,copy=False,groups='base.group_system')


def lock_credit_customer(env,partner):
    # A real row update (not only a lock) forces serialization failure/retry
    # if another transaction has already changed this customer's ledger.
    env.cr.execute('UPDATE res_partner SET gl_credit_revision=COALESCE(gl_credit_revision,0)+1 WHERE id=%s RETURNING id',(partner.id,))
    if not env.cr.fetchone():raise ValidationError('Kundenkonto nicht verfügbar.')


def return_target(env,partner,company,kind,oid):
    """Only direct paid preorders and allocated product credit belonging
    to this customer/company. Gift source orders are never reassigned here."""
    model_name={'sale':'sale.order','pickup':'gl.app.credit.pickup'}.get(kind)
    if not model_name:return False
    o=env[model_name].sudo().browse(oid).exists()
    if not o or o.partner_id!=partner or o.company_id!=company:return False
    if kind=='sale' and (not o.gl_preorder_event_id or o.gl_gift_kind):return False
    return o


def can_return_to_credit(o,now):
    if not o or o.gl_preorder_collected_at or not o._gl_preorder_paid():return False
    if o._name=='gl.app.credit.pickup':
        return bool(not o.returned_at and o._reserves(now))
    if o._name!='sale.order' or o.gl_gift_kind or o.gl_credit_detached:return False
    e=o.gl_preorder_event_id
    return bool(e and e.active and e.kanban_state!='cancel' and e.date_end and e.date_end>now
                and not o._gl_preorder_is_credit(now))


def return_to_credit(env,partner,company,kind,oid):
    """Serialize with credit redemption, expiry and kitchen collection.
    Keep the paid sale and number for the audit trail; never create a new sale
    or a second credit source. A pickup release frees exactly its allocations."""
    if not return_target(env,partner,company,kind,oid):
        raise ValidationError('Diese Bestellung kann nicht zurückübertragen werden.')
    lock_credit_customer(env,partner)
    if kind=='sale':
        env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE',(oid,))
    else:
        env.cr.execute('SELECT id FROM gl_app_credit_pickup WHERE id=%s FOR UPDATE',(oid,))
    if not env.cr.fetchone():raise ValidationError('Diese Bestellung kann nicht zurückübertragen werden.')
    o=return_target(env,partner,company,kind,oid)
    if not o:raise ValidationError('Diese Bestellung kann nicht zurückübertragen werden.')
    o.invalidate_recordset()
    # Recheck ownership and actual settlement after locking. Already-collected
    # credentials cannot be converted, even from a previously opened screen.
    o=return_target(env,partner,company,kind,oid)
    now=fields.Datetime.now()
    if not o or o.gl_preorder_collected_at or not o._gl_preorder_paid():
        raise ValidationError('Diese Bestellung kann nicht zurückübertragen werden.')
    if kind=='sale' and o.gl_credit_detached or kind=='pickup' and o.returned_at:
        return False  # idempotent retry
    if not can_return_to_credit(o,now):
        raise ValidationError('Diese Bestellung kann nicht zurückübertragen werden.')
    if kind=='sale':
        o.write({'gl_credit_detached':True,'gl_credit_returned_at':now})
    else:
        o.write({'returned_at':now})
    return True


def credit_sources(env,partner,now,lock=False):
    if lock:
        lock_credit_customer(env,partner)
        model=env['gl.app.credit.pickup'].sudo()
        expired=model.search([('partner_id','=',partner.id),('gl_preorder_collected_at','=',False),('returned_at','=',False)]).filtered(lambda o:not o._reserves(now))
        expired.write({'returned_at':now})
    orders=env['sale.order'].sudo().search([('state','=','sale'),('gl_preorder_collected_at','=',False),'|','&','&',('gl_gift_kind','=',False),('gl_preorder_event_id','!=',False),('partner_id','=',partner.id),'&',('gl_gift_kind','=','bar'),('gl_gift_recipient_id','=',partner.id)],order='id')
    if lock:
        # Serialize redemption for a customer across all product sources.
        if orders:
            env.cr.execute('SELECT id FROM sale_order WHERE id IN %s ORDER BY id FOR UPDATE',(tuple(orders.ids),))
            orders.invalidate_recordset()
    return orders.filtered(lambda o:o._gl_preorder_is_credit(now))


def credit_balance(env,partner,now,lock=False):
    sources=credit_sources(env,partner,now,lock=lock)
    lines=sources.mapped('order_line').filtered(lambda l:not l.display_type and not l.is_downpayment and l.product_uom_qty>0)
    used={}
    for line in env['gl.app.credit.pickup.line'].sudo().search([('source_line_id','in',lines.ids)]):
        if line.pickup_id._reserves(now):
            used[line.source_line_id.id]=used.get(line.source_line_id.id,0)+line.quantity
    # Whole-unit products only. Existing checkout always sold integer quantities.
    return [(line,max(0,int(line.product_uom_qty)-used.get(line.id,0))) for line in lines if int(line.product_uom_qty)>used.get(line.id,0)]


def redemption_events(env,partner,now):
    regs=env['event.registration'].sudo().search(ticket_domain(partner)).filtered(lambda r:r._gl_gift_ticket_valid())
    return regs.mapped('event_id').filtered(lambda e:e.active and e.kanban_state!='cancel' and not e.is_multi_slots and e.date_end and e.date_end>now and e.date_begin and (e.date_begin>now or regs.filtered(lambda r:r.event_id==e and r.state=='done'))).sorted(lambda e:(e.date_begin,e.id))


class CreditPickup(models.Model):
    _name='gl.app.credit.pickup'
    _description='Einlösung von Getränke- und Snackguthaben'
    partner_id=fields.Many2one('res.partner',required=True,index=True,ondelete='restrict')
    company_id=fields.Many2one('res.company',required=True,index=True,ondelete='restrict')
    gl_preorder_event_id=fields.Many2one('event.event',required=True,index=True,ondelete='restrict')
    gl_preorder_bar_id=fields.Many2one('gl.app.preorder.bar',required=True,index=True,ondelete='restrict')
    gl_preorder_number=fields.Char(required=True,index=True)
    gl_preorder_bar_name=fields.Char()
    gl_preorder_bar_hint=fields.Char()
    gl_preorder_ready=fields.Boolean()
    gl_preorder_ready_at=fields.Datetime()
    gl_preorder_collected_at=fields.Datetime()
    line_ids=fields.One2many('gl.app.credit.pickup.line','pickup_id')
    checkout_key=fields.Char(required=True,index=True)
    returned_at=fields.Datetime(readonly=True,index=True)
    _unique_key=models.Constraint('UNIQUE(checkout_key)','Einlösung bereits angelegt.')
    _unique_number=models.Constraint('UNIQUE(gl_preorder_event_id,gl_preorder_number)','Abholnummer bereits vergeben.')

    @api.model
    def _cron_return_expired(self):
        now=fields.Datetime.now()
        # Freeze expired pickup allocations before event data can be reused.
        pickups=self.sudo().search([('gl_preorder_collected_at','=',False),('returned_at','=',False),'|','|',('gl_preorder_event_id.date_end','<=',now),('gl_preorder_event_id.active','=',False),('gl_preorder_event_id.kanban_state','=','cancel')])
        for partner in pickups.mapped('partner_id'):
            # Skip customers currently checking out; next cron will catch them.
            self.env.cr.execute('SELECT id FROM res_partner WHERE id=%s FOR UPDATE SKIP LOCKED',(partner.id,))
            if not self.env.cr.fetchone():continue
            lock_credit_customer(self.env,partner)
            rows=pickups.filtered(lambda o:o.partner_id==partner)
            rows.invalidate_recordset()
            rows.filtered(lambda o:not o._reserves(now) and not o.returned_at).write({'returned_at':now})


    def _reserves(self,now):
        self.ensure_one()
        e=self.gl_preorder_event_id
        return bool(self.gl_preorder_collected_at or (not self.returned_at and e.active and e.kanban_state!='cancel' and e.date_end and e.date_end>now))

    def _gl_preorder_paid(self):
        self.ensure_one()
        return bool(self.line_ids and all(l.source_line_id.order_id._gl_preorder_is_credit() and (l.source_line_id.order_id.gl_gift_recipient_id if l.source_line_id.order_id.gl_gift_kind=='bar' else l.source_line_id.order_id.partner_id)==self.partner_id for l in self.line_ids))

    def _gl_preorder_preparable(self,now=None):
        self.ensure_one()
        now=now or fields.Datetime.now()
        return bool(not self.gl_preorder_collected_at and self._reserves(now) and self._gl_preorder_paid() and self.env['event.registration'].sudo().search(ticket_domain(self.partner_id,self.gl_preorder_event_id,checked=True)).filtered(lambda r:r._gl_gift_ticket_valid()))


class CreditPickupLine(models.Model):
    _name='gl.app.credit.pickup.line'
    _description='Guthaben-Einlöseposition'
    pickup_id=fields.Many2one('gl.app.credit.pickup',required=True,ondelete='cascade',index=True)
    source_line_id=fields.Many2one('sale.order.line',required=True,ondelete='restrict',index=True)
    product_id=fields.Many2one(related='source_line_id.product_id',store=True)
    quantity=fields.Integer(required=True)
    _positive=models.Constraint('CHECK(quantity > 0)','Menge muss positiv sein.')
