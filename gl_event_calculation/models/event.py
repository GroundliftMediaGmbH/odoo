# -*- coding: utf-8 -*-
import logging
import math
from collections import defaultdict
from datetime import timedelta
from lxml import etree
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from .formulas import SPEC, DERIVED, SOURCE_KEYS, calculate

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
        records=super().create(vals_list)
        mapping=self._gl_calc_fieldmap()
        for event, vals in zip(records,vals_list):
            keys={key for key,name in mapping.items() if name in vals and vals[name] not in (False,0,0.0,None)}
            if keys:
                event.sudo()._gl_calc_bootstrap()
                event.sudo().with_context(gl_calc_internal=True).write({'gl_calc_overrides':sorted(keys)})
                event.sudo()._gl_calc_recalculate(refresh=False)
        return records

    def write(self, vals):
        if self.env.context.get('gl_calc_internal') and self.env.su:
            return super().write(vals)
        protected={'gl_calc_initialized','gl_calc_overrides','gl_calc_backup','gl_calc_storage_map','gl_calc_legacy_cleared','gl_calc_status','gl_calc_last_refresh','gl_calc_bar_ready','gl_calc_plan_ratio','gl_calc_plan_ratio_known','gl_ticket_gross_source','gl_ticket_net_source','gl_ticket_source_known','gl_ticket_source_note','gl_service_cost_plan_source','gl_service_cost_actual_source','gl_service_cost_plan_known','gl_service_cost_actual_known','gl_service_cost_source_note','gl_ha_power_actual_cost','gl_ha_power_budget_cost','gl_ha_power_actual_known','gl_ha_power_budget_known'}
        if not self.env.su and protected.intersection(vals):
            raise UserError(_('Technische Kalkulationsquellen und Sicherungen sind nicht direkt editierbar.'))
        mapping=self._gl_calc_fieldmap(); reverse={name:key for key,name in mapping.items()}
        changes=set(vals)&set(reverse)
        if any(not math.isfinite(float(vals[name] or 0)) for name in changes):
            raise ValidationError(_('Kalkulationswerte müssen endliche Zahlen sein.'))
        settings=set(vals)&{'gl_calc_expected_people','gl_calc_actual_people','gl_calc_tax_rate','gl_calc_plan_frozen','gl_calc_enabled','gl_calc_session_ids','date_begin','date_end'}
        source_change=bool(set(vals)&{'gl_ticket_gross_source','gl_ticket_net_source','gl_ticket_source_known','gl_service_cost_plan_source','gl_service_cost_actual_source','gl_service_cost_plan_known','gl_service_cost_actual_known','gl_ha_power_actual_cost','gl_ha_power_budget_cost','gl_ha_power_actual_known','gl_ha_power_budget_known'})
        if not changes and not settings and not source_change:
            return super().write(vals)
        for event in self:
            if changes:
                event.check_access('write')
                event.env.cr.execute('SELECT id FROM event_event WHERE id=%s FOR UPDATE',[event.id])
                event.invalidate_recordset()
                if not event.gl_calc_initialized:
                    event.sudo()._gl_calc_bootstrap()
                event.sudo()._gl_calc_ensure_storage()
            previous={name:event[name] for name in changes}
            result=super(EventEvent,event).write(vals)
            if changes:
                locked=set(event.gl_calc_overrides or [])
                locked.update(reverse[name] for name in changes if abs(float(event[name] or 0)-float(previous[name] or 0))>0.000001)
                if locked!=set(event.gl_calc_overrides or []):
                    event.sudo().with_context(gl_calc_internal=True).write({'gl_calc_overrides':sorted(locked)})
            if event.gl_calc_initialized and event.gl_calc_enabled and not self.env.context.get('gl_calc_defer'):
                if changes or settings:
                    event.sudo()._gl_calc_recalculate(refresh=bool(settings))
                elif source_change:
                    try:
                        with event.env.cr.savepoint():
                            event.sudo()._gl_calc_recalculate(refresh=False)
                    except Exception:
                        _logger.exception('Source updated; calculation retry pending for event %s',event.id)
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
