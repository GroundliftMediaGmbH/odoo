from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from ..hooks import reset_delivery_safety
from ..safety import TYPE_SWITCHES, RELEASE_PARAMETER


@tagged('post_install', '-at_install')
class TestDeliverySafety(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env['gl.cleverreach.newsletter.config'].sudo().with_context(active_test=False)._canonical_config(create_if_missing=True)
        Group = self.env['gl.cleverreach.group'].sudo()
        Group.search([('config_id', '=', self.config.id), ('name', '=', 'Julius_Test')]).write({'active': False})
        self.test_group = Group.create({'name': 'Julius_Test', 'external_id': '900001', 'config_id': self.config.id})
        self.production_group = Group.create({'name': 'Production', 'external_id': '900002', 'config_id': self.config.id})
        reset_delivery_safety(self.env)

    def test_reset_all_switches_and_stale_draft(self):
        self.config.write({'test_recipient_only': False, 'active': True,
                           'recipient_group_id': self.production_group.id,
                           **dict.fromkeys(TYPE_SWITCHES.values(), True)})
        job = self.env['gl.cleverreach.newsletter.job'].create({
            'name': 'Safety test', 'subject': 'Safety test', 'heading': 'Safety test',
            'config_id': self.config.id, 'newsletter_type': 'single_event',
            'group_id': self.production_group.id, 'state': 'scheduled',
            'scheduled_datetime': '2099-01-01 10:00:00', 'cleverreach_mailing_id': 'old-production-draft',
        })
        reset_delivery_safety(self.env)
        self.assertFalse(self.config.active)
        self.assertTrue(self.config.test_recipient_only)
        self.assertEqual(self.config.recipient_group_id, self.test_group)
        for field in TYPE_SWITCHES.values():
            self.assertFalse(self.config[field])
        self.assertEqual(job.state, 'blocked')
        self.assertEqual(job.group_id, self.test_group)
        self.assertFalse(job.cleverreach_mailing_id)

    def test_api_mutations_are_blocked_before_http(self):
        with patch('odoo.addons.gl_cleverreach_newsletter.models.newsletter.requests.request') as http:
            for kind in TYPE_SWITCHES:
                with self.assertRaises(UserError):
                    self.config._api('POST', '/mailings/1/release', newsletter_type=kind)
            http.assert_not_called()

    def test_individual_switches_and_missing_group(self):
        self.config.write({'active': True, 'weekly_enabled': True})
        self.config._assert_newsletter_type_enabled('weekly_this_week')
        for kind in ('biweekly', 'new_events', 'single_event', 'unknown'):
            with self.assertRaises(UserError):
                self.config._assert_newsletter_type_enabled(kind)
        self.assertEqual(self.config._resolve_send_group('weekly_this_week', self.production_group), self.test_group)
        self.test_group.active = False
        with self.assertRaises(UserError):
            self.config._assert_newsletter_type_enabled('weekly_this_week')
        with self.assertRaises(UserError):
            self.config._resolve_send_group('weekly_this_week', self.production_group)

    def test_unmigrated_version_is_blocked(self):
        self.config.write({'active': True, 'weekly_enabled': True})
        self.env['ir.config_parameter'].sudo().set_param(RELEASE_PARAMETER, False)
        with self.assertRaises(UserError):
            self.config._assert_newsletter_type_enabled('weekly_this_week')
