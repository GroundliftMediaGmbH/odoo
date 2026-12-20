from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('Europe/Berlin')
PARAM = 'gl_login_security.period'
MODES = [('standard', 'Odoo-Standard'), ('daily', 'Täglich (Mitternacht)'),
         ('weekly', 'Wöchentlich (Montag, 00:00)'), ('24h', '24 Stunden'), ('7d', '7 Tage')]


def expiry(mode, issued):
    """Aware UTC expiry; calendar modes follow Munich time, not UTC."""
    if issued.tzinfo is None:
        issued = issued.replace(tzinfo=timezone.utc)
    issued = issued.astimezone(timezone.utc)
    if mode == '24h':
        return issued + timedelta(hours=24)
    if mode == '7d':
        return issued + timedelta(days=7)
    day = issued.astimezone(ZONE).date()
    if mode == 'daily':
        day += timedelta(days=1)
    elif mode == 'weekly':
        day += timedelta(days=7 - day.weekday())
    else:
        raise ValueError(mode)
    return datetime.combine(day, time.min, tzinfo=ZONE).astimezone(timezone.utc)
