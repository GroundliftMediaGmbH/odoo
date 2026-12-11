from datetime import timedelta
from werkzeug.security import check_password_hash

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase


class TestShowcaseAnalytics(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        project = cls.env['project.project'].create({'name':'Analytics'})
        project2 = cls.env['project.project'].create({'name':'Analytics two'})
        cls.show = cls.env['gl.project.showcase'].create({'project_id':project.id,'name':'One'})
        cls.other = cls.env['gl.project.showcase'].create({'project_id':project2.id,'name':'Two'})
        cls.event = cls.env['gl.showcase.analytics.event'].sudo()
        cls.geo = {'city':'Munich','country':'Germany','country_code':'DE','geo_has_coordinates':True,'latitude':48.1,'longitude':11.6}

    def test_credentials_independent_and_rotated(self):
        self.assertFalse(self.show.analytics_enabled)
        old_access = self.show.access_version
        self.show._set_analytics_credentials('customer','Statistics-Pass-123')
        self.assertTrue(check_password_hash(self.show.analytics_password_hash,'Statistics-Pass-123'))
        self.assertFalse(self.show.password_hash)
        self.assertEqual(self.show.access_version,old_access)
        version = self.show.analytics_access_version
        self.show._set_analytics_credentials('customer','New-Statistics-123')
        self.assertNotEqual(version,self.show.analytics_access_version)
        self.assertFalse(self.other.analytics_password_hash)
        with self.assertRaises(ValidationError):
            self.show._set_analytics_credentials('customer','short')

    def test_event_upsert_is_project_scoped_and_monotonic(self):
        for secs in [10,30,20,30]:
            self.event._record(self.show,'same-key','visit',0,'',secs,self.geo)
        self.event._record(self.other,'same-key','visit',0,'',5,self.geo)
        self.env.cr.execute('SELECT showcase_id,seconds FROM gl_showcase_analytics_event WHERE event_key=%s ORDER BY showcase_id',('same-key',))
        self.assertEqual(dict(self.env.cr.fetchall()),{self.show.id:30,self.other.id:5})
        self.assertEqual(self.event.search_count([('showcase_id','=',self.show.id)]),1)

    def test_no_public_model_access_and_retention(self):
        self.event._record(self.show,'retention','visit',0,'',20,self.geo)
        with self.assertRaises(AccessError):
            self.event.with_user(self.env.ref('base.public_user')).search_count([])
        self.env.cr.execute('UPDATE gl_showcase_analytics_event SET occurred_at=%s WHERE event_key=%s',
            (fields.Datetime.now()-timedelta(days=181),'retention'))
        self.event._gc_analytics_events()
        self.assertFalse(self.event.search([('event_key','=','retention')]))
