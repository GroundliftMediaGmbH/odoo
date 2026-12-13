from datetime import timedelta
from odoo import api, fields, models

DEFAULT_PARKING_NOTICE = 'Auf dem Gelände der Alten Brauerei Stegen dürfen Sie bei Abendveranstaltungen auch auf Firmenparkplätzen parken.'

class Settings(models.Model):
    _inherit = 'gl.app.settings'
    travel_enabled = fields.Boolean(string='Freiwillige Anreise-Meldungen', default=False)
    origin_enabled = fields.Boolean(string='Freiwillige IP-Einzugsgebiete', default=False)
    buyer_origin_enabled = fields.Boolean(string='Käufer-Einzugsgebiete (PLZ) aktivieren', default=False, help='Nur nach Prüfung der zulässigen Nutzung von Bestelldaten aktivieren. Testversion: Gruppen ab einem Käuferkontakt. Nur mit eigenen Testdaten verwenden.')
    tickets_enabled = fields.Boolean(string='Gekaufte Veranstaltungstickets im Kundenportal', default=False)
    parking_notice = fields.Text(string='Parkhinweis zur Anreise', default=DEFAULT_PARKING_NOTICE, required=True, help='Dieser öffentliche Hinweis erscheint vor der Navigation in der App und bei gekauften Tickets. Änderungen gelten ohne App-Update.')

    def _public_parking_notice(self):
        self.ensure_one()
        return (self.parking_notice or '').strip() or DEFAULT_PARKING_NOTICE

class TravelEvent(models.Model):
    _name = 'gl.app.travel.event'
    _description = 'Freigabe Anreise-Statistik'
    event_id = fields.Many2one('event.event', required=True, ondelete='cascade', string='Veranstaltung')
    active = fields.Boolean(default=True)
    _unique_event = models.Constraint('unique(event_id)', 'Die Veranstaltung ist bereits konfiguriert.')

class LocationSample(models.Model):
    _name = 'gl.app.location.sample'
    _description = 'Kurzlebige pseudonyme Rastermeldung (kein direkter Benutzerzugriff)'
    _log_access = True
    kind = fields.Selection([('travel','Anreise'),('origin','Einzugsgebiet')], required=True, index=True)
    token_hash = fields.Char(required=True, index=True)
    event_id = fields.Many2one('event.event', ondelete='cascade', index=True)
    day = fields.Date(required=True, index=True)
    lat_cell = fields.Integer(required=True)
    lon_cell = fields.Integer(required=True)
    grid_version = fields.Integer(default=0, help='0 = bisheriges Raster; 1 = neue IP-Auflösung.')
    accuracy_km = fields.Integer(default=0, help='Aufgerundeter GeoIP-Unsicherheitsradius, 0 = unbekannt.')
    region_label = fields.Char()
    expires = fields.Datetime(required=True, index=True)
    _unique_token = models.Constraint('unique(kind, token_hash)', 'Meldung bereits vorhanden.')

    @api.model
    def _purge_expired(self):
        # Bounded batches; expired rows are also excluded from every dashboard query.
        for _ in range(10):
            rows = self.sudo().search([('expires','<=',fields.Datetime.now())], limit=5000)
            if not rows:
                break
            rows.unlink()
