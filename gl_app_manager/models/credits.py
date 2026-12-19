"""Advance paid, uncollected orders to the next compatible booked event.
Payment, order lines, customer and invoices are never rewritten.
"""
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
    active=[('gl_preorder_bar_id','=',bar.id),('state','!=','cancel'),('gl_preorder_collected_at','=',False),'|',('gl_preorder_event_id.date_end','>',now),('gl_gift_pickup_requested','=',True)]
    domain=[('gl_preorder_number','!=',False)]+(['|',('gl_preorder_event_id','=',event.id),'&','&','&','|',('gl_preorder_event_id.date_end','>',now),('gl_gift_pickup_requested','=',True),('gl_preorder_bar_id','=',bar.id),('state','!=','cancel'),('gl_preorder_collected_at','=',False)] if event else active)
    number=next_number(model.search(domain).mapped('gl_preorder_number'))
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

    def _gl_preorder_is_credit(self,now=None):
        self.ensure_one()
        now=now or fields.Datetime.now()
        e=self.gl_preorder_event_id
        return bool(e and not self.gl_preorder_collected_at and (not e.active or e.kanban_state=='cancel' or (e.date_end and e.date_end<=now)) and self._gl_preorder_paid())

    @api.model
    def _cron_gl_carryover(self):
        now=fields.Datetime.now()
        c=settings(self.env)
        if not c or not c.preorder_enabled:return
        model=self.sudo()
        # Separate from FCM; works with notification permissions off.
        orders=model.search([('gl_preorder_event_id','!=',False),('gl_preorder_collected_at','=',False),('state','=','sale'),'|','|',('gl_preorder_event_id.date_end','<=',now),('gl_preorder_event_id.active','=',False),('gl_preorder_event_id.kanban_state','=','cancel')],order='id')
        for o in orders:
            self.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE SKIP LOCKED',(o.id,))
            if not self.env.cr.fetchone():continue
            o.invalidate_recordset()
            if not o._gl_preorder_is_credit(now):continue
            old=o.gl_preorder_event_id
            regs=self.env['event.registration'].sudo().search(ticket_domain(o.partner_id))
            events=regs.filtered(lambda r:r._gl_gift_ticket_valid()).mapped('event_id').filtered(lambda e:e!=old and e.active and e.kanban_state!='cancel' and not e.is_multi_slots and e.date_end and e.date_end>now and e.date_begin and e.date_begin>=old.date_begin and (e.company_id or self.env.company)==o.company_id).sorted(lambda e:(e.date_begin,e.id))
            # The next compatible event gets the credit. Don't discard or
            # replace paid products just because a different venue is booked.
            for e in events:
                bar=compatible_bar(e,o)
                if not bar:continue
                try:
                    with self.env.cr.savepoint():
                        number=allocate_pickup_number(model,e,bar,now)
                        o.write({'gl_preorder_original_event_id':(o.gl_preorder_original_event_id or old).id,
                        'gl_preorder_event_id':e.id,'gl_preorder_bar_id':bar.id,'gl_preorder_bar_name':bar.name,
                        'gl_preorder_bar_hint':bar.pickup_hint,'gl_preorder_slot':'before','gl_preorder_number':number,
                        'gl_preorder_ready':False,'gl_preorder_ready_at':False,
                        'gl_preorder_transfer_count':o.gl_preorder_transfer_count+1,'gl_preorder_transferred_at':now})
                except ValidationError:
                    _logger.warning('Groundlift: Übertragung der Vorbestellung %s derzeit nicht möglich',o.id)
                    continue
                break
