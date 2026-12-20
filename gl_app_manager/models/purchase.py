from odoo import fields, models

class Registration(models.Model):
    _inherit='event.registration'
    gl_app_purchase=fields.Boolean(string='Groundlift Appkauf',default=False,copy=False,readonly=True,index=True,help='Über den App-Einstieg markierte Registrierung. Unmarkierte Altbestände werden für die Statistik als Web geführt.')
