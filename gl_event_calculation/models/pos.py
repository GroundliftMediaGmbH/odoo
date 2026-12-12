import logging
from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

_logger=logging.getLogger(__name__)

class PosConfig(models.Model):
    _inherit='pos.config'
    gl_calc_bar_enabled=fields.Boolean(string='Bar-Kasse für Veranstaltungskalkulation', help='Nur ausdrücklich markierte Kassen werden automatisch zugeordnet. Mischbetrieb nur bei eindeutiger Sitzungszuordnung.')
    gl_calc_bar_category_ids=fields.Many2many('pos.category', relation='gl_calc_pos_config_bar_category_rel', column1='config_id', column2='category_id', string='Bar-Produktkategorien', help='Nur diese POS-Kategorien (direkte Produktzuordnung); leer = alle geeigneten Produkte außer Tickets, Trinkgeld, Anzahlungen und explizit ausgeschlossenen Produkten.')

class ProductTemplate(models.Model):
    _inherit='product.template'
    gl_calc_exclude_bar=fields.Boolean(string='Nicht als Barumsatz zählen',help='Z. B. Gutscheine, Merchandise oder sonstige nicht zur Bar gehörende Produkte.')

class PosSession(models.Model):
    _inherit='pos.session'
    gl_calc_event_id=fields.Many2one('event.event',string='Veranstaltung (Bar-Kalkulation)',index=True,copy=False,ondelete='set null',help='Die gesamte Bar-Sitzung wird genau einer Veranstaltung zugerechnet. Bei gemischten Sitzungen nicht automatisch zuordnen.')
    gl_calc_assignment=fields.Selection([('auto','Automatisch'),('manual','Manuell'),('ignore','Nicht zuordnen')],string='Zuordnung',copy=False,help='Nicht zuordnen verhindert eine spätere automatische Zuordnung. Manuelle Auswahl hat Vorrang.')
    gl_calc_assign_checked=fields.Datetime(copy=False,readonly=True)

    @api.constrains('gl_calc_event_id','config_id','gl_calc_assignment')
    def _gl_calc_check_company(self):
        for session in self:
            if session.gl_calc_event_id and session.gl_calc_event_id.company_id != session.config_id.company_id:
                raise ValidationError(_('Kasse und Veranstaltung müssen derselben Firma angehören.'))
            if session.gl_calc_assignment=='ignore' and session.gl_calc_event_id:
                raise ValidationError(_('Bei „Nicht zuordnen“ bitte die Veranstaltung entfernen.'))

    def write(self,vals):
        watched={'gl_calc_event_id','gl_calc_assignment','state'}&set(vals)
        old=self.sudo().mapped('gl_calc_event_id') if watched else self.env['event.event'].browse()
        if 'gl_calc_event_id' in vals and not (self.env.su and self.env.context.get('gl_calc_auto_assign')):
            vals=dict(vals)
            if 'gl_calc_assignment' not in vals or vals['gl_calc_assignment']=='auto':
                vals['gl_calc_assignment']='manual' if vals['gl_calc_event_id'] else 'ignore'
        result=super().write(vals)
        if watched and not self.env.context.get('gl_calc_auto_assign'):
            # Never prevent a financial POS close just because supplementary analytics failed.
            for event in (old|self.sudo().mapped('gl_calc_event_id')):
                try:
                    with self.env.cr.savepoint():
                        event.sudo()._gl_calc_recalculate(refresh=True)
                except Exception:
                    _logger.exception('Bar calculation after POS update failed for event %s; cron will retry',event.id)
        return result

    @api.model
    def _gl_calc_auto_assign(self):
        now=fields.Datetime.now()
        sessions=self.sudo().search([('gl_calc_event_id','=',False),('gl_calc_assignment','not in',['manual','ignore']),('config_id.gl_calc_bar_enabled','=',True),('state','=','closed'),('start_at','>=',now-timedelta(days=365))],order='gl_calc_assign_checked asc NULLS FIRST, id',limit=150)
        Event=self.env['event.event'].sudo()
        for session in sessions:
            with self.env.cr.savepoint():
                session.with_context(gl_calc_auto_assign=True).write({'gl_calc_assign_checked':now})
                orders=session.order_ids.filtered(lambda o:o.state in ('paid','done','invoiced'))
                dates=orders.mapped('date_order')
                if not dates or not session.start_at or not session.stop_at: continue
                first,last=min(dates),max(dates)
                # Include every potentially competing event, even ones that disabled auto-assignment.
                candidates=Event.search([('company_id','=',session.config_id.company_id.id),('date_begin','<=',last+timedelta(days=2)),('date_end','>=',first-timedelta(days=2))])
                overlaps=Event.browse(); containing=Event.browse()
                for event in candidates:
                    if not event.date_begin or not event.date_end: continue
                    if 'kanban_state' in event._fields and event.kanban_state=='cancel': continue
                    start,end=event._gl_calc_window()
                    if first<=end and last>=start: overlaps|=event
                    if first>=start and last<=end: containing|=event
                if len(overlaps)==1 and overlaps==containing and containing.gl_calc_bar_auto:
                    session.with_context(gl_calc_auto_assign=True).write({'gl_calc_event_id':containing.id,'gl_calc_assignment':'auto'})
        return True
