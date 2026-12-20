from datetime import datetime, timezone

from odoo import fields, models
from odoo.addons.base.models.res_users import INDEX_SIZE
from odoo.tools import SQL

from .period import PARAM, MODES, expiry


class AuthTotpDevice(models.Model):
    _inherit = 'auth_totp.device'

    def _gl_period(self, user):
        if not user.sudo()._is_internal():
            return 'standard'
        mode = self.env['ir.config_parameter'].sudo().get_param(PARAM, 'standard')
        return mode if mode in dict(MODES) else 'standard'

    def _get_trusted_device_age(self):
        native_age = super()._get_trusted_device_age()
        mode = self._gl_period(self.env.user)
        if mode == 'standard':
            return native_age
        now = datetime.now(timezone.utc)
        return min(native_age, max(0, int((expiry(mode, now) - now).total_seconds())))

    def _check_credentials_for_uid(self, *, scope, key, uid):
        # Never accept a credential rejected by Odoo (password and native MFA flow remain intact).
        if not super()._check_credentials_for_uid(scope=scope, key=key, uid=uid):
            return False
        mode = self._gl_period(self.env['res.users'].sudo().browse(uid))
        if scope != 'browser' or mode == 'standard':
            return True
        # Native credentials are hashed. Read only issuance metadata by the native key index.
        # In the improbable case of an index collision, deny if ANY candidate is stale.
        self.env.cr.execute(SQL('''SELECT create_date FROM %s
            WHERE user_id = %s AND index = %s AND (scope IS NULL OR scope = %s)
            AND (expiration_date IS NULL OR expiration_date >= now() AT TIME ZONE 'utc')''',
            SQL.identifier(self._table), uid, key[:INDEX_SIZE], scope))
        candidates = self.env.cr.fetchall()
        now = datetime.now(timezone.utc)
        return bool(candidates) and all(issued and now < expiry(mode, issued) for (issued,) in candidates)

    def _compute_gl_expiry(self):
        for rec in self:
            mode = self._gl_period(rec.user_id)
            native = rec.expiration_date
            if mode != 'standard' and rec.create_date:
                policy = expiry(mode, rec.create_date).replace(tzinfo=None)
                native = min(native, policy) if native else policy
            rec.gl_expiry = native
            rec.gl_valid = bool(native and native > fields.Datetime.now())

    gl_expiry = fields.Datetime(string='Gültig bis (effektiv)', compute='_compute_gl_expiry')
    gl_valid = fields.Boolean(string='Zeitlich gültig', compute='_compute_gl_expiry')
