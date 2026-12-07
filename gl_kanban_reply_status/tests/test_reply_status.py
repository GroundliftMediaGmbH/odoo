from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestKanbanReplyStatus(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({'name': 'Reply status customer', 'email': 'reply-customer@example.test'})
        cls.staff = cls.env.ref('base.user_admin').partner_id
        cls.lead = cls.env['crm.lead'].create({'name': 'Reply status lead', 'partner_id': cls.customer.id})
        cls.msg = cls.env['mail.message']
        cls.comment = cls.env.ref('mail.mt_comment')
        cls.note = cls.env.ref('mail.mt_note')

    def _state(self):
        return self.msg.gl_kanban_reply_states([{'model': 'crm.lead', 'id': self.lead.id}])[f'crm.lead:{self.lead.id}']

    def _message(self, kind, author, subtype=None, internal=False):
        return self.msg.sudo().create({
            'model': 'crm.lead', 'res_id': self.lead.id,
            'message_type': kind, 'author_id': author.id,
            'email_from': author.email or 'staff@example.test',
            'subtype_id': (subtype or self.comment).id,
            'is_internal': internal, 'body': '<p>Test</p>',
        })

    def _notification(self, message, status, kind='email'):
        return self.env['mail.notification'].sudo().create({
            'mail_message_id': message.id, 'res_partner_id': self.customer.id,
            'notification_type': kind, 'notification_status': status,
        })

    def test_reply_sequence(self):
        self.assertEqual(self._state(), 'neutral')
        self._message('email', self.customer)
        self.assertEqual(self._state(), 'neutral')
        self._message('email', self.customer)
        self.assertEqual(self._state(), 'neutral')
        self._message('comment', self.staff, self.note, internal=True)
        self._message('notification', self.staff)
        self._message('auto_comment', self.staff)
        self.assertEqual(self._state(), 'neutral')
        failed = self._message('comment', self.staff)
        self._notification(failed, 'exception')
        self.assertEqual(self._state(), 'neutral')
        queued = self._message('comment', self.staff)
        notif = self._notification(queued, 'ready')
        self.assertEqual(self._state(), 'neutral')
        notif.write({'notification_status': 'sent'})
        self.assertEqual(self._state(), 'outgoing')
        self._message('email', self.customer)
        self.assertEqual(self._state(), 'incoming')
        self._message('email', self.customer)
        self._message('comment', self.staff, self.note, internal=True)
        self.assertEqual(self._state(), 'incoming')
        failed = self._message('comment', self.staff)
        self._notification(failed, 'exception')
        self.assertEqual(self._state(), 'incoming')
        reply = self._message('comment', self.staff)
        notification = self._notification(reply, 'sent')
        self.assertEqual(self._state(), 'outgoing')
        notification.write({'notification_status': 'bounce'})
        self.assertEqual(self._state(), 'incoming')

    def test_outbound_first(self):
        reply = self._message('comment', self.staff)
        self._notification(reply, 'sent')
        self.assertEqual(self._state(), 'outgoing')
        self._message('email', self.customer)
        self.assertEqual(self._state(), 'incoming')

    def test_first_reply_bounces(self):
        self._message('email', self.customer)
        reply = self._message('comment', self.staff)
        notification = self._notification(reply, 'sent')
        self._message('email', self.customer)
        self.assertEqual(self._state(), 'incoming')
        notification.write({'notification_status': 'bounce'})
        self.assertEqual(self._state(), 'neutral')

    def test_only_internal_activity_is_neutral(self):
        self._message('comment', self.staff, self.note, internal=True)
        self._message('notification', self.staff)
        self._message('email', self.staff)
        self.assertEqual(self._state(), 'neutral')
