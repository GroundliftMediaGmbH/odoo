from odoo import SUPERUSER_ID, api
from odoo.addons.gl_cleverreach_newsletter.hooks import reset_delivery_safety, install_spontaneous_unique_index


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Config = env['gl.cleverreach.newsletter.config'].sudo().with_context(active_test=False)
    # Delete stale local jobs/calendar entries, including legacy noncanonical
    # configurations. Never touch sent history or call the remote API.
    for config in Config.search([]):
        config._purge_expired_periodic_newsletters()
        config._purge_spontaneous_newsletters(purge_missed=True)
    install_spontaneous_unique_index(env)
    reset_delivery_safety(env)
    # Persist the new cycle anchors immediately, even though all switches are off.
    for config in Config.search([]):
        config._maintain_newsletter_schedule()
