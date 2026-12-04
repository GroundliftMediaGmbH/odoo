from odoo import SUPERUSER_ID, api
from odoo.addons.gl_cleverreach_newsletter.hooks import reset_delivery_safety, install_spontaneous_unique_index


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Config = env['gl.cleverreach.newsletter.config'].sudo().with_context(active_test=False)
    # One-time reset on upgrade, including accidental legacy configurations.
    # No remote API calls; sent history and other newsletter types are retained.
    for config in Config.search([]):
        config._purge_spontaneous_newsletters(reset=True)
    install_spontaneous_unique_index(env)
    reset_delivery_safety(env)
