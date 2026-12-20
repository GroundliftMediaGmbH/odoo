from odoo import fields, models

class EventEvent(models.Model):
    _inherit = 'event.event'

    gl_service_cost_plan_source = fields.Float(copy=False, readonly=True)
    gl_service_cost_actual_source = fields.Float(copy=False, readonly=True)
    gl_service_cost_plan_known = fields.Boolean(copy=False, readonly=True)
    gl_service_cost_actual_known = fields.Boolean(copy=False, readonly=True)
    gl_service_cost_source_note = fields.Text(copy=False, readonly=True)
