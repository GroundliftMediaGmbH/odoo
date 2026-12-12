import logging
_logger=logging.getLogger(__name__)
from odoo import api, models

class PosOrder(models.Model):
    _inherit = 'pos.order'

    @api.model
    def sync_from_ui(self, orders):
        result = super().sync_from_ui(orders)
        ids = [row['id'] for row in result.get('pos.order', []) if row.get('id')]
        records = self.sudo().browse(ids).exists()
        lines = records.lines
        events = lines.event_ticket_id.event_id | lines.refunded_orderline_id.event_ticket_id.event_id
        if events:
            try:
                with self.env.cr.savepoint():
                    events._gl_sync_sale_price_total_to_studio_field()
            except Exception:
                _logger.exception("Ticketumsatz-Sync fehlgeschlagen; Cron wiederholt die Aktualisierung")
        return result
