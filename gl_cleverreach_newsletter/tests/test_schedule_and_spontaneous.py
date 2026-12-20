from datetime import date, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestScheduleAndSpontaneous(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env['gl.cleverreach.newsletter.config'].sudo().with_context(active_test=False)._canonical_config(create_if_missing=True)
        self.config._purge_spontaneous_newsletters(reset=True)
        self.Job = self.env['gl.cleverreach.newsletter.job'].sudo()
        self.Queue = self.env['gl.cleverreach.event.queue'].sudo()

    def _queue(self, name):
        now = fields.Datetime.to_datetime(fields.Datetime.now())
        event = self.env['event.event'].create({'name': name, 'date_begin': now + timedelta(days=30), 'date_end': now + timedelta(days=31)})
        existing = self.Queue.search([('config_id', '=', self.config.id), ('event_id', '=', event.id)], limit=1)
        return existing or self.Queue.create({'config_id': self.config.id, 'event_id': event.id,
                                             'announced_at': now, 'announced_date': self.config._local_today()})

    def _job(self, kind, state='draft'):
        return self.Job.create({'config_id': self.config.id, 'newsletter_type': kind,
                                'name': 'Test', 'subject': 'Test', 'heading': 'Test', 'state': state})

    def test_schedule_both_directions_and_conflict(self):
        cfg = self.config.with_context(gl_cr_skip_schedule_rebuild=True)
        for prefix in ('biweekly', 'weekly', 'spontaneous'):
            day_field, date_field = prefix + '_weekday', prefix + '_next_due_date'
            cfg.write({date_field: date(2099, 1, 2)})
            self.assertEqual(cfg[day_field], str(date(2099, 1, 2).weekday()))
            cfg.write({day_field: '3'})
            self.assertEqual(cfg[date_field].weekday(), 3)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                cfg.write({day_field: '0', date_field: date(2099, 1, 2)})
        self.assertEqual(cfg._cycle_days(8), 14)
        self.assertEqual(cfg._cycle_days(14), 14)

    def test_single_batch_and_original_creation_date(self):
        cls = type(self.config)
        with patch.object(cls, '_render_newsletter_html', return_value='<html>test</html>'):
            first = self._queue('First new event')
            job = self.config._refresh_spontaneous_newsletter()
            self.assertTrue(job)
            created = job.create_date
            second = self._queue('Second new event')
            same = self.config._refresh_spontaneous_newsletter()
            self.assertEqual(job, same)
            self.assertEqual(same.create_date, created)
            self.assertEqual(set(same.queue_ids.ids), {first.id, second.id})
            self.assertEqual(self.config._open_spontaneous_jobs(), job)
            date_field = 'spontaneous_next_due_date'
            self.config.with_context(gl_cr_skip_schedule_rebuild=True).write({date_field: self.config._local_today() + timedelta(days=3)})
            rescheduled = self.config.with_context(gl_cr_reschedule_spontaneous=True)._refresh_spontaneous_newsletter()
            self.assertEqual(rescheduled.id, job.id)
            self.assertEqual(rescheduled.create_date, created)

    def test_expiry_and_no_recreation_even_disabled(self):
        self.config.write({'active': False, 'spontaneous_enabled': False})
        with patch.object(type(self.config), '_render_newsletter_html', return_value='<html>test</html>'):
            queue = self._queue('Expires')
            job = self.config._refresh_spontaneous_newsletter()
            # Set actual creation time, not write_date, and exercise exact seven-day boundary.
            self.env.flush_all()
            old = fields.Datetime.to_datetime(fields.Datetime.now()) - timedelta(days=7, seconds=1)
            self.env.cr.execute('UPDATE gl_cleverreach_newsletter_job SET create_date=%s WHERE id=%s', (old, job.id))
            job.invalidate_recordset(['create_date'])
            with self.assertRaises(UserError):
                job._assert_spontaneous_fresh()
            calendar = job.calendar_event_id
            self.config._cron_due_newsletters()
            self.assertFalse(job.exists())
            self.assertFalse(queue.exists())
            self.assertFalse(calendar.exists())
            self.assertFalse(self.config._refresh_spontaneous_newsletter())

    def test_one_time_reset_preserves_sent_and_other_types(self):
        with patch.object(type(self.config), '_render_newsletter_html', return_value='<html>test</html>'):
            queue = self._queue('Remove on upgrade')
            job = self.config._refresh_spontaneous_newsletter()
            sent = self._job('new_events', 'sent')
            other = self._job('biweekly')
            self.config._purge_spontaneous_newsletters(reset=True)
            self.assertFalse(job.exists())
            self.assertFalse(queue.exists())
            self.assertTrue(sent.exists())
            self.assertTrue(other.exists())
            self.assertFalse(self.config._open_spontaneous_jobs())
