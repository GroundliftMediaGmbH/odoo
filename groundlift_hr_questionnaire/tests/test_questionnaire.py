import base64
import io
from PIL import Image
from odoo.tests import TransactionCase, tagged
from odoo.exceptions import ValidationError, AccessError
from ..models.questionnaire import valid_iban, active_field, signature_data, employee_photo_data, contact_header_values


@tagged('post_install', '-at_install')
class TestQuestionnaire(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = cls.env['hr.employee'].create({'name':'QA Personalfragebogen'})
        cls.template = cls.env['gl.hr.questionnaire.template'].create({'name':'QA Vorlage','company_id':False, 'line_ids':[(0,0,{'name':'Name','key':'legal_name','kind':'text','mapping':'legal_name','required':True,'prefill':True}),(0,0,{'name':'Telefon','key':'phone','kind':'text','mapping':'private_phone'})]})

    def _new(self):
        return self.env['gl.hr.questionnaire'].create({'employee_id':self.employee.id,'template_id':self.template.id})

    def test_seed_snapshot(self):
        snap=self.env.ref('groundlift_hr_questionnaire.template_minijob')._snapshot()
        self.assertGreater(len(snap['fields']),50)
        self.assertEqual(len({f['key'] for f in snap['fields']}),len(snap['fields']))

    def test_issue_correct_and_snapshot(self):
        r=self._new(); r.action_issue(); token=r.token
        self.assertEqual(r.answers['legal_name'], self.employee.legal_name or self.employee.name)
        self.template.line_ids[0].name='Changed'; self.assertEqual(r.snapshot['fields'][0]['label'],'Name')
        a=r._clean_answers({'legal_name':'QA Name','phone':'0123456789'},True)
        r.sudo()._submit(a,'draw',signature=False)
        self.assertEqual(r.state,'submitted'); self.assertFalse(r.token); self.assertFalse(r.password)
        self.assertEqual(self.employee.private_phone,'0123456789')
        action=r.action_correction(); new=r.browse(action['res_id'])
        self.assertNotEqual(new.token,token); self.assertEqual(new.previous_id,r); self.assertEqual(new.answers,a)
        self.assertFalse(new.signature); self.assertEqual(r.state,'submitted')

    def test_validation(self):
        r=self._new();r.action_issue()
        with self.assertRaises(ValidationError):r._clean_answers({'legal_name':''},True)
        with self.assertRaises(ValidationError):r._clean_answers({'bad':'value'},False)
        self.assertTrue(valid_iban('DE89 3704 0044 0532 0130 00'))
        self.assertFalse(valid_iban('DE00 3704 0044 0532 0130 00'))
        with self.assertRaises(ValidationError):signature_data('invalid')

    def test_rotate_and_revoke(self):
        r=self._new();r.action_issue();old=(r.token,r.password)
        r.action_rotate();self.assertNotEqual(old,(r.token,r.password))
        r.action_revoke();self.assertFalse(r.token);self.assertFalse(r.password)

    def test_public_acl(self):
        r=self._new(); public=self.env.ref('base.public_user')
        with self.assertRaises(AccessError):r.with_user(public).read(['password'])

    def test_header_contact_and_existing_work_values(self):
        r=self._new(); r.action_issue()
        a=r._clean_answers({'legal_name':'QA Name','phone':'015712345678'},True)
        r.sudo()._submit(a,'draw')
        self.assertEqual(self.employee.private_phone,'015712345678')
        self.assertEqual(self.employee.mobile_phone,'015712345678')
        self.employee.write({'work_email':'work@example.com','private_email':'private@example.com'})
        self.employee.action_gl_questionnaire_sync_contacts()
        self.assertEqual(self.employee.work_email,'work@example.com')
        self.employee.work_email=False
        self.employee.action_gl_questionnaire_sync_contacts()
        self.assertEqual(self.employee.work_email,'private@example.com')

    def test_photo_submission_and_correction(self):
        buf=io.BytesIO(); Image.new('RGB',(240,300),'red').save(buf,format='PNG')
        photo=employee_photo_data(buf.getvalue())
        r=self._new(); r.action_issue()
        r.sudo().write({'employee_photo':photo})
        a=r._clean_answers({'legal_name':'QA Name','phone':'0123456789'},True)
        r.sudo()._submit(a,'draw')
        self.assertTrue(self.employee.image_1920)
        self.assertTrue(r.employee_photo)
        new=r.browse(r.action_correction()['res_id'])
        self.assertEqual(new.employee_photo,r.employee_photo)
        self.assertFalse(new.signature)
        with self.assertRaises(ValidationError): employee_photo_data(b'<svg/>')
