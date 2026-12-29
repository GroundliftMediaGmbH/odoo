from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestEventStageProtection(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.events = cls.env['event.event']
        stages = cls.env['event.stage']
        cls.announced = stages.create({'name': 'GL Test Announced'})
        cls.billing = stages.create({'name': 'GL Test Billing', 'pipe_end': True})
        cls.finished = stages.create({'name': 'Beendet', 'pipe_end': False})
        cls.booked = stages.create({'name': 'GL Test Booked'})
        config = cls.env['ir.config_parameter'].sudo()
        config.set_param('groundlift_event_sync.announced_stage_aliases', 'GL Test Announced|Beendet|GL Test Billing')
        config.set_param('groundlift_event_sync.billing_stage_aliases', 'GL Test Billing|Beendet')
        config.set_param('groundlift_event_sync.finished_stage_aliases', 'GL Test Finished')
        config.set_param('groundlift_event_sync.expire_hour', '6')
        config.set_param('groundlift_event_sync.timezone', 'Europe/Berlin')

    def _create_event(self, stage, past=True, public=True):
        end = fields.Datetime.now() + timedelta(days=-3 if past else 3)
        return self.events.with_context(groundlift_skip_sync=True).create({
            'name': 'GL stage regression test',
            'stage_id': stage.id,
            'date_begin': end - timedelta(hours=2),
            'date_end': end,
            'groundlift_publish_on_external_site': public,
        })

    def test_manual_finish_survives_both_automations(self):
        with patch.object(type(self.events), 'groundlift_export_public_site', return_value=True), \
             patch.object(type(self.events), '_groundlift_sync_enabled', return_value=True):
            event = self._create_event(self.billing)
            event.write({'stage_id': self.finished.id})
            for _run in range(2):
                self.events.cron_groundlift_public_events()
                self.events._gc_mark_events_done()
                self.assertEqual(event.stage_id, self.finished)
                self.assertFalse(event._groundlift_should_be_public_now())
            event.write({'stage_id': self.billing.id})
            self.assertEqual(event.stage_id, self.billing)
            self.events.cron_groundlift_public_events()
            self.assertEqual(event.stage_id, self.billing)
            event.write({'stage_id': self.announced.id})
            self.events.cron_groundlift_public_events()
            self.assertEqual(event.stage_id, self.billing)

    def test_cron_only_advances_due_announced_events(self):
        with patch.object(type(self.events), 'groundlift_export_public_site', return_value=True), \
             patch.object(type(self.events), '_groundlift_sync_enabled', return_value=True):
            due = self._create_event(self.announced)
            future = self._create_event(self.announced, past=False)
            booked = self._create_event(self.booked)
            private = self._create_event(self.announced, public=False)
            finished = self._create_event(self.finished)
            self.events.cron_groundlift_public_events()
            self.events._gc_mark_events_done()
            self.assertEqual(due.stage_id, self.billing)
            self.assertEqual(future.stage_id, self.announced)
            self.assertEqual(booked.stage_id, self.booked)
            self.assertEqual(private.stage_id, self.announced)
            self.assertEqual(finished.stage_id, self.finished)
            self.assertTrue(future._groundlift_should_be_public_now())
            self.assertFalse(due._groundlift_should_be_public_now())

    def test_protect_finished_despite_alias_overlap(self):
        event = self._create_event(self.finished, past=False)
        self.assertTrue(event._groundlift_is_finished_stage())
        self.assertFalse(event._groundlift_is_announced_stage())
        self.assertFalse(event._groundlift_is_billing_stage())
        self.assertFalse(event._groundlift_should_be_public_now())
