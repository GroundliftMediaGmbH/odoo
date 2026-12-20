"""Fail-closed initialisation. No external API calls are made here."""
import logging

from .safety import RELEASE_PARAMETER, RELEASE_REVISION, CANONICAL_PARAMETER, TYPE_SWITCHES


_logger = logging.getLogger(__name__)

def reset_delivery_safety(env):
    Config = env['gl.cleverreach.newsletter.config'].sudo().with_context(active_test=False)
    params = env['ir.config_parameter'].sudo()
    params.set_param(RELEASE_PARAMETER, False)
    primary = Config._canonical_config(create_if_missing=True)
    params.set_param(CANONICAL_PARAMETER, str(primary.id))
    configs = Config.search([])
    silent = dict(tracking_disable=True, mail_notrack=True, gl_auto_render=True,
                  gl_cr_skip_schedule_rebuild=True, gl_cr_reset_delivery=True)
    for config in configs:
        group = config._test_recipient_group()
        config.with_context(**silent).write({
            'active': False,
            **{field: False for field in TYPE_SWITCHES.values()},
            'test_recipient_only': True,
            'recipient_group_id': group.id or False,
            'biweekly_recipient_group_id': False,
            'weekly_recipient_group_id': False,
            'spontaneous_recipient_group_id': False,
            'auto_push_to_cleverreach': False,
            'remote_watchdog_active': False,
        })
        jobs = env['gl.cleverreach.newsletter.job'].sudo().search([
            ('config_id', '=', config.id), ('state', '!=', 'sent'),
        ])
        jobs.with_context(**silent).write({
            'group_id': group.id or False,
            'cleverreach_mailing_id': False,
            'cleverreach_mailing_group': False,
            'cleverreach_response': False,
        })
        # Do not destroy HTML, content keys, queue links, dates or sent history.
        # Retired slots with special diagnostic messages remain retired.
        pending = jobs.filtered(lambda job: job.state != 'placeholder' and job.scheduled_datetime)
        pending.with_context(**silent).write({
            'state': 'blocked',
            'error_message': '[GL_CR_TYPE_PAUSED] Versand nach Installation/Update deaktiviert. Empfänger auf Testmodus zurückgesetzt.',
        })
        other = jobs.filtered(lambda job: job.state not in ('placeholder', 'blocked'))
        other.with_context(**silent).write({'state': 'blocked', 'error_message': '[GL_CR_TYPE_PAUSED] Versand nach Update deaktiviert.'})
        for job in jobs.filtered(lambda item: item.calendar_event_id and item.scheduled_datetime):
            try:
                with env.cr.savepoint():
                    job._create_or_update_calendar_event()
            except Exception:
                _logger.exception("Could not refresh calendar after delivery safety reset for job %s", job.id)
    # Old open wizards must not show a stale production list after deployment.
    for wizard in env['gl.cleverreach.single.event.wizard'].sudo().search([]):
        wizard.recipient_group_id = wizard.config_id._test_recipient_group()
    params.set_param(RELEASE_PARAMETER, RELEASE_REVISION)


def install_spontaneous_unique_index(env):
    # The migration deletes legacy rows before creating this partial index.
    # Sent history is intentionally excluded from the one-open-job rule.
    env.flush_all()
    env.cr.execute("""CREATE UNIQUE INDEX IF NOT EXISTS gl_cr_one_open_spontaneous
                      ON gl_cleverreach_newsletter_job (config_id)
                      WHERE newsletter_type = 'new_events' AND state != 'sent'""")


def post_init_hook(env):
    reset_delivery_safety(env)
    install_spontaneous_unique_index(env)
    for config in env['gl.cleverreach.newsletter.config'].sudo().with_context(active_test=False).search([]):
        config._maintain_newsletter_schedule()
