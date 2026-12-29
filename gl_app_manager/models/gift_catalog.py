"""Catalog of real, public Odoo event tickets (no manual gift offers needed)."""
from odoo import fields, models


def ticket_end(event, slot=False):
    return min(event.date_end, slot.end_datetime) if slot and event.date_end and slot.end_datetime else event.date_end


def ticket_eligible(ticket, slot, website, now, reserved=False):
    """Same capacity/sale window as Odoo events, scoped to this website.
    A reserved ticket may be the last free seat; then skip only capacity.
    """
    if not ticket or not website:
        return False
    e=ticket.event_id
    p=ticket.product_id
    if not (e and e.active and e.kanban_state!='cancel' and e.website_published
            and e.website_visibility in ('public','logged_users')
            and (not e.website_id or e.website_id==website)
            and (not e.company_id or e.company_id==website.company_id)
            and e.date_begin and e.date_end and e.date_end>now
            and p and p.active and p.sale_ok and p.service_tracking=='event'
            and (not p.company_id or p.company_id==website.company_id)):
        return False
    if bool(slot)!=bool(e.is_multi_slots):
        return False
    if slot and (slot.event_id!=e or not slot.end_datetime or not slot.start_datetime or slot.end_datetime<=now):
        return False
    if not ticket.is_launched or ticket.is_expired:
        return False
    if reserved:
        return True
    # The Odoo 19 per-slot availability combines event and ticket quotas.
    available=e._get_seats_availability([(slot or False,ticket)])[0]
    return available is None or available>0


def catalog_pairs(event,website,now):
    slots=event.event_slot_ids.filtered(lambda s:s.end_datetime and s.end_datetime>now).sorted(lambda s:(s.start_datetime,s.id)) if event.is_multi_slots else [False]
    return [(t,s) for s in slots for t in event.event_ticket_ids if ticket_eligible(t,s,website,now)]


class GiftSettings(models.Model):
    _inherit='gl.app.settings'
    gift_ticket_enabled=fields.Boolean(default=True,string='Alle verfügbaren Veranstaltungstickets als Geschenk anbieten',
        help='Verwendet die regulären veröffentlichten Odoo-Veranstaltungen, Ticketarten, Preise und Kapazitäten. Keine separaten Eintrittsgeschenk-Produkte erforderlich.')
