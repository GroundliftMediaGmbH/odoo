"""Refresh the already opted-in calculations after the price interpretation
changes. No catalog, SO, POS or legacy-event values are repriced."""
import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    for event in env['event.event'].search([('gl_calc_deal_enabled', '=', True)]):
        try:
            with cr.savepoint():
                event.with_context(gl_calc_defer=True)._gl_sync_sale_price_total_to_studio_field()
                event._gl_calc_recalculate(refresh=False)
        except Exception:
            _logger.exception('Doordeal upgrade: refresh for event %s failed; retry via cron or manually.', event.id)
