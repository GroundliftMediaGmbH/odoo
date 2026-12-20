import secrets
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from ..voting import tally


class EditorialSite(models.Model):
    _inherit = 'gl.redaction.site'

    proposal_editor_ids = fields.Many2many('gl.redaction.editor', 'gl_redaction_site_proposal_editor_rel',
        'site_id', 'editor_id', string='Zusätzliche Gast-Voting-Konten')
    proposal_user_ids = fields.Many2many('res.users', 'gl_redaction_site_proposal_user_rel',
        'site_id', 'user_id', string='Interne stimmberechtigte Odoo-Benutzer', domain=[('share', '=', False)])
    proposal_url = fields.Char('Gast-Vorschläge-Link', compute='_compute_proposal_url')

    @api.depends('portal_url')
    def _compute_proposal_url(self):
        for site in self:
            site.proposal_url = site.portal_url + '/gast-vorschlaege' if site.portal_url else False

    def action_open_proposals(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': '/redaktion/' + self.slug + '/gast-vorschlaege', 'target': 'new'}

    def _proposal_voters(self):
        self.ensure_one()
        external = (self.editor_ids | self.proposal_editor_ids).filtered('active')
        internal = self.proposal_user_ids.filtered(lambda u: u.active and not u.share and u.has_group('base.group_user'))
        return {'editor:%d' % e.id for e in external} | {'user:%d' % u.id for u in internal}


class EditorialEditor(models.Model):
    _inherit = 'gl.redaction.editor'

    proposal_site_ids = fields.Many2many('gl.redaction.site', 'gl_redaction_site_proposal_editor_rel',
        'editor_id', 'site_id', string='Zusätzliche Gast-Voting-Homepages')


class GuestProposal(models.Model):
    _name = 'gl.redaction.proposal'
    _description = 'Gast-Vorschlag'
    _order = 'id desc'

    site_id = fields.Many2one('gl.redaction.site', required=True, index=True, ondelete='cascade', string='Homepage')
    name = fields.Char('Gastname', required=True, size=300)
    description = fields.Text('Beschreibung')
    author_name = fields.Char('Vorgeschlagen von', readonly=True)
    archived = fields.Boolean('Archiviert', default=False, index=True, copy=False)
    converted = fields.Boolean('In Folge umgewandelt', default=False, copy=False, readonly=True)
    accepted_count = fields.Integer(readonly=True, copy=False)
    episode_id = fields.Many2one('gl.redaction.episode', string='Erstellte Folge', ondelete='set null', copy=False, readonly=True)
    vote_ids = fields.One2many('gl.redaction.vote', 'proposal_id', copy=False)
    revision = fields.Char(default=lambda self: secrets.token_hex(16), copy=False)

    @api.constrains('name', 'description')
    def _check_text(self):
        for rec in self:
            if not (rec.name or '').strip() or len(rec.name) > 300 or len(rec.description or '') > 50000:
                raise ValidationError('Bitte einen Gastnamen (max. 300 Zeichen) und eine Beschreibung mit maximal 50.000 Zeichen eingeben.')

    def _tally(self, eligible=None):
        self.ensure_one()
        if self.converted:
            return {'yes': self.accepted_count, 'no': 0, 'pending': 0, 'total': self.accepted_count, 'state': 'green'}
        if eligible is None:
            eligible = self.site_id._proposal_voters()
        return tally(eligible, {v.voter_key: v.choice for v in self.vote_ids})

    def _lock_change(self):
        self.ensure_one()
        # Every mutation updates this same row. Concurrent transactions serialize;
        # Odoo retries PostgreSQL serialization failures at the request boundary.
        self.env.cr.execute('SELECT id FROM gl_redaction_proposal WHERE id=%s FOR UPDATE', [self.id])
        if not self.env.cr.fetchone():
            raise ValidationError('Der Vorschlag existiert nicht mehr.')
        self.invalidate_recordset(['archived', 'converted', 'episode_id', 'vote_ids'])
        self.write({'revision': secrets.token_hex(16)})

    def _cast_vote(self, voter, choice):
        self.ensure_one()
        if choice not in ('yes', 'no') or voter not in self.site_id._proposal_voters():
            raise ValidationError('Diese Stimme ist nicht zulässig.')
        self._lock_change()
        if self.archived or self.converted:
            raise ValidationError('Archivierte Vorschläge können nicht bewertet werden.')
        Vote = self.env['gl.redaction.vote']
        vote = Vote.search([('proposal_id', '=', self.id), ('voter_key', '=', voter)], limit=1)
        if vote:
            vote.write({'choice': choice})
        else:
            Vote.create({'proposal_id': self.id, 'voter_key': voter, 'choice': choice})
        self.invalidate_recordset(['vote_ids'])

    def _set_archived(self, archived):
        self._lock_change()
        if self.converted:
            raise ValidationError('Übernommene Vorschläge bleiben im Archiv.')
        self.write({'archived': archived})

    def _convert_episode(self):
        self.ensure_one()
        self._lock_change()
        result = self._tally()
        if self.converted or self.archived or result['state'] != 'green':
            raise ValidationError('Nur aktive und einstimmig angenommene Vorschläge können übernommen werden.')
        episode = self.env['gl.redaction.episode'].create({
            'site_id': self.site_id.id, 'name': self.name, 'guest_name': self.name,
            'notes': self.description or False,
        })
        self.write({'converted': True, 'archived': True, 'episode_id': episode.id, 'accepted_count': result['total']})
        return episode


class GuestVote(models.Model):
    _name = 'gl.redaction.vote'
    _description = 'Gast-Voting'

    proposal_id = fields.Many2one('gl.redaction.proposal', required=True, index=True, ondelete='cascade')
    voter_key = fields.Char(required=True, index=True)
    choice = fields.Selection([('yes', 'Ja'), ('no', 'Nein')], required=True)
    _unique_voter = models.Constraint('UNIQUE(proposal_id, voter_key)', 'Pro Konto und Vorschlag ist nur eine Stimme möglich.')
