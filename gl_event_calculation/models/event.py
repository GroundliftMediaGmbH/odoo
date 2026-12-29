# -*- coding: utf-8 -*-
import logging
import math
from collections import defaultdict
from datetime import timedelta
from lxml import etree
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from .formulas import SPEC, DERIVED, SOURCE_KEYS, calculate
from odoo.addons.gl_event_ticket_revenue_sync.models.deal_math import deal_amount
from odoo.tools.misc import formatLang

_logger = logging.getLogger(__name__)
PAID = ('paid','done','invoiced')
SELECT = [(key, ('SOLL – ' if key.startswith('soll') else 'IST – ') + spec[1]) for key,spec in SPEC.items()]

class EventEvent(models.Model):
    _inherit = 'event.event'

    # Stored fallback fields, never overwrite a database-defined computed Studio field.
    for _key, (_name, _label, _help) in SPEC.items():
        locals()['gl_calc_'+_key] = fields.Float(string=_label, help=_help, copy=False, digits=(16,4 if _key=='ist_factor' else 2))
    del _key, _name, _label, _help

    gl_calc_initialized = fields.Boolean(copy=False, readonly=True)
    gl_calc_enabled = fields.Boolean(string='Kalkulationsautomatik aktiv', default=True, copy=False, help='Deaktiviert Quellübernahme und automatische Folgeformeln; manuelle Eingaben bleiben erhalten.')
    gl_calc_plan_frozen = fields.Boolean(string='Planungsquellen eingefroren', copy=False, help='Automatisch ab Veranstaltungsbeginn. Manuelle Änderungen und Folgeformeln bleiben möglich.')
    gl_calc_expected_people = fields.Integer(string='Erwartete Teilnehmer (0 = Kapazität/Reservierungen)', help='Für Barprognose und Break-even. Bei 0: begrenzte Kapazität, sonst verbindliche Registrierungen und Gästeliste.', copy=False)
    gl_calc_actual_people = fields.Integer(string='Tatsächliche Teilnehmer (0 = Check-ins)', help='Manuelle Ist-Anzahl für historische Barprognosen; 0 verwendet reguläre und Gästelisten-Check-ins.', copy=False)
    gl_calc_tax_rate = fields.Float(string='Ticketsteuer % (−1 = automatisch)', default=-1, copy=False, help='Optionaler expliziter Satz für manuell abweichende Bruttowerte, wenn keine belastbare Nettoquote vorhanden ist. 0 ist steuerfrei.')
    gl_calc_overrides = fields.Json(copy=False, readonly=True)
    gl_calc_backup = fields.Json(copy=False, readonly=True)
    gl_calc_legacy_cleared = fields.Json(copy=False, readonly=True)
    gl_calc_storage_map = fields.Json(copy=False, readonly=True)
    gl_calc_backup_text = fields.Text(string='Gesicherte Altwerte', compute='_gl_calc_compute_display')
    gl_calc_locked_text = fields.Text(string='Manuell fixierte Felder', compute='_gl_calc_compute_display')
    gl_calc_status = fields.Text(string='Datenquellen und Hinweise', copy=False, readonly=True)
    gl_calc_last_refresh = fields.Datetime(string='Letzte Aktualisierung', copy=False, readonly=True)
    gl_calc_reset_field = fields.Selection(SELECT, string='Feld auswählen', copy=False)
    gl_calc_session_ids = fields.One2many('pos.session','gl_calc_event_id', string='Zugeordnete Bar-Kassensitzungen', copy=False)
    gl_calc_bar_ready = fields.Boolean(copy=False, readonly=True)
    gl_calc_plan_ratio = fields.Float(copy=False, readonly=True, digits=(16,8))
    gl_calc_plan_ratio_known = fields.Boolean(copy=False, readonly=True)
    gl_calc_bar_auto = fields.Boolean(string='Bar-Kassensitzungen automatisch zuordnen', default=True, copy=False)

    # False at schema initialization: an upgrade never enables existing events.
    # default_get/create opt in newly created events explicitly.
    gl_calc_deal_enabled = fields.Boolean(string='Neue Ticket-/Doordeal-Kalkulation', default=False, copy=False,
        help='Neue Veranstaltungen sind automatisch aktiv. Bestehende können einzeln umgestellt werden.')
    gl_calc_deal_artist_vat = fields.Float(string='USt. Künstlergage (%)', default=7.0, copy=False,
        help='Gilt nur für die Künstlergage. Der Ticketsteuersatz bleibt unverändert.')
    gl_calc_deal_show_net = fields.Boolean(string='netto', default=False, copy=False)
    gl_calc_deal_artist_gross = fields.Monetary(string='Künstlergage brutto', currency_field='currency_id', readonly=True, copy=False, groups='base.group_user')
    gl_calc_deal_artist_net = fields.Monetary(string='Künstlergage netto', currency_field='currency_id', readonly=True, copy=False, groups='base.group_user')
    gl_calc_deal_artist_valid = fields.Boolean(readonly=True, copy=False, groups='base.group_user')
    gl_calc_deal_warning = fields.Char(string='Hinweis zur Künstlergage', readonly=True, copy=False, groups='base.group_user')
    gl_calc_deal_artist_display = fields.Monetary(string='Künstlergage', currency_field='currency_id', compute='_gl_calc_deal_display', groups='base.group_user')
    gl_calc_deal_sales_display = fields.Char(string='Verkäufe', compute='_gl_calc_deal_display', groups='base.group_user')
    gl_calc_deal_backup = fields.Json(readonly=True, copy=False, groups='base.group_user')
    gl_calc_deal_ticket_share_ids = fields.One2many(
        'gl.event.deal.ticket.share', 'event_id', string='Individuelle Gagenbasis je Ticket',
        copy=False, groups='event.group_event_user',
        help='Für ausgewählte Ticketkategorien gilt der hier definierte Basisbetrag vor Doordeal. Ohne Eintrag gilt der reguläre Ticketpreis ohne VVK-Gebühr.')
    gl_calc_deal_basis_display = fields.Monetary(
        string='Gagenbasis (brutto, ohne VVK)', currency_field='currency_id',
        compute='_gl_calc_deal_display', groups='base.group_user')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if 'gl_calc_deal_enabled' in fields_list and 'default_gl_calc_deal_enabled' not in self.env.context:
            values['gl_calc_deal_enabled'] = True
        return values

    @api.constrains('gl_calc_deal_artist_vat', 'gl_calc_deal_enabled', 'gl_calc_enabled')
    def _gl_calc_deal_validate(self):
        for event in self:
            if not event.gl_calc_deal_enabled:
                continue
            if not math.isfinite(event.gl_calc_deal_artist_vat) or not 0 <= event.gl_calc_deal_artist_vat <= 100:
                raise ValidationError(_('USt. der Künstlergage muss zwischen 0 und 100 % liegen.'))
            if not event.gl_calc_enabled:
                raise ValidationError(_('Bitte zuerst die neue Ticket-/Doordeal-Kalkulation deaktivieren, wenn die Kalkulationsautomatik ausgeschaltet werden soll.'))

    @api.depends('gl_calc_deal_show_net','gl_calc_deal_artist_gross','gl_calc_deal_artist_net',
                 'gl_ticket_vvk_gross_source','gl_ticket_ak_gross_source','gl_ticket_gross_source','gl_ticket_vvk_fee_source',
                 'gl_ticket_deal_adjustment_source','gl_ticket_source_known','currency_id')
    def _gl_calc_deal_display(self):
        for event in self:
            event.gl_calc_deal_artist_display = event.gl_calc_deal_artist_net if event.gl_calc_deal_show_net else event.gl_calc_deal_artist_gross
            currency = event.currency_id or event.company_id.currency_id or self.env.company.currency_id
            event.gl_calc_deal_basis_display = event._gl_calc_deal_basis() if event.gl_ticket_source_known else 0.0
            fmt = lambda amount: formatLang(self.env, amount, currency_obj=currency)
            event.gl_calc_deal_sales_display = (
                '%s VVK + %s AK = %s' % (
                    fmt(event.gl_ticket_vvk_gross_source), fmt(event.gl_ticket_ak_gross_source), fmt(event.gl_ticket_gross_source))
                if event.gl_ticket_source_known else _('Umsätze noch nicht synchronisiert'))

    def _gl_calc_deal_basis(self, source=None):
        """Actual gross ticket revenue less fees, with contractual allocations."""
        self.ensure_one()
        event = self.sudo()
        def amount(key):
            return source.get(key, 0.0) if source is not None else event[key]
        currency = event.currency_id or event.company_id.currency_id or event.env.company.currency_id
        return currency.round(amount('gl_ticket_vvk_gross_source') + amount('gl_ticket_ak_gross_source')
                              - amount('gl_ticket_vvk_fee_source') + amount('gl_ticket_deal_adjustment_source'))

    def _gl_calc_deal_amounts(self, source=None):
        """Read Studio metadata defensively. A selection of '0' is a valid deal."""
        self.ensure_one()
        event = self.sudo()
        if not event.gl_calc_deal_enabled:
            return None, ''
        if 'x_studio_doordeal' not in event._fields:
            return None, 'Doordeal-Feld fehlt (x_studio_doordeal).'
        raw = event['x_studio_doordeal']
        if raw is False or raw is None or raw == '':
            return None, 'Doordeal fehlt – bitte in den Basisdaten hinterlegen.'
        try:
            share = float(raw)
            guarantee = float(event['x_studio_garantiegage'] or 0) if 'x_studio_garantiegage' in event._fields else 0.0
        except (TypeError, ValueError):
            return None, 'Doordeal oder Garantiegage ungültig.'
        if 'x_studio_garantiegage' not in event._fields:
            return None, 'Garantiegage-Feld fehlt (x_studio_garantiegage).'
        if source is None and not event.gl_ticket_source_known:
            return None, 'Ticketumsätze noch nicht synchronisiert.'
        currency = event.currency_id or event.company_id.currency_id or event.env.company.currency_id
        result = deal_amount(event._gl_calc_deal_basis(source), 0.0, 0.0, share, guarantee,
                             event.gl_calc_deal_artist_vat, currency.round)
        return (result, '') if result is not None else (None, 'Doordeal/Garantiegage oder Gagensteuer ungültig.')

    @api.constrains('gl_calc_expected_people','gl_calc_actual_people','gl_calc_tax_rate')
    def _gl_calc_validate(self):
        for event in self:
            if event.gl_calc_expected_people < 0 or event.gl_calc_actual_people < 0 or not math.isfinite(event.gl_calc_tax_rate) or not (event.gl_calc_tax_rate == -1 or 0 <= event.gl_calc_tax_rate <= 100):
                raise ValidationError(_('Teilnehmerzahlen dürfen nicht negativ sein; Ticketsteuer −1 oder 0–100 %.'))

    @api.model
    def _gl_calc_fieldmap(self):
        result = {}
        for key,(original,_,__) in SPEC.items():
            fld=self._fields.get(original)
            if fld and fld.type in ('float','monetary','integer') and fld.store and not fld.compute and not fld.related:
                result[key]=original
            else:
                result[key]='gl_calc_'+key
        return result

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        result=super().fields_get(allfields, attributes)
        for key,(original,label,helptext) in SPEC.items():
            for name in {original,'gl_calc_'+key}:
                if name in result and (not attributes or 'help' in attributes):
                    result[name]['help']=helptext+' Manuelle Änderung und Speichern fixiert dieses Feld. Folgeformeln werden neu berechnet. Zurücksetzen unter Kalkulationsautomatik.'
        return result

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view=super()._get_view(view_id, view_type, **options)
        if view_type != 'form':
            return arch,view
        mapping=self._gl_calc_fieldmap()
        for key,(original, label, helptext) in SPEC.items():
            active=mapping[key]
            # Both original Studio form and the supplied fallback form use the active storage.
            for node in arch.xpath("//field[@name='%s' or @name='%s']" % (original,'gl_calc_'+key)):
                if node.get('name') != active:
                    node.set('name',active)
                    for attr in ('widget','options','domain','context','force_save'):
                        node.attrib.pop(attr,None)
                node.set('readonly','0')
                node.set('string',label)
            if original != active:
                for node in arch.xpath("//label[@for='%s']" % original):
                    node.set('for',active)
        # Show separate electricity lines in the pre-existing Studio calculation, not just in the new tab.
        for side in ('soll','ist'):
            other=mapping[side+'_other']; energy=mapping[side+'_energy']
            for node in arch.xpath("//field[@name='%s']" % other):
                # The supplied backup page already contains a separate field.
                if any(parent.get('name')=='gl_calc_values_page' for parent in node.iterancestors('page')):
                    continue
                if node.getparent() is not None:
                    node.addnext(etree.Element('field',name=energy,string='Stromkosten'))
        existing = {n.get('name') for n in arch.xpath("//field") if not any(parent.get('name')=='gl_calc_values_page' for parent in n.iterancestors('page'))}
        if set(mapping.values()).issubset(existing):
            for page in arch.xpath("//page[@name='gl_calc_values_page']"):
                page.set('invisible','1')
        # Final combined architecture, including Studio. No assumption about
        # the user's Studio view XML ID or whether the native field is writable.
        def hide_when(node, expression, attr='invisible'):
            previous = node.get(attr)
            node.set(attr, '(%s) or (%s)' % (previous, expression) if previous else expression)

        for node in list(arch.xpath("//field[@name='%s']" % mapping['ist_artist'])):
            old_invisible = node.get('invisible')
            old_label = node.get('nolabel')
            def new_artist_field(name, **attrs):
                field = etree.Element('field', name=name, **attrs)
                if old_invisible:
                    field.set('invisible', '(%s) or not gl_calc_deal_enabled' % old_invisible)
                else:
                    field.set('invisible', 'not gl_calc_deal_enabled')
                return field
            hide_when(node, 'gl_calc_deal_enabled')
            display = new_artist_field('gl_calc_deal_artist_display', string='Künstlergage', readonly='1')
            if old_label:
                display.set('nolabel', old_label)
            hide_when(display, 'not gl_calc_deal_artist_valid')
            node.addnext(display)
            basis = new_artist_field('gl_calc_deal_basis_display', readonly='1')
            hide_when(basis, 'not gl_ticket_source_known')
            display.addnext(basis)
            net = new_artist_field('gl_calc_deal_show_net', string='netto')
            hide_when(net, 'not gl_calc_deal_artist_valid')
            display.addnext(net)
            warning = new_artist_field('gl_calc_deal_warning', string='Hinweis zur Gage', readonly='1')
            hide_when(warning, 'not gl_calc_deal_warning')
            net.addnext(warning)

        # Protect the effective gross/net source fields against divergence in
        # the opted-in events only; their original editor remains for legacy.
        for key in ('ist_gross','ist_net'):
            for node in arch.xpath("//field[@name='%s']" % mapping[key]):
                hide_when(node, 'gl_calc_deal_enabled', 'readonly')

        # Use the same combined currency total in the native Sales smart
        # button, keeping its action and the existing display for old events.
        for node in list(arch.xpath("//div[@name='button_box']//field[@name='sale_price_total']")):
            button = next(node.iterancestors('button'), None)
            if button is None:
                continue
            original_invisible = button.get('invisible')
            if original_invisible:
                button.set('invisible', '(not gl_calc_deal_enabled) and (%s)' % original_invisible)
            hide_when(node, 'gl_calc_deal_enabled')
            # Native Odoo 19 has a separate o_stat_text label and a monetary
            # field inside o_stat_value. A nested statinfo adds another label,
            # as seen on Staging. Reuse its original label with a plain Char.
            outer_label = button.xpath(".//*[contains(concat(' ', normalize-space(@class), ' '), ' o_stat_text ')]")
            attrs = {'name':'gl_calc_deal_sales_display', 'invisible':'not gl_calc_deal_enabled',
                     'readonly':'1', 'nolabel':'1', 'class':'text-wrap'}
            if not outer_label and not button.get('string') and node.get('widget') == 'statinfo':
                attrs.update(widget='statinfo', string='Verkäufe')
            node.addnext(etree.Element('field', **attrs))

        # Locate the real Studio Basisdaten group by the contract fields. The
        # exact view ID/currency field name is database-specific. Insert once
        # after Währung (fall back to guarantee/Doordeal, or control page).
        target = None
        deal_nodes = arch.xpath("//field[@name='x_studio_doordeal']")
        for deal_node in deal_nodes:
            group = next(deal_node.iterancestors('group'), None)
            if group is None:
                continue
            candidates = group.xpath(".//field")
            currency_nodes = [
                field for field in candidates
                if field.get('invisible') not in ('1', 'True', 'true')
                and (field.get('name') == 'currency_id'
                     or getattr(getattr(self, '_fields', {}).get(field.get('name')), 'comodel_name', None) == 'res.currency'
                     or 'currency' in (field.get('name') or '').lower()
                     or 'wahrung' in (field.get('name') or '').lower()
                     or 'waehrung' in (field.get('name') or '').lower()
                     or (field.get('string') or '').lower() in ('währung', 'currency'))
            ]
            guarantee_nodes = group.xpath(".//field[@name='x_studio_garantiegage']")
            target = (currency_nodes or guarantee_nodes or [deal_node])[-1]
            break

        def ticket_share_editor():
            editor = etree.Element('field', name='gl_calc_deal_ticket_share_ids', nolabel='1', colspan='2',
                                   invisible='not gl_calc_deal_enabled', groups='event.group_event_user')
            lines = etree.SubElement(editor, 'list', editable='bottom')
            etree.SubElement(lines,'field',name='event_id',column_invisible='1')
            etree.SubElement(lines,'field',name='currency_id',column_invisible='1')
            etree.SubElement(lines,'field',name='ticket_id',
                             domain="[('event_id', '=', parent.id), ('gl_is_guestlist_summary_ticket', '=', False)]",
                             options="{'no_create': True, 'no_open': True}")
            etree.SubElement(lines,'field',name='gross_amount')
            return editor

        section = etree.Element('separator', string='Individuelle Gagenbasis je Ticket',
                                invisible='not gl_calc_deal_enabled', groups='event.group_event_user', colspan='2')
        editor = ticket_share_editor()
        if target is not None:
            # Currency can be inside an inline div. Put the editor at the
            # group level to keep the two-column form layout intact.
            parent = target.getparent()
            while parent is not None and parent.tag != 'group' and parent.tag != 'page':
                target, parent = parent, parent.getparent()
            target.addnext(section)
            section.addnext(editor)
        else:
            controls = arch.xpath("//page[@name='gl_calc_control_page']")
            if controls:
                container = etree.SubElement(controls[0], 'group')
                container.append(section)
                container.append(editor)

        # The list renderer uses column_invisible with parent (event.event).
        # Distinct field names keep Odoo's old price editor unchanged and
        # avoid duplicate field names in an editable one2many list.
        for node in list(arch.xpath("//field[@name='event_ticket_ids']/list/field[@name='price']")):
            original = node.get('column_invisible')
            for field_name in ('currency_id', 'gl_is_guestlist_summary_ticket'):
                if not node.getparent().xpath('./field[@name="%s"]' % field_name):
                    node.addprevious(etree.Element('field', name=field_name, column_invisible='1'))
            hide_when(node, 'parent.gl_calc_deal_enabled', 'column_invisible')
            def new_ticket_field(name, **attrs):
                field = etree.Element('field', name=name, **attrs)
                hide_when(field, 'not parent.gl_calc_deal_enabled', 'column_invisible')
                if original:
                    hide_when(field, original, 'column_invisible')
                return field
            net = new_ticket_field('gl_deal_net_price', readonly='1')
            gross = new_ticket_field('gl_deal_gross_price')
            fee = new_ticket_field('gl_deal_vvk_fee', readonly='1')
            channel = new_ticket_field('gl_deal_sale_channel')
            # Keep original price readonly constraints on the gross input
            # (e.g. Studio restrictions). The native price is written by inverse.
            if node.get('readonly'):
                gross.set('readonly', node.get('readonly'))
            hide_when(gross, 'gl_is_guestlist_summary_ticket', 'readonly')
            hide_when(channel, 'gl_is_guestlist_summary_ticket', 'readonly')
            node.addnext(net); net.addnext(gross); gross.addnext(fee); fee.addnext(channel)
        return arch,view

    @api.depends('gl_calc_overrides','gl_calc_backup','gl_calc_legacy_cleared')
    def _gl_calc_compute_display(self):
        for event in self:
            event.gl_calc_locked_text='\n'.join(dict(SELECT).get(k,k) for k in (event.gl_calc_overrides or [])) or 'Keine'
            backup=event.gl_calc_backup or {}
            event.gl_calc_backup_text='\n'.join('%s: %s' % (dict(SELECT).get(k,k),v) for k,v in backup.items()) or 'Noch keine Sicherung'
            if event.gl_calc_legacy_cleared:
                event.gl_calc_backup_text += '\n\nAutomatisch bereinigt (Übereinstimmung mit Altquelle): '+', '.join(dict(SELECT).get(k,k) for k in event.gl_calc_legacy_cleared)

    def _gl_calc_values(self):
        self.ensure_one()
        return {key:(float(self[name] or 0) if math.isfinite(float(self[name] or 0)) else 0.0) for key,name in self._gl_calc_fieldmap().items()}

    def _gl_calc_people(self, actual=False):
        self.ensure_one()
        if actual:
            if self.gl_calc_actual_people:
                return self.gl_calc_actual_people
            registrations=self.env['event.registration'].sudo().search_count([('event_id','=',self.id),('state','=','done'),('active','=',True)])
            return registrations+sum(self._guestlist_counted_lines().filtered('checked_in').mapped('quantity_int'))
        if self.gl_calc_expected_people:
            return self.gl_calc_expected_people
        if self.seats_limited and self.seats_max:
            return self.seats_max
        return int(self.seats_taken or 0)+int(self.guestlist_reserved_qty or 0)

    def _gl_calc_bootstrap(self):
        self.ensure_one()
        if self.gl_calc_initialized:
            return
        mapping=self._gl_calc_fieldmap()
        backup={}
        vals={}
        for key,(original,_,__) in SPEC.items():
            if original in self._fields and self._fields[original].type in ('float','integer','monetary'):
                number=float(self[original] or 0)
                backup[key]=number if math.isfinite(number) else str(number)
                if mapping[key] != original and math.isfinite(number):
                    vals[mapping[key]]=number
        vals.update(gl_calc_initialized=True,gl_calc_backup=backup,gl_calc_storage_map=mapping)
        cleared=[]
        if backup.get('soll_gross') and isinstance(backup['soll_gross'],(int,float)):
            vals['gl_calc_overrides']=['soll_gross']
        if self.date_end and self.date_end < fields.Datetime.now()-timedelta(days=1):
            vals['gl_calc_plan_frozen']=True
        # Only erase a legacy amount when it matches the persisted HA source (even an invalid source).
        Power=self.env['gl.ha.power.day'].sudo(); Config=self.env['gl.ha.config'].sudo()
        configs=Config.search([])
        for side in ('soll','ist'):
            key=side+'_other'; old=backup.get(key,0)
            if not isinstance(old,(int,float)) or not old:
                continue
            candidates=[]
            for config in configs:
                if side=='soll':
                    candidates.extend([config.power_current_average_cost,config.power_legacy_average_cost])
                    # Historical invalid averages may not equal today's average: retain unless exact evidence exists.
                elif self.date_begin:
                    day=Power._event_local_day(self,config)
                    candidates.extend(Power.search([('config_id','=',config.id),('day','=',day)]).mapped('cost_per_event'))
            if any(abs(old-x)<0.011 for x in candidates if x):
                vals[mapping[key]]=0.0
                cleared.append(key)
        old_staff=backup.get('ist_staff',0)
        if isinstance(old_staff,(int,float)) and old_staff:
            staff=self.env['gl.service.shift'].sudo()._gl_service_cost_values(self)
            if staff.get('gl_service_cost_plan_known') and abs(old_staff-staff.get('gl_service_cost_plan_source',0))<0.011:
                vals[mapping['ist_staff']]=0.0
                cleared.append('ist_staff')
        vals['gl_calc_legacy_cleared']=cleared
        self.with_context(gl_calc_internal=True).write(vals)

    def _gl_calc_ensure_storage(self):
        """After an intentional Studio metadata change, migrate effective editable values."""
        self.ensure_one()
        mapping=self._gl_calc_fieldmap()
        previous=self.gl_calc_storage_map or {}
        if previous==mapping: return
        vals={'gl_calc_storage_map':mapping}
        for key,new in mapping.items():
            old=previous.get(key)
            if old and old!=new and old in self._fields:
                value=float(self[old] or 0)
                if math.isfinite(value): vals[new]=value
        self.with_context(gl_calc_internal=True).write(vals)

    def _gl_calc_window(self):
        self.ensure_one()
        before,after=self._gl_service_get_time_offsets()
        return self.date_begin-timedelta(hours=before),self.date_end+timedelta(hours=after+2)

    def _gl_calc_bar_lines(self):
        """Return exact assigned paid bar lines, including refunds in other closed sessions linked to originals."""
        self.ensure_one()
        sessions=self.sudo().gl_calc_session_ids
        Pos=self.env['pos.order.line'].sudo()
        if not sessions or any(s.state!='closed' for s in sessions):
            return False,Pos.browse(),'Keine zugeordneten oder noch offene Bar-Kassensitzungen.'
        base=Pos.search([('order_id.session_id','in',sessions.ids),('order_id.state','in',PAID)])
        # Refunds follow original event instead of the refund-date event.
        extra=Pos.search([('refunded_orderline_id','in',base.ids),('order_id.state','in',PAID),('order_id.session_id.state','=','closed')]) if base else Pos.browse()
        all_lines=base|extra
        def allowed(line):
            origin=line.refunded_orderline_id or line
            if origin.order_id.session_id not in sessions:
                return False
            product=origin.product_id
            config=origin.order_id.session_id.config_id
            if line.event_ticket_id or origin.event_ticket_id or product.gl_calc_exclude_bar:
                return False
            if (('tip_product_id' in config._fields and config.tip_product_id == product) or ('down_payment_product_id' in config._fields and config.down_payment_product_id == product)):
                return False
            if 'settle_due_product_id' in config._fields and config.settle_due_product_id==product:
                return False
            if config.gl_calc_bar_category_ids and not (product.pos_categ_ids & config.gl_calc_bar_category_ids):
                return False
            # A sale order already counted outside the POS is not bar revenue by default.
            if origin.sale_order_line_id or origin.sale_order_origin_id:
                return False
            return True
        lines=all_lines.filtered(allowed)
        return True,lines,'%d abgeschlossene Bar-Sitzung(en), %d relevante POS-Position(en).' % (len(sessions),len(lines))

    def _gl_calc_bar_history(self):
        self.ensure_one()
        company=self.company_id or self.env.company
        cutoff=min(self.date_begin or fields.Datetime.now(),fields.Datetime.now())
        candidates=self.sudo().search([('id','!=',self.id),('company_id','=',company.id),('date_end','<',cutoff),('gl_calc_session_ids','!=',False)],order='date_end desc,id desc',limit=100)
        people=0; revenue=0.0; quantities=defaultdict(float); count=0
        for event in candidates:
            n=event._gl_calc_people(actual=True)
            ready,lines,note=event._gl_calc_bar_lines()
            if not ready or n<=0:
                continue
            people+=n; count+=1
            for line in lines:
                revenue+=self._gl_ticket_currency(line.price_subtotal,line.currency_id,line.order_id.date_order)
                quantities[line.product_id.id]+=line.qty
            if count>=20: break
        if not people:
            return None,None,'Keine historischen abgeschlossenen Bar-Sitzungen mit dokumentierter Teilnehmerzahl.'
        cost=0.0; missing=[]
        for pid,qty in quantities.items():
            product=self.env['product.product'].sudo().browse(pid).with_company(company)
            price=product.standard_price
            if qty>0 and price<=0 and product.type!='combo':
                missing.append(product.display_name)
            cost+=self._gl_ticket_currency(qty*price,company.currency_id,fields.Date.today())
        note='%s Vergleichsveranstaltungen, %s anwesende Personen, %.2f Netto-Barumsatz/Kopf.' % (count,people,revenue/people)
        if missing: note+=' Einkaufskosten fehlen/0: '+', '.join(missing[:8])+'; SOLL-Wareneinsatz nicht überschrieben.'
        return revenue/people,None if missing else cost/people,note

    def _gl_calc_single_ticket_plan(self, expected):
        self.ensure_one()
        tickets=self.event_ticket_ids.filtered(lambda t:not t.gl_is_guestlist_summary_ticket and t.product_id)
        if expected<=0 or len(tickets)!=1 or tickets.price<=0:
            return None, None
        ticket=tickets
        company=self.company_id or self.env.company
        currency=self.currency_id or company.currency_id
        free=sum(self._guestlist_counted_lines().filtered(lambda l:l.price_option_id.is_free).mapped('quantity_int'))
        quantity=max(0,expected-free)
        taxes=ticket.product_id.taxes_id.filtered(lambda t:t.company_id==company)
        amounts=taxes.with_company(company).compute_all(ticket.price,currency=currency,quantity=quantity,product=ticket.product_id)
        return amounts['total_included'], amounts['total_excluded']

    def _gl_calc_ratios(self, values):
        self.ensure_one()
        ratios={}
        gross=self.gl_ticket_gross_source; net=self.gl_ticket_net_source
        explicit=self.gl_calc_tax_rate
        if explicit>=0 and 'ist_gross' in (self.gl_calc_overrides or []):
            ratios['ist']=1/(1+explicit/100)
        elif self.gl_ticket_source_known and abs(gross)>0.000001 and 0<=net/gross<=1.00001:
            ratios['ist']=net/gross
        elif explicit>=0:
            ratios['ist']=1/(1+explicit/100)
        if explicit>=0:
            ratios['soll']=1/(1+explicit/100)
        elif self.gl_calc_plan_ratio_known:
            ratios['soll']=self.gl_calc_plan_ratio
        elif 'ist' in ratios:
            ratios['soll']=ratios['ist']
        else:
            # Derive only if every available paid ticket implies the same simple tax rate.
            tax_rates=set()
            tickets=self.event_ticket_ids.filtered(lambda t:not t.gl_is_guestlist_summary_ticket and t.product_id and t.price>0)
            for ticket in tickets:
                taxes=ticket.product_id.taxes_id.filtered(lambda t:t.company_id==(self.company_id or self.env.company))
                if any(t.amount_type!='percent' for t in taxes):
                    tax_rates.add(None)
                else:
                    tax_rates.add(sum(t.amount for t in taxes))
            if len(tax_rates)==1 and None not in tax_rates:
                rate=tax_rates.pop()
                if rate>=0:
                    ratios['soll']=1/(1+rate/100)
                    ratios.setdefault('ist',ratios['soll'])
        return ratios

    def _gl_calc_recalculate(self, refresh=False):
        for event in self:
            if not event.gl_calc_enabled:
                continue
            # Serialize automation/overrides for this event, then read the current database state.
            event.env.cr.execute('SELECT id FROM event_event WHERE id=%s FOR UPDATE',[event.id])
            event.invalidate_recordset()
            event._gl_calc_bootstrap()
            event._gl_calc_ensure_storage()
            mapping=event._gl_calc_fieldmap(); old=event._gl_calc_values(); values=dict(old)
            locked=set(event.gl_calc_overrides or []); notes=[]; meta={}
            now=fields.Datetime.now(); expected=event._gl_calc_people()
            def source(key,value):
                if key not in locked and value is not None and math.isfinite(value): values[key]=value
            if event.gl_calc_deal_enabled:
                # The three new automatic fields must not retain old manual locks.
                automatic = {'ist_gross','ist_net','ist_artist'}
                if automatic & locked:
                    locked -= automatic
                    meta['gl_calc_overrides'] = sorted(locked)
                amounts, warning = event._gl_calc_deal_amounts()
                meta.update(gl_calc_deal_artist_valid=bool(amounts is not None),
                            gl_calc_deal_warning=warning or False)
                if amounts is not None:
                    gross_artist, net_artist = amounts
                    meta.update(gl_calc_deal_artist_gross=gross_artist, gl_calc_deal_artist_net=net_artist)
                    source('ist_artist', net_artist)
                else:
                    # No valid share: retain the previous internal net-cost value
                    # (and mark it provisional), never publish a guessed amount.
                    meta.update(gl_calc_deal_artist_gross=0.0, gl_calc_deal_artist_net=old.get('ist_artist',0.0))
                    notes.append(warning + ' Bisherige Netto-Gage ist vorläufig.')
            if event.gl_ticket_source_known:
                source('ist_gross',event.gl_ticket_gross_source)
            else: notes.append('Ticketquelle noch nicht synchronisiert.')
            # Existing planned staff / bar sources freeze when the event begins, but allow a first backfill.
            plan_gross=plan_net=None
            if refresh and not event.gl_calc_plan_frozen:
                plan_gross,plan_net=event._gl_calc_single_ticket_plan(expected)
                if plan_gross is not None:
                    source('soll_gross',plan_gross)
                elif 'soll_gross' not in locked:
                    notes.append('SOLL-Ticketbrutto: keine eindeutige einzelne kostenpflichtige Ticketvariante; Planung manuell pflegen.')
                if event.gl_service_cost_plan_known: source('soll_staff',event.gl_service_cost_plan_source)
                if event.gl_ha_power_budget_known and event.env['gl.ha.config'].sudo().search_count([('power_cost_enabled','=',True)])==1: source('soll_energy',event.gl_ha_power_budget_cost)
                if expected>0:
                    per_head,goods,history_note=event._gl_calc_bar_history()
                    notes.append(history_note)
                    if per_head is not None: source('soll_bar',per_head*expected)
                    if goods is not None: source('soll_goods',goods*expected)
                else: notes.append('Keine erwartete Teilnehmerzahl für Barplanung.')
            elif not event.gl_calc_plan_frozen:
                if event.gl_service_cost_plan_known: source('soll_staff',event.gl_service_cost_plan_source)
                if event.gl_ha_power_budget_known and event.env['gl.ha.config'].sudo().search_count([('power_cost_enabled','=',True)])==1: source('soll_energy',event.gl_ha_power_budget_cost)
            elif event.gl_calc_plan_frozen:
                notes.append('Planungsquellen eingefroren; manuelle Änderungen bleiben möglich.')
            if event.gl_service_cost_actual_known: source('ist_staff',event.gl_service_cost_actual_source)
            else: notes.append('IST-Servicekosten fehlen oder sind nicht eindeutig; vorhandener Wert ist bis zur Klärung vorläufig: '+(event.gl_service_cost_source_note or ''))
            configs=event.env['gl.ha.config'].sudo().search([('power_cost_enabled','=',True)])
            energy_known=False
            if len(configs)==1 and event.date_begin:
                config=configs
                Power=event.env['gl.ha.power.day'].sudo()
                day=Power._event_local_day(event,config)
                reading=Power.search([('config_id','=',config.id),('day','=',day),('is_final','=',True)],limit=1)
                if reading and Power._gl_power_valid(config,reading.consumption_kwh,reading.cost_per_event):
                    # Stored per-event allocation may be stale if an event was moved/added.
                    day_events=Power._events_for_day(config,day)
                    if event.id in day_events.ids and day_events:
                        amount=reading.total_cost/len(day_events)
                        if Power._gl_power_valid(config,reading.consumption_kwh,amount):
                            source('ist_energy',amount); energy_known=True
            elif len(configs)>1:
                notes.append('Mehrere aktive HA-Stromkonfigurationen: keine eindeutige Stromkostenübernahme; manuell prüfen.')
            if refresh:
                ready,lines,bar_note=event._gl_calc_bar_lines(); notes.append(bar_note)
                meta['gl_calc_bar_ready']=ready
                if not ready and event.gl_calc_bar_ready and not event.gl_calc_session_ids:
                    source('ist_bar',0.0); source('ist_goods',0.0)
                    notes.append('Letzte Bar-Kassensitzung entfernt; ungesperrte automatische Bar-IST-Werte zurückgesetzt.')
                if ready:
                    bar=sum(event._gl_ticket_currency(l.price_subtotal,l.currency_id,l.order_id.date_order) for l in lines)
                    source('ist_bar',bar)
                    if all(l.is_total_cost_computed and not (l.qty>0 and l.price_subtotal>0 and not l.total_cost and l.product_id.type!='combo' and not l.product_id.with_company(event.company_id or event.env.company).standard_price) for l in lines):
                        source('ist_goods',sum(event._gl_ticket_currency(l.total_cost,l.currency_id,l.order_id.date_order) for l in lines))
                    else: notes.append('POS-Positionskosten fehlen, sind nicht vollständig berechnet oder Einkaufspreis ist 0; IST-Wareneinsatz bleibt unverändert.')
            else:
                notes.append('Barquellen werden mit der nächsten Quellenaktualisierung geprüft.')
            if not energy_known: notes.append('IST-Stromkosten: kein abgeschlossener plausibler Messwert.')
            if not event.gl_ha_power_budget_known and not event.gl_calc_plan_frozen: notes.append('SOLL-Stromkosten: kein plausibler historischer Mittelwert.')
            for side in ('soll','ist'):
                key=side+'_other'
                if abs(values.get(key,0))>1000:
                    notes.append(side.upper()+': auffällige sonstige Kosten; Altwert prüfen, ggf. gezielt löschen. Keine automatische Löschung ohne Quellenbeleg.')
            if event.gl_calc_deal_enabled:
                manual_totals = locked & {'ist_cost','ist_margin','ist_profit','ist_factor','ist_revenue'}
                if manual_totals:
                    notes.append('Doordeal: manuell fixierte Folgewerte bleiben unverändert: ' +
                                 ', '.join(dict(SELECT)[key] for key in sorted(manual_totals)) +
                                 '. Bei Bedarf die Automatik für diese Felder wiederherstellen.')
            ratios=event._gl_calc_ratios(values)
            if plan_gross and plan_net is not None and 'soll_gross' not in locked and event.gl_calc_tax_rate<0:
                ratios['soll']=plan_net/plan_gross
            # When the gross equals the measured source, use exact source net (avoids currency rounding effects).
            if event.gl_ticket_source_known and 'ist_net' not in locked and 'ist_gross' not in locked:
                values['ist_net']=event.gl_ticket_net_source
                local_locked=locked|{'ist_net'}
            else: local_locked=locked
            currency=event.currency_id or (event.company_id or event.env.company).currency_id
            values,formula_notes=calculate(values,local_locked,ratios,expected,currency.round)
            notes+=formula_notes
            if event.gl_ticket_source_note: notes.append(event.gl_ticket_source_note)
            if not event.gl_service_cost_plan_known and not event.gl_calc_plan_frozen: notes.append('SOLL-Service: keine vollständige Schicht-/Lohnquelle.')
            if event.gl_calc_legacy_cleared: notes.append('Verifizierte Altquellen bereinigt; Originalbeträge in Gesicherte Altwerte.')
            incompatible=[spec[1] for key,spec in SPEC.items() if mapping[key]!=spec[0]]
            if incompatible: notes.append('Studio-Felder mit Berechnung/fehlende Felder: editierbarer Ersatz aktiv ('+', '.join(incompatible)+'). Originalwerte nicht überschrieben.')
            if refresh:
                if not event.gl_calc_plan_frozen and 'soll' in ratios:
                    meta.update(gl_calc_plan_ratio=ratios['soll'],gl_calc_plan_ratio_known=True)
                if event.date_begin and event.date_begin<=now: meta['gl_calc_plan_frozen']=True
                meta['gl_calc_last_refresh']=now
            if not refresh and event.gl_calc_status:
                notes.extend(line for line in event.gl_calc_status.splitlines() if 'Vergleichsveranstaltungen' in line or 'Bar-Sitzung' in line or 'historischen abgeschlossenen' in line or 'POS-Positionskosten' in line)
            meta['gl_calc_status']='\n'.join(dict.fromkeys(notes))
            vals={mapping[key]:value for key,value in values.items() if abs(value-old.get(key,0))>0.000001}
            vals.update({k:v for k,v in meta.items() if event[k]!=v})
            if vals: event.with_context(gl_calc_internal=True).write(vals)
        return True

    def _gl_calc_refresh_sources(self):
        for event in self.sudo():
            if not event.gl_calc_enabled: continue
            event.env.cr.execute('SELECT id FROM event_event WHERE id=%s FOR UPDATE',[event.id])
            event.invalidate_recordset()
            event._gl_calc_bootstrap()
            deferred=event.with_context(gl_calc_defer=True)
            deferred._gl_sync_sale_price_total_to_studio_field()
            self.env['gl.service.shift'].sudo().with_context(gl_calc_defer=True)._gl_write_service_staff_event_costs(deferred)
            event._gl_calc_recalculate(refresh=True)
        return True

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            vals = dict(vals)
            # Default in create also covers imports, duplication and integrations.
            vals.setdefault('gl_calc_deal_enabled', self.env.context.get('default_gl_calc_deal_enabled', True))
            if vals['gl_calc_deal_enabled']:
                vals.setdefault('gl_calc_enabled', True)
            prepared.append(vals)
        records=super(EventEvent,self.with_context(gl_deal_rules_parent_write=True)).create(prepared).with_env(self.env)
        mapping=self._gl_calc_fieldmap()
        for event, vals in zip(records,prepared):
            keys={key for key,name in mapping.items() if name in vals and vals[name] not in (False,0,0.0,None)}
            if event.gl_calc_deal_enabled:
                keys -= {'ist_gross','ist_net','ist_artist'}
            if keys:
                event.sudo()._gl_calc_bootstrap()
                event.sudo().with_context(gl_calc_internal=True).write({'gl_calc_overrides':sorted(keys)})
            if event.gl_calc_deal_enabled:
                # A supplemental calculation must not stop callers creating an
                # event when e.g. a service/HA source is temporarily unavailable.
                try:
                    with event.env.cr.savepoint():
                        event.sudo()._gl_calc_bootstrap()
                        event.sudo().with_context(gl_calc_defer=True)._gl_sync_sale_price_total_to_studio_field()
                        event.sudo()._gl_calc_recalculate(refresh=False)
                except Exception:
                    _logger.exception('Initial Doordeal calculation failed for event %s; cron will retry',event.id)
                    event.sudo().with_context(gl_calc_internal=True).write({
                        'gl_calc_deal_artist_valid':False,
                        'gl_calc_deal_warning':'Erste Gagenberechnung fehlgeschlagen; Quellen aktualisieren.'})
            elif keys:
                event.sudo()._gl_calc_recalculate(refresh=False)
        return records

    def write(self, vals):
        if self.env.context.get('gl_calc_internal') and self.env.su:
            return super().write(vals)
        protected={'gl_calc_initialized','gl_calc_overrides','gl_calc_backup','gl_calc_storage_map','gl_calc_legacy_cleared','gl_calc_status','gl_calc_last_refresh','gl_calc_bar_ready','gl_calc_plan_ratio','gl_calc_plan_ratio_known','gl_ticket_gross_source','gl_ticket_net_source','gl_ticket_source_known','gl_ticket_source_note','gl_service_cost_plan_source','gl_service_cost_actual_source','gl_service_cost_plan_known','gl_service_cost_actual_known','gl_service_cost_source_note','gl_ha_power_actual_cost','gl_ha_power_budget_cost','gl_ha_power_actual_known','gl_ha_power_budget_known'}
        protected |= {'gl_ticket_vvk_gross_source','gl_ticket_ak_gross_source','gl_ticket_vvk_fee_source','gl_ticket_deal_adjustment_source',
                      'gl_calc_deal_backup','gl_calc_deal_artist_gross','gl_calc_deal_artist_net',
                      'gl_calc_deal_artist_valid','gl_calc_deal_warning'}
        if not self.env.su and protected.intersection(vals):
            raise UserError(_('Technische Kalkulationsquellen und Sicherungen sind nicht direkt editierbar.'))
        mapping=self._gl_calc_fieldmap(); reverse={name:key for key,name in mapping.items()}
        changes=set(vals)&set(reverse)
        if any(not math.isfinite(float(vals[name] or 0)) for name in changes):
            raise ValidationError(_('Kalkulationswerte müssen endliche Zahlen sein.'))
        settings=set(vals)&{'gl_calc_expected_people','gl_calc_actual_people','gl_calc_tax_rate','gl_calc_plan_frozen','gl_calc_enabled','gl_calc_session_ids','date_begin','date_end'}
        source_change=bool(set(vals)&{'gl_ticket_gross_source','gl_ticket_net_source','gl_ticket_source_known','gl_service_cost_plan_source','gl_service_cost_actual_source','gl_service_cost_plan_known','gl_service_cost_actual_known','gl_ha_power_actual_cost','gl_ha_power_budget_cost','gl_ha_power_actual_known','gl_ha_power_budget_known'})
        # Ignore the new contract inputs for legacy records, unless this
        # write explicitly enables the feature. Retain the old write path.
        deal_fields = {'gl_calc_deal_enabled','gl_calc_deal_artist_vat','x_studio_doordeal','x_studio_garantiegage','gl_calc_deal_ticket_share_ids'}
        rules_change = 'gl_calc_deal_ticket_share_ids' in vals
        deal_settings = bool(deal_fields & vals.keys()) and (
            'gl_calc_deal_enabled' in vals or any(self.mapped('gl_calc_deal_enabled')))
        source_change = source_change or bool({'gl_ticket_vvk_gross_source','gl_ticket_ak_gross_source','gl_ticket_vvk_fee_source','gl_ticket_deal_adjustment_source'} & vals.keys())
        if not changes and not settings and not source_change and not deal_settings:
            return super().write(vals)
        for event in self:
            activating = bool(vals.get('gl_calc_deal_enabled') and not event.gl_calc_deal_enabled)
            enabled_after = vals.get('gl_calc_deal_enabled', event.gl_calc_deal_enabled)
            automatic = {'ist_gross','ist_net','ist_artist'}
            event_vals = dict(vals)
            event_changes = set(changes)
            if enabled_after:
                auto_names = {mapping[key] for key in automatic}
                # Readonly UI entries can be present in form/API writes; ignore
                # only these automatically maintained inputs, not other costs.
                for name in auto_names:
                    event_vals.pop(name, None)
                event_changes -= auto_names
            if activating:
                event.check_access('write')
                event.env.cr.execute('SELECT id FROM event_event WHERE id=%s FOR UPDATE',[event.id])
                event.invalidate_recordset()
                event.sudo()._gl_calc_bootstrap()
                event.sudo()._gl_calc_ensure_storage()
                state = event._gl_calc_values()
                if not event.gl_calc_deal_backup:
                    event.sudo().with_context(gl_calc_internal=True).write({
                        'gl_calc_deal_backup': {'values': {key:state[key] for key in automatic},
                                                'locks': list(event.gl_calc_overrides or [])}})
                event_vals.setdefault('gl_calc_enabled', True)
            if event_changes:
                event.check_access('write')
                event.env.cr.execute('SELECT id FROM event_event WHERE id=%s FOR UPDATE',[event.id])
                event.invalidate_recordset()
                if not event.gl_calc_initialized:
                    event.sudo()._gl_calc_bootstrap()
                event.sudo()._gl_calc_ensure_storage()
            previous={name:event[name] for name in event_changes}
            target = event.with_context(gl_deal_rules_parent_write=True) if rules_change and enabled_after else event
            result=super(EventEvent,target).write(event_vals)
            if event_changes:
                locked=set(event.gl_calc_overrides or [])
                locked.update(reverse[name] for name in event_changes if abs(float(event[name] or 0)-float(previous[name] or 0))>0.000001)
                if locked!=set(event.gl_calc_overrides or []):
                    event.sudo().with_context(gl_calc_internal=True).write({'gl_calc_overrides':sorted(locked)})
            if event.gl_calc_deal_enabled and (activating or deal_settings) and not self.env.context.get('gl_calc_defer'):
                event.sudo()._gl_calc_bootstrap()
                if activating or rules_change:
                    event.sudo().with_context(gl_calc_defer=True)._gl_sync_sale_price_total_to_studio_field()
                event.sudo()._gl_calc_recalculate(refresh=False)
            elif event.gl_calc_initialized and event.gl_calc_enabled and not self.env.context.get('gl_calc_defer'):
                if event_changes or settings:
                    event.sudo()._gl_calc_recalculate(refresh=bool(settings))
                elif source_change:
                    try:
                        with event.env.cr.savepoint():
                            event.sudo()._gl_calc_recalculate(refresh=False)
                    except Exception:
                        _logger.exception('Source updated; calculation retry pending for event %s',event.id)
                        if event.gl_calc_deal_enabled:
                            event.sudo().with_context(gl_calc_internal=True).write({
                                'gl_calc_deal_artist_valid':False,
                                'gl_calc_deal_warning':'Aktualisierung fehlgeschlagen; Quellen aktualisieren.'})
        return True

    def action_gl_calc_sessions(self):
        self.ensure_one(); self.check_access('read')
        if not self.env.user.has_group('point_of_sale.group_pos_manager'):
            raise UserError(_('Nur POS-Verantwortliche dürfen Kassensitzungen zuordnen.'))
        start=(self.date_begin or fields.Datetime.now())-timedelta(days=2)
        end=(self.date_end or fields.Datetime.now())+timedelta(days=2)
        return {'type':'ir.actions.act_window','name':_('Bar-Kassensitzungen zuordnen'),'res_model':'pos.session',
                'view_mode':'list','views':[(self.env.ref('gl_event_calculation.pos_session_assignment_list').id,'list')],
                'domain':[('company_id','=',self.company_id.id),('start_at','>=',start),('start_at','<=',end)],
                'target':'current'}

    def action_gl_calc_refresh(self):
        self.check_access('write')
        if self.env.user.has_group('point_of_sale.group_pos_manager'):
            self.env['pos.session'].sudo()._gl_calc_auto_assign()
        self._gl_calc_refresh_sources()
        return {'type':'ir.actions.client','tag':'reload'}

    def action_gl_calc_unlock(self):
        self.ensure_one(); self.check_access('write')
        key=self.gl_calc_reset_field
        if not key: raise UserError(_('Bitte ein Feld auswählen.'))
        locked=set(self.gl_calc_overrides or []); locked.discard(key)
        self.sudo().with_context(gl_calc_internal=True).write({'gl_calc_overrides':sorted(locked)})
        if self.gl_calc_plan_frozen and key in ('soll_gross','soll_bar','soll_goods','soll_staff','soll_energy'):
            event=self.sudo(); value=None
            if key=='soll_gross':
                value,_=event._gl_calc_single_ticket_plan(event._gl_calc_people())
            elif key in ('soll_bar','soll_goods'):
                per_head,goods,_=event._gl_calc_bar_history()
                unit=per_head if key=='soll_bar' else goods
                if unit is not None: value=unit*event._gl_calc_people()
            elif key=='soll_staff':
                vals=event.env['gl.service.shift']._gl_service_cost_values(event)
                if vals.get('gl_service_cost_plan_known'): value=vals.get('gl_service_cost_plan_source')
            elif key=='soll_energy' and event.gl_ha_power_budget_known:
                value=event.gl_ha_power_budget_cost
            if value is not None:
                event.with_context(gl_calc_internal=True).write({event._gl_calc_fieldmap()[key]:value})
        self._gl_calc_refresh_sources()
        return {'type':'ir.actions.client','tag':'reload'}

    def action_gl_calc_lock(self):
        self.ensure_one(); self.check_access('write')
        if not self.gl_calc_reset_field: raise UserError(_('Bitte ein Feld auswählen.'))
        if self.gl_calc_deal_enabled and self.gl_calc_reset_field in ('ist_gross','ist_net','ist_artist'):
            raise UserError(_('Dieses Feld ist in der neuen Doordeal-Kalkulation automatisch.'))
        self.sudo()._gl_calc_bootstrap()
        locked=set(self.gl_calc_overrides or [])|{self.gl_calc_reset_field}
        self.sudo().with_context(gl_calc_internal=True).write({'gl_calc_overrides':sorted(locked)})
        return {'type':'ir.actions.client','tag':'reload'}

    def action_gl_calc_clear_old_other(self):
        self.ensure_one(); self.check_access('write')
        key=self.gl_calc_reset_field
        if key not in ('soll_other','ist_other'): raise UserError(_('Bitte Sonstige Kosten SOLL oder IST auswählen.'))
        self.sudo()._gl_calc_bootstrap()
        self.write({self._gl_calc_fieldmap()[key]:0.0})
        return {'type':'ir.actions.client','tag':'reload'}

    @api.model
    def _cron_gl_event_calculation(self):
        self.env['pos.session'].sudo()._gl_calc_auto_assign()
        domain=[('gl_calc_enabled','=',True),'|',('date_end','>=',fields.Datetime.now()-timedelta(days=90)),('gl_calc_initialized','=',False)]
        # Old events remain available via explicit refresh; batch oldest refresh first.
        events=self.sudo().search(domain,order='gl_calc_last_refresh asc NULLS FIRST, id',limit=25)
        for event in events:
            try:
                with self.env.cr.savepoint(): event._gl_calc_refresh_sources()
            except Exception:
                _logger.exception('Groundlift calculation failed for event %s',event.id)
                event.with_context(gl_calc_internal=True).write({'gl_calc_status':'Quellenaktualisierung fehlgeschlagen. Odoo-Serverprotokoll prüfen; vorhandene Werte wurden nicht überschrieben.','gl_calc_last_refresh':fields.Datetime.now()})
            if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                break
