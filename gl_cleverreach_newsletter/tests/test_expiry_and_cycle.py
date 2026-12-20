from datetime import date, datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestExpiryAndCycle(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env['gl.cleverreach.newsletter.config'].sudo().with_context(active_test=False)._canonical_config(create_if_missing=True)
        self.config.write({'active': False, 'weekly_enabled': False, 'biweekly_enabled': False, 'spontaneous_enabled': False,
                           'timezone_name': 'Europe/Berlin'})
        self.config._purge_spontaneous_newsletters(reset=True)
        self.Job = self.env['gl.cleverreach.newsletter.job'].sudo()

    def _job(self, kind, when, state='ready', **extra):
        return self.Job.create(dict(config_id=self.config.id, newsletter_type=kind, name='Expiry regression',
                                    subject='Expiry regression', heading='Expiry regression', scheduled_datetime=when,
                                    state=state, **extra))

    def test_persist_all_cycles_while_disabled(self):
        cfg = self.config.with_context(gl_cr_skip_schedule_rebuild=True)
        cfg.write({'weekly_next_due_date': date(2026, 10, 27), 'weekly_send_hour': 17, 'weekly_send_minute': 0,
                   'biweekly_next_due_date': date(2026, 10, 29), 'biweekly_send_hour': 16, 'biweekly_send_minute': 0,
                   'spontaneous_next_due_date': date(2026, 10, 11), 'spontaneous_interval_days': 14,
                   'spontaneous_send_hour': 17, 'spontaneous_send_minute': 0})
        with patch.object(type(cfg), '_utc_now', return_value=datetime(2026, 12, 4, 15, 55)), \
             patch.object(type(cfg), '_api') as api:
            cfg._maintain_newsletter_schedule()
            self.assertEqual(cfg.weekly_next_due_date, date(2026, 12, 8))
            self.assertEqual(cfg.biweekly_next_due_date, date(2026, 12, 10))
            self.assertEqual(cfg.spontaneous_next_due_date, date(2026, 12, 6))
            api.assert_not_called()
        with patch.object(type(cfg), '_utc_now', return_value=datetime(2026, 12, 8, 16, 0)):
            cfg._maintain_newsletter_schedule()
            self.assertEqual(cfg.weekly_next_due_date, date(2026, 12, 15))
            cfg._maintain_newsletter_schedule()
            self.assertEqual(cfg.weekly_next_due_date, date(2026, 12, 15))

    def test_cleanup_local_midnight_and_history(self):
        cfg = self.config
        midnight = cfg._scheduled_utc_naive(cfg._local_today(), 0, 0)
        old = midnight - timedelta(seconds=1)
        current = midnight
        future = midnight + timedelta(days=3)
        expired = self._job('weekly_this_week', old)
        expired._create_or_update_calendar_event()
        calendar = expired.calendar_event_id
        old_blocked = self._job('biweekly', old, 'blocked')
        old_placeholder = self._job('weekly_this_week', old, 'placeholder')
        old_error = self._job('biweekly', old, 'error')
        retired = self._job('biweekly', False, 'blocked', planning_key='obsolete-schedule:test')
        sent = self._job('weekly_this_week', old, 'sent')
        manual = self._job('single_event', old)
        today = self._job('weekly_this_week', current)
        planned = self._job('biweekly', future)
        with patch.object(type(cfg), '_api') as api:
            cfg._maintain_newsletter_schedule()
            api.assert_not_called()
        self.assertFalse((expired | old_blocked | old_placeholder | old_error | retired).exists())
        self.assertFalse(calendar.exists())
        self.assertEqual((sent | manual | today | planned).exists(), sent | manual | today | planned)

    def test_old_periodic_blocked_at_release_before_cleanup(self):
        cfg = self.config
        old = cfg._scheduled_utc_naive(cfg._local_today() - timedelta(days=1), 18, 0)
        for kind in ('weekly_this_week', 'biweekly'):
            job = self._job(kind, old)
            with patch.object(type(cfg), '_api') as api:
                for call in (job._assert_automatic_fresh, job._send_to_cleverreach_now,
                             job._ensure_cleverreach_mailing, lambda: job._cleverreach_send_mailing_now('1')):
                    with self.assertRaises(UserError):
                        call()
                with self.assertRaises(UserError):
                    job.write({'scheduled_datetime': fields.Datetime.now()})
                api.assert_not_called()

    def test_spontaneous_missed_day_blocks_until_expiry(self):
        cfg = self.config
        now = fields.Datetime.to_datetime(fields.Datetime.now())
        event = self.env['event.event'].create({'name': 'Spontaneous expiry test', 'date_begin': now + timedelta(days=30), 'date_end': now + timedelta(days=31)})
        Queue = self.env['gl.cleverreach.event.queue'].sudo()
        queue = Queue.search([('config_id', '=', cfg.id), ('event_id', '=', event.id)], limit=1)
        if not queue:
            queue = Queue.create({'config_id': cfg.id, 'event_id': event.id, 'announced_date': cfg._local_today(), 'announced_at': now})
        old = cfg._scheduled_utc_naive(cfg._local_today() - timedelta(days=1), 17, 0)
        # May already have been created by the event hook; set historical fixture by SQL.
        job = cfg._open_spontaneous_jobs()
        if not job:
            job = self._job('new_events', old, queue_ids=[(6, 0, queue.ids)])
        else:
            self.env.flush_all()
            self.env.cr.execute('UPDATE gl_cleverreach_newsletter_job SET scheduled_datetime=%s WHERE id=%s', (old, job.id))
            job.invalidate_recordset(['scheduled_datetime'])
        queue.newsletter_id = job.id
        cfg._maintain_newsletter_schedule()
        self.assertTrue(job.exists())
        self.assertEqual(job.state, 'blocked')
        with self.assertRaises(UserError):
            job._assert_automatic_fresh()
        self.assertEqual(cfg._refresh_spontaneous_newsletter(), job)
        self.assertEqual(job.scheduled_datetime, old)
        cfg._purge_spontaneous_newsletters(purge_missed=True)
        self.assertFalse(job.exists())
        self.assertFalse(queue.exists())
