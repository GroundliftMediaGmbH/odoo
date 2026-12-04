from odoo import SUPERUSER_ID, api
from odoo.addons.gl_cleverreach_newsletter.hooks import reset_delivery_safety


def migrate(cr, version):
    reset_delivery_safety(api.Environment(cr, SUPERUSER_ID, {}))
