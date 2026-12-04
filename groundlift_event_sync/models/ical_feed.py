"""Small RFC 5545 serializer for the public event feed (standard library only)."""
from datetime import timezone
import re
from urllib.parse import urlencode, urlsplit

DEFAULT_VENUE_ADDRESS = "Alte Brauerei Stegen, Landsberger Straße 57, 82266 Inning am Ammersee, Deutschland"


def text_value(value):
    value = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", value)
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold_line(line):
    # RFC 5545: at most 75 octets, excluding CRLF. A continuation starts
    # with a space, which counts towards the limit. Never split UTF-8 bytes.
    parts, current, size = [], [], 0
    for char in line:
        length = len(char.encode("utf-8"))
        if size + length > 75:
            parts.append("".join(current))
            current, size = [" "], 1
        current.append(char)
        size += length
    parts.append("".join(current))
    return "\r\n".join(parts)


def utc_stamp(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def maps_url(location):
    return "https://www.google.com/maps/search/?" + urlencode({"api": "1", "query": location})


def public_http_url(value):
    value = str(value or "").strip()
    if any(ord(char) < 33 or ord(char) == 127 for char in value):
        return ""
    try:
        parsed = urlsplit(value)
        if parsed.scheme in ("http", "https") and parsed.hostname and not parsed.username and not parsed.password:
            return value
    except ValueError:
        pass
    return ""


def render_calendar(events):
    """Events are already filtered by the website exporter; never query here."""
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0",
        "PRODID:-//GROUNDLIFT//Public Events//DE", "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:GROUNDLIFT Veranstaltungen", "X-WR-TIMEZONE:Europe/Berlin",
        "X-WR-CALDESC:Öffentliche Veranstaltungen von GROUNDLIFT",
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H",
    ]
    for event in events:
        link = public_http_url(event.get("url"))
        location = event["location"]
        description = [part for part in (event.get("description"),
                       "Status: Angekündigt", "Infos & Tickets: " + link if link else "",
                       "Navigation: " + maps_url(location)) if part]
        start = utc_stamp(event["start"])
        end = utc_stamp(event["end"]) if event.get("end") else None
        modified = utc_stamp(event["modified"])
        lines.extend([
            "BEGIN:VEVENT", "UID:groundlift-event-%d@groundlift.de" % event["id"],
            "DTSTAMP:" + modified, "LAST-MODIFIED:" + modified,
            "DTSTART:" + start,
        ])
        # A zero-duration event is valid without DTEND; never emit an invalid
        # end before or equal to DTSTART even if the source contains one.
        if end and end > start:
            lines.append("DTEND:" + end)
        lines.extend([
            "SUMMARY:" + text_value(event["title"]),
            "LOCATION:" + text_value(location),
            "DESCRIPTION:" + text_value("\n\n".join(description)),
            "STATUS:CONFIRMED", "CLASS:PUBLIC",
        ])
        if link:
            lines.append("URL:" + link)
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return ("\r\n".join(fold_line(line) for line in lines) + "\r\n").encode("utf-8")
