import base64
from odoo.tests import TransactionCase, tagged
from odoo.exceptions import ValidationError, AccessError


@tagged('post_install', '-at_install')
class TestRedaktion(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Site = cls.env['gl.redaction.site'].sudo()
        cls.Editor = cls.env['gl.redaction.editor'].sudo()
        cls.Episode = cls.env['gl.redaction.episode'].sudo()
        cls.site = cls.Site.create({'name': 'Testproduktion'})
        cls.editor = cls.Editor.create({'name': 'Testredakteur', 'email': 'Editor@Example.invalid',
                                       'password': 'Test-Password-12345', 'site_ids': [(6, 0, cls.site.ids)]})

    def test_password_and_revocation(self):
        self.assertEqual(self.editor.email, 'editor@example.invalid')
        self.assertEqual(self.editor.password, 'Test-Password-12345')
        self.assertNotEqual(self.editor.password_cipher, self.editor.password)
        self.assertTrue(self.editor._verify_password('Test-Password-12345'))
        self.assertFalse(self.editor._verify_password('wrong'))
        version = self.editor.session_version
        self.editor.write({'password': 'New-Password-12345'})
        self.assertNotEqual(version, self.editor.session_version)
        self.assertFalse(self.editor._verify_password('Test-Password-12345'))
        self.assertEqual(self.editor.password, 'New-Password-12345')
        with self.assertRaises(ValidationError):
            self.editor.write({'password': 'short'})
        with self.assertRaises(AccessError):
            self.editor.write({'password_hash': 'invalid'})

    def test_assignment(self):
        self.assertIn(self.editor, self.site.editor_ids)
        other = self.Site.create({'name': 'Andere Produktion'})
        self.assertNotIn(self.editor, other.editor_ids)
        self.assertNotEqual(self.site.slug, other.slug)
        self.assertFalse(self.env['res.users'].sudo().search([('login', '=', self.editor.email)]))

    def test_archive_file_cleanup_and_revision(self):
        episode = self.Episode.create({'site_id': self.site.id, 'name': 'Folge 1'})
        self.assertEqual(episode.status, 'pending')
        revision = episode.revision
        episode.write({'notes': 'Neue Notiz'})
        self.assertNotEqual(revision, episode.revision)
        episode.action_archive_episode()
        self.assertTrue(episode.archived)
        episode.action_restore_episode()
        self.assertFalse(episode.archived)
        file = self.env['gl.redaction.file'].sudo().create({'episode_id': episode.id, 'kind': 'contract',
                          'name': 'test.txt', 'data': base64.b64encode(b'hello')})
        file.write({'name': 'test2.txt', 'data': base64.b64encode(b'world')})
        self.assertEqual(base64.b64decode(file.with_context(bin_size=False).data), b'world')
        episode.unlink()
        self.assertFalse(file.exists())
        self.assertFalse(self.env['ir.attachment'].sudo().search([('res_model', '=', 'gl.redaction.file'), ('res_id', '=', file.id)]))

    def test_recording_date_and_revision(self):
        episode = self.Episode.create({'site_id': self.site.id, 'name': 'Terminprüfung',
                                       'recording_date': '2026-12-01', 'air_date': '2027-01-04'})
        self.assertEqual(str(episode.recording_date), '2026-12-01')
        self.assertEqual(str(episode.air_date), '2027-01-04')
        revision = episode.revision
        episode.write({'recording_date': '2026-12-02'})
        self.assertNotEqual(episode.revision, revision)
        episode.write({'recording_date': False})
        self.assertFalse(episode.recording_date)
        self.assertEqual(str(episode.air_date), '2027-01-04')

    def test_public_no_model_access(self):
        public = self.env.ref('base.public_user')
        with self.assertRaises(AccessError):
            self.Episode.with_user(public).search([])
        with self.assertRaises(AccessError):
            self.Editor.with_user(public).search([])

    def test_overview_sorting(self):
        from ..controllers.portal import overview_sort, overview_url
        from urllib.parse import urlsplit, parse_qs
        rows = self.Episode.create([
            {'site_id': self.site.id, 'name': 'Zeta', 'guest_name': 'Anton', 'recording_date': '2027-01-02'},
            {'site_id': self.site.id, 'name': 'Alpha', 'guest_name': 'Zeno', 'recording_date': '2026-12-30'},
            {'site_id': self.site.id, 'name': 'Mitte', 'guest_name': 'Mia'},
        ])
        domain = [('id', 'in', rows.ids)]
        for field, direction, expected in (
            ('recording_date', 'asc', [rows[1].id, rows[0].id, rows[2].id]),
            ('recording_date', 'desc', [rows[0].id, rows[1].id, rows[2].id]),
            ('name', 'asc', [rows[1].id, rows[2].id, rows[0].id]),
            ('guest_name', 'desc', [rows[1].id, rows[2].id, rows[0].id]),
        ):
            order = overview_sort(field, direction)[2]
            self.assertEqual(self.Episode.search(domain, order=order).ids, expected)
            self.assertEqual(self.Episode.search(domain, order=order, offset=1, limit=1).ids, expected[1:2])
        self.assertEqual(overview_sort('name; DROP TABLE', 'bad'),
                         ('air_date', 'asc', 'air_date asc nulls last, id desc'))
        params = parse_qs(urlsplit(overview_url('/redaktion/test', True, 'A & B', 'recording_date', 'desc', 2)).query)
        self.assertEqual(params, {'archiv': ['1'], 'q': ['A & B'], 'sort': ['recording_date'], 'direction': ['desc'], 'page': ['2']})

    def test_guest_proposal_voting_and_permissions(self):
        from ..controllers.portal import RedaktionPortal, safe_next
        partner = self.Editor.create({'name': 'DF1 Test', 'email': 'df1@example.invalid',
                                      'password': 'Test-Password-12345', 'proposal_site_ids': [(6, 0, self.site.ids)]})
        self.assertIn(partner, self.site.proposal_editor_ids)
        self.assertNotIn(partner, self.site.editor_ids)
        portal = RedaktionPortal()
        full = {'internal': False, 'edit': True, 'editor': self.editor, 'voter_key': 'editor:%d' % self.editor.id}
        limited = {'internal': False, 'edit': True, 'editor': partner, 'voter_key': 'editor:%d' % partner.id}
        self.assertEqual(portal._proposal_rights(full, self.site),
                         {'episodes': True, 'manage': True, 'vote': True, 'view': True, 'create': True})
        self.assertEqual(portal._proposal_rights(limited, self.site),
                         {'episodes': False, 'manage': False, 'vote': True, 'view': True, 'create': True})
        other = self.Site.create({'name': 'Andere Show'})
        self.assertFalse(portal._proposal_rights(limited, other)['view'])
        link = '/redaktion/' + self.site.slug + '/gast-vorschlaege'
        self.assertEqual(safe_next(link), link)
        self.assertEqual(safe_next('//evil.invalid'), '/redaktion')
        prop = self.env['gl.redaction.proposal'].sudo().create({'site_id': self.site.id,
                        'name': 'Testgast', 'description': 'Recherche', 'author_name': 'Test'})
        self.assertEqual(prop._tally()['state'], 'orange')
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                prop._convert_episode()
        prop._cast_vote(full['voter_key'], 'yes')
        self.assertEqual(prop._tally()['pending'], 1)
        prop._cast_vote(limited['voter_key'], 'no')
        self.assertEqual(prop._tally()['state'], 'red')
        prop._cast_vote(limited['voter_key'], 'yes')
        self.assertEqual(len(prop.vote_ids), 2)
        self.assertEqual(prop._tally()['state'], 'green')
        prop._set_archived(True)
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                prop._cast_vote(full['voter_key'], 'no')
        prop._set_archived(False)
        episode = prop._convert_episode()
        self.assertEqual(episode.guest_name, 'Testgast')
        self.assertEqual(episode.notes, 'Recherche')
        self.assertEqual(episode.site_id, self.site)
        self.assertTrue(prop.archived and prop.converted)
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                prop._convert_episode()
        episode.unlink()
        self.assertTrue(prop.converted)
        self.assertEqual(prop._tally()['state'], 'green')
        with self.assertRaises(AccessError):
            prop.with_user(self.env.ref('base.public_user')).read(['name'])

    def test_guest_vote_roster_changes(self):
        from ..voting import tally
        self.assertEqual(tally(set(), {})['state'], 'orange')
        self.assertEqual(tally({'a', 'b'}, {'a': 'yes', 'b': 'no'})['state'], 'red')
        self.assertEqual(tally({'a', 'b'}, {'a': 'yes'})['state'], 'orange')
        self.assertEqual(tally({'a'}, {'a': 'yes', 'b': 'no'})['state'], 'green')
        self.assertEqual(tally({'a', 'c'}, {'a': 'yes', 'b': 'no'})['state'], 'orange')
