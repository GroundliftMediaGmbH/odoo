from unittest.mock import patch
import base64

from odoo.tests import TransactionCase, tagged
from odoo.exceptions import UserError


@tagged('post_install', '-at_install')
class TestManualMove(TransactionCase):
    def setUp(self):
        super().setUp()
        self.service = self.env['inbox.filter.service']
        self.Lead = self.env['crm.lead'].with_context(inbox_filter_skip_auto=True, tracking_disable=True)
        self.History = self.env['inbox.filter.history']
        self.Wizard = self.env['inbox.filter.move.wizard']
        self.stage = self.env['crm.stage'].create({'name': 'Qualifiziert'})

    def _lead(self):
        return self.Lead.create({'name': 'Test-Eingang', 'stage_id': self.stage.id, 'description': '<p>Testinhalt</p>'})

    def _history(self, lead):
        return self.History.create_from_lead(lead, {'category': 'qualified', 'reason': 'Test'})

    def test_archive_learns_and_locks(self):
        lead = self._lead()
        history = self._history(lead)
        with patch.object(type(self.service), 'create_balanced_learning_notes', return_value={'newsletter': 'Test-Lernregel'}) as learn:
            self.Wizard.create({'lead_id': lead.id, 'destination': 'newsletter'}).action_apply()
            learn.assert_called_once()
        self.assertFalse(lead.active)
        self.assertEqual(history.category, 'newsletter')
        self.assertTrue(history.perfect_recognized)
        self.assertEqual(history.status, 'corrected')
        self.assertIn('Test-Lernregel', self.env['inbox.filter.prompt'].get_prompt_by_code('newsletter').learning_notes)

    def test_move_project_preserves_message_and_attachment_ids(self):
        lead = self._lead()
        project = self.env['project.project'].create({'name': 'Transferziel'})
        attachment = self.env['ir.attachment'].create({'name': 'datei.txt', 'datas': base64.b64encode(b'test'), 'res_model': lead._name, 'res_id': lead.id})
        message = lead.message_post(body='Testnotiz', subtype_xmlid='mail.mt_note', attachment_ids=attachment.ids)
        with patch.object(type(self.service), 'create_balanced_learning_notes', return_value={}):
            action = self.Wizard.create({'lead_id': lead.id, 'destination': 'project', 'project_id': project.id}).action_apply()
        self.assertEqual(action['res_id'], project.id)
        self.assertEqual(message.model, project._name)
        self.assertEqual(message.res_id, project.id)
        self.assertEqual(attachment.res_model, project._name)
        self.assertEqual(attachment.res_id, project.id)
        self.assertTrue(lead.inbox_filter_moved_out)
        self.assertFalse(lead.active)
        with self.assertRaises(UserError):
            lead.action_inbox_filter_move()

    def test_same_category_no_learning(self):
        lead = self._lead()
        history = self._history(lead)
        with patch.object(type(self.service), 'create_balanced_learning_notes') as learn:
            self.Wizard.create({'lead_id': lead.id, 'destination': 'qualified'}).action_apply()
            learn.assert_not_called()
        self.assertEqual(history.category, 'qualified')
        self.assertTrue(history.perfect_recognized)

    def test_locked_history_requires_explicit_confirmation(self):
        lead = self._lead()
        self._history(lead).perfect_recognized = True
        wizard = self.Wizard.create({'lead_id': lead.id, 'destination': 'newsletter'})
        with self.assertRaises(UserError):
            wizard.action_apply()
        self.assertTrue(lead.active)
