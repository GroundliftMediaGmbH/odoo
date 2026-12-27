"""Editable presentation strings, with independent contextual safety fallbacks."""
import re
from odoo import api,fields,models
from odoo.exceptions import AccessError,ValidationError

PLACEHOLDER=re.compile(r'\{[a-zA-Z_][a-zA-Z0-9_]*\}')
# These actions/data have a separate, non-optional function when actually
# needed for consent revocation, legal access, or a payment/fulfilment.
# Ordinary navigation (Home, Kino, Tickets, Meine Tickets, etc.) is not here.
REQUIRED_CONTEXT=frozenset({
    'Geräteverbindung aufheben','Freundesfreigabe ausschalten','Auffindbarkeit und Kontaktvorschläge löschen','Telefonnummer und automatische Verbindungen löschen','Merkliste und Tickets nicht mehr teilen','Merkliste und Ticketpläne nicht mehr teilen','Weiter zu Groundlift',
    'Einstellungen','Datenschutz','Impressum','Meine Crew verwalten','Weitere Optionen','Freigaben','Mehr zu deinen Kontakten','Gerät verbinden','Ohne Verbindung weiter',
    'Dieses Handy vom Konto trennen','Verbindung aufheben','Standortberechtigung',
    'Anreise-Freigabe beenden','Stoppen','Besuche nicht mehr teilen',
    'Mich nicht mehr über meine Nummer finden lassen','Freundschaft entfernen',
    'Anfrage zurückziehen','Ablehnen','Abmelden','Telefonnummer und gefundene Freundschaften löschen',
    'Abholung: {bar}','Einmalig {price} inkl. MwSt.','· danach {price}',
    'Einmalig {price}','{minutes} Min. gratis reinschnuppern, danach einmalig {price}',
    '{price_label} · eine Wiedergabesitzung','{minutes} Minuten gratis reinschnuppern',
    'Jetzt kaufen – {price}','Bereits bezahlt','Bezahlt','Abgeholt',
    'Storniert / keine gültige Zahlung','Zahlung noch nicht bestätigt',
    'Zahlung noch nicht bestätigt.','Zahlung nicht mehr gültig. Bitte an Groundlift wenden.',
    'Bitte zeige diese Bestätigung mit deiner Abholnummer vor. Die Ausgabe bestätigt deine Abholung im Live-Display.',
    'Einlass-QR-Code','Kein Barcode verfügbar. Bitte Buchungsbestätigung verwenden.',
    'Bereits eingecheckt',
    'In Vorbereitung','Deine Bestellung ist abholbereit','Diese Bestellung wurde bereits abgeholt.',
    '· {quantity} verfügbar',
    'Du löst diese Bestellung von der Veranstaltung. Alle enthaltenen Getränke und Snacks bleiben bezahlt und können bei einem nächsten Besuch aus deinem Guthaben bestellt werden. Die bisherige Abholnummer wird ungültig.',
    'Deine Bestellung ist bereits zubereitet. Bitte hole sie nicht mehr mit der alten Nummer ab, wenn du sie zurücklegst.',
    'Diese Bestellung kann nicht zurückübertragen werden.',
    'Deine Produkte sind wieder in deinem Guthaben.',

})

class AppText(models.Model):
    _name='gl.app.text'
    _description='Groundlift App-Text'
    _rec_name='source'
    _order='area,source,id'
    key=fields.Char(required=True,index=True,readonly=True)
    kind=fields.Selection([('text','Text / Button'),('tile','Kachel')],default='text',required=True,index=True,readonly=True,string='Elementtyp')
    area=fields.Char(required=True,readonly=True,string='Bereich')
    source=fields.Text(required=True,readonly=True,string='Originaltext')
    replacement=fields.Text(string='Eigener Text',help='Leer = Originaltext. Nur Text, kein HTML. Platzhalter {…} beibehalten.')
    visible=fields.Boolean(default=True,string='Anzeigen')
    protected=fields.Boolean(readonly=True,string='Historische Kennzeichnung')
    fixed=fields.Boolean(readonly=True,string='Pflichtinformation im konkreten Vorgang')
    _unique_key=models.Constraint('UNIQUE(key)','Dieser Textschlüssel ist bereits vorhanden.')

    @api.constrains('replacement','visible','protected','fixed','source','kind')
    def _check_copy(self):
        for row in self:
            if row.kind=='tile' and row.replacement:raise ValidationError('Kacheln haben eine eigene Sichtbarkeit. Texte bitte separat bearbeiten.')
            if row.replacement and len(row.replacement)>4000:raise ValidationError('App-Texte dürfen höchstens 4000 Zeichen lang sein.')
            if row.replacement and sorted(PLACEHOLDER.findall(row.replacement))!=sorted(PLACEHOLDER.findall(row.source)):
                raise ValidationError('Bitte alle vorhandenen Platzhalter unverändert beibehalten.')

    def write(self,vals):
        if not self.env.su and set(vals)-{'replacement','visible'}:raise AccessError('Nur eigener Text und Sichtbarkeit sind änderbar.')
        return super().write(vals)

    @api.model
    def _overrides(self,legacy=False):
        # Older Android releases lack contextual fallbacks. Keep their former
        # protection, while new clients receive every saved visibility choice.
        rows=self.sudo().search([('kind','=','text'),'|',('replacement','!=',False),('visible','=',False)])
        return {r.source:{
            'text':r.source if legacy and r.fixed else (r.replacement or r.source),
            'visible':bool(r.visible or (legacy and (r.protected or r.fixed))),
            'fixed':bool(r.fixed),
        } for r in rows}

    @api.model
    def _tile_overrides(self):
        return {r.key:False for r in self.sudo().search([('kind','=','tile'),('visible','=',False)])}

    def action_reset(self):
        self.write({'replacement':False,'visible':True})
        return True
