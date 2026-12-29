from odoo import api, fields, models, _
from odoo.exceptions import AccessError
from odoo.addons.base.models.res_users import check_identity

from .period import PARAM, MODES


def require_admin(env):
    if not env.user.has_group('base.group_system'):
        raise AccessError(_('Nur Systemadministratoren dürfen diese Funktion verwenden.'))


class SecuritySettings(models.TransientModel):
    _name = 'gl.login.security.settings'
    _description = 'Login-Sicherheit Einstellungen'

    period = fields.Selection(MODES, required=True, string='Gerätefreigabe', default='standard')
    native_age = fields.Char(string='Odoo-Freigabedauer (Tage)', readonly=True)
    native_policy = fields.Char(string='Odoo E-Mail-2FA-Richtlinie', readonly=True)
    short_groups = fields.Integer(string='Gruppen mit Timeout unter 24 Stunden', readonly=True)

    @api.model
    def default_get(self, names):
        require_admin(self.env)
        vals = super().default_get(names)
        params = self.env['ir.config_parameter'].sudo()
        mode = params.get_param(PARAM, 'standard')
        vals.update(period=mode if mode in dict(MODES) else 'standard',
                    native_age=params.get_param('auth_totp.trusted_device_age', '90'),
                    native_policy=params.get_param('auth_totp.policy', 'nicht erzwungen'),
                    short_groups=self.env['res.groups'].search_count([
                        '|', '&', ('lock_timeout', '>', 0), ('lock_timeout', '<', 1440),
                        '&', ('lock_timeout_inactivity', '>', 0), ('lock_timeout_inactivity', '<', 1440)]))
        return {k: v for k, v in vals.items() if k in names}

    @check_identity
    def action_apply(self):
        require_admin(self.env)
        self.ensure_one()
        params = self.env['ir.config_parameter'].sudo()
        old = params.get_param(PARAM, 'standard')
        if old != self.period:
            # Clear existing internal grants so changing policies never resurrects older credentials.
            grants = self.env['auth_totp.device'].sudo().search([
                ('user_id.share', '=', False), ('scope', '=', 'browser')])
            grants._remove()
            params.set_param(PARAM, self.period)
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': 'Login-Sicherheit', 'message': 'Richtlinie gespeichert.', 'type': 'success',
            'next': {'type': 'ir.actions.act_window_close'}}}


class DeviceSession(models.Model):
    _inherit = 'res.device'

    @check_identity
    def action_gl_revoke(self):
        require_admin(self.env)
        self.ensure_one()
        self.check_access('read')
        # Native sessions and native trust grants are not linked by a stable device ID.
        # Revoke all browser grants of the affected account, not other active sessions.
        grants = self.env['auth_totp.device'].sudo().search([
            ('user_id', '=', self.user_id.id), ('scope', '=', 'browser')])
        grants._remove()
        self._revoke()
        return {'type': 'ir.actions.client', 'tag': 'reload'}


class TrustedDeviceManagement(models.Model):
    _inherit = 'auth_totp.device'

    @check_identity
    def action_gl_revoke_grant(self):
        require_admin(self.env)
        self.ensure_one()
        self.check_access('read')
        self._remove()
        return {'type': 'ir.actions.client', 'tag': 'reload'}
