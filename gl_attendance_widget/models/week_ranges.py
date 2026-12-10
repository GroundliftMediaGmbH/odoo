"""Calendar-week boundaries for the Groundlift attendance widget."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo('Europe/Berlin')


def week_ranges(now):
    """Return current and two previous local weeks, with naive UTC boundaries."""
    today = now.replace(tzinfo=timezone.utc).astimezone(BERLIN).date()
    monday = today - timedelta(days=today.weekday())
    def utc_midnight(day):
        return datetime.combine(day, time.min, tzinfo=BERLIN).astimezone(timezone.utc).replace(tzinfo=None)
    return [(day, utc_midnight(day), utc_midnight(day + timedelta(days=7)))
            for day in (monday - timedelta(weeks=i) for i in range(3))]
