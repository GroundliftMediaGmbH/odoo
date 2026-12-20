import base64
import io
import math
import re
import zipfile
from collections import defaultdict
from functools import lru_cache

from odoo import api, fields, models
from odoo.exceptions import ValidationError

MAX_BYTES = 16 * 1024 * 1024
MAX_TEXT = 48 * 1024 * 1024


def normalize_postcode(value):
    return re.sub(r'\s+', '', (value or '').upper().strip())


@lru_cache(maxsize=4)
def parse_postcodes(encoded, country):
    if len(encoded) > MAX_BYTES * 4 // 3 + 8:
        raise ValueError('Datei zu groß (maximal 16 MB).')
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > MAX_BYTES:
        raise ValueError('Datei zu groß.')
    if raw.startswith(b'PK'):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = [i for i in archive.infolist() if i.filename.rsplit('/',1)[-1].upper() == country + '.TXT']
            if len(entries) != 1 or entries[0].file_size > MAX_TEXT:
                raise ValueError('ZIP muss genau eine passende Länderdatei enthalten (z. B. DE.txt).')
            with archive.open(entries[0]) as stream:
                raw = stream.read(MAX_TEXT + 1)
    if len(raw) > MAX_TEXT:
        raise ValueError('Entpackte Datei zu groß.')
    points = defaultdict(list)
    for line in raw.decode('utf-8-sig').splitlines():
        parts = line.split('\t')
        if len(parts) < 11 or parts[0] != country:
            continue
        code = normalize_postcode(parts[1])
        if not code or len(code) > 16:
            continue
        try:
            lat, lon = float(parts[9]), float(parts[10])
        except ValueError:
            continue
        if not (math.isfinite(lat) and math.isfinite(lon) and -90 < lat < 90 and -180 <= lon < 180):
            continue
        points[code].append((lat, lon, parts[2][:100]))
    if not points:
        raise ValueError('Keine passenden GeoNames-PLZ-Daten für dieses Land gefunden.')
    return {code: (sum(p[0] for p in rows)/len(rows), sum(p[1] for p in rows)/len(rows), ' / '.join(sorted({p[2] for p in rows if p[2]})[:3])) for code, rows in points.items()}


class PostcodeDataset(models.Model):
    _name = 'gl.app.postcode.dataset'
    _description = 'Lokale GeoNames-Postleitzahlreferenz'
    _order = 'country_id'
    _rec_name = 'country_id'
    country_id = fields.Many2one('res.country', required=True, ondelete='restrict', string='Land')
    data_file = fields.Binary(required=True, attachment=True, string='GeoNames ZIP oder TXT')
    filename = fields.Char(string='Dateiname')
    postcode_count = fields.Integer(compute='_compute_count', string='Postleitzahlen')
    _unique_country = models.Constraint('unique(country_id)', 'Für dieses Land gibt es bereits eine Referenzdatei.')

    def _index(self):
        self.ensure_one()
        encoded = self.with_context(bin_size=False).data_file
        if not encoded:
            return {}
        return parse_postcodes(encoded, self.country_id.code.upper())

    @api.depends('data_file', 'country_id')
    def _compute_count(self):
        for row in self:
            try:
                row.postcode_count = len(row._index()) if row.country_id else 0
            except (ValueError, UnicodeError, OSError, RuntimeError, zipfile.BadZipFile):
                row.postcode_count = 0

    @api.constrains('data_file', 'country_id')
    def _validate_file(self):
        for row in self:
            try:
                if not row._index():
                    raise ValueError('Datei fehlt.')
            except (ValueError, UnicodeError, OSError, RuntimeError, zipfile.BadZipFile) as exc:
                raise ValidationError('GeoNames-Import fehlgeschlagen: %s' % exc) from exc
