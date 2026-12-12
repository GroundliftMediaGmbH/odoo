from odoo import fields, models

class EventEvent(models.Model):
    _inherit = "event.event"

    gl_ha_power_actual_cost = fields.Float(string="HA Stromkosten IST (Quelle)", copy=False, readonly=True)
    gl_ha_power_budget_cost = fields.Float(string="HA Stromkosten SOLL (Quelle)", copy=False, readonly=True)
    gl_ha_power_actual_known = fields.Boolean(copy=False, readonly=True)
    gl_ha_power_budget_known = fields.Boolean(copy=False, readonly=True)
