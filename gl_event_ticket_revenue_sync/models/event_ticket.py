from odoo import fields, models


class EventTicket(models.Model):
    _inherit = 'event.event.ticket'

    gl_deal_sale_channel = fields.Selection(
        [('auto', 'Automatisch'), ('vvk', 'Vorverkauf'), ('ak', 'Abendkasse')],
        string='Verkaufskanal', default='auto',
        help='Automatisch erkennt „Abendkasse“ im Ticket- oder Produktnamen. '
             'Eigenständige POS-Ticketverkäufe zählen unabhängig davon als Abendkasse.',
    )

    def _gl_deal_is_ak(self):
        self.ensure_one()
        if self.gl_deal_sale_channel in ('vvk', 'ak'):
            return self.gl_deal_sale_channel == 'ak'
        return 'abendkasse' in ('%s %s' % (self.name or '', self.product_id.name or '')).casefold()
