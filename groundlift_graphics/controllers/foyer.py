"""Public, read-only GROUNDLIFT entrance display."""
import base64
import binascii
import hashlib
import logging
from datetime import timezone
from io import BytesIO
from pathlib import Path

from PIL import Image

from odoo import fields, http
from odoo.http import request

from .foyer_site import (
    BERLIN, clean_title, day_bounds, image_url, match_card, public_cards, sold_label,
)

_logger = logging.getLogger(__name__)
_PAGE = Path(__file__).resolve().parents[1] / "static" / "src" / "foyer" / "index.html"
_OPTIONS = dict(
    type="http", auth="public", methods=["GET"], website=True, multilang=False,
    sitemap=False, save_session=False,
)
_HEADERS = [
    ("Cache-Control", "no-store, max-age=0"),
    ("X-Robots-Tag", "noindex, nofollow, noarchive"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
]
_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' https:; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; object-src 'none'")


def _events_and_outputs(env, website, now, template_key="foyer_eingang"):
    """The programme and the image route share exactly the same publication gate."""
    begin, end = day_bounds(now)
    company = website.sudo().company_id
    events = env["event.event"].sudo().with_company(company)
    export_lang = getattr(events, "_groundlift_export_language", lambda: "de_DE")()
    if export_lang in dict(env["res.lang"].sudo().get_installed()):
        events = events.with_context(lang=export_lang)
    domain = [
        ("active", "=", True),
        ("date_begin", ">=", begin), ("date_begin", "<", end),
        ("company_id", "in", [False, company.id]),
        ("website_id", "in", [False, website.id]),
        ("is_published", "=", True),
    ]
    if "website_visibility" in events._fields:
        domain.append(("website_visibility", "=", "public"))
    if "groundlift_publish_on_external_site" in events._fields:
        domain.append(("groundlift_publish_on_external_site", "=", True))
    events = events.search(domain, order="date_begin, id")
    if hasattr(events, "_groundlift_should_be_public_now"):
        events = events.filtered(lambda event: event._groundlift_should_be_public_now())

    outputs = {}
    if events:
        # The newest *rendered* entrance graphic wins, even while the editor
        # is still saving another version. Do not expose a source or preview.
        rows = env["gl.graphics.output"].sudo().search([
            ("poster_id.event_id", "in", events.ids),
            ("poster_id.active", "=", True),
            ("poster_id.company_id", "=", company.id),
            ("template_key", "=", template_key),
        ], order="write_date desc, id desc")
        for row in rows:
            outputs.setdefault(row.poster_id.event_id.id, row)
    return events, outputs, end


def _image_key(event, output):
    # This is a version identifier, not an access token. Recheck on every GET.
    values = f"{event.id}|{event.date_begin}|{output.id}|{output.write_date}"
    return hashlib.sha256(values.encode()).hexdigest()[:32]


def _at_capacity(record):
    maximum = getattr(record, "seats_max", 0)
    if not maximum or not getattr(record, "seats_limited", True):
        return False
    return (getattr(record, "seats_available", maximum) <= 0
            or getattr(record, "seats_taken", 0) >= maximum
            or bool(getattr(record, "is_sold_out", False)))


def _ticket_info(event, card):
    tickets = event.event_ticket_ids
    paid = [ticket for ticket in tickets if (getattr(ticket, "price", 0) or 0) > 0]
    relevant = paid or tickets
    # Open-ended tickets do not have a meaningful seats_available count.
    sold = (card.get("sold") or sold_label(event.name)
            or bool(getattr(event, "is_sold_out", False)) or _at_capacity(event)
            or (bool(relevant) and all(_at_capacity(ticket) for ticket in relevant)))
    price = ""
    if paid:
        poster = event.env["gl.graphics.poster"].sudo()
        price = poster._lowest_positive_ticket_price_text(event).replace(" EUR", " €")
        if price and len({ticket.price for ticket in paid}) > 1:
            price = "ab " + price
    if not price:
        price = card.get("price")
    if not price:
        free = tickets and all(getattr(ticket, "price", None) == 0 for ticket in tickets)
        price = "Eintritt frei" if free and not getattr(event, "groundlift_public_ticket_url", False) else "Auf Anfrage"
    return price, bool(sold)


def _photos(event, card):
    """Keep the website image first and the Odoo cover as a browser-side backup."""
    event = event.with_context(bin_size=True)
    photos = [card.get("image")]
    if hasattr(event, "_groundlift_public_image"):
        photos.append(image_url(event._groundlift_public_image()))
    for field in ("x_studio_website_header", "x_studio_x_studio_binary_field_4ut_1jl7us7lt",
                  "gl_event_header_image", "image_1920", "image_1024"):
        if field in event._fields and event[field]:
            local = f"/web/image/event.event/{event.id}/{field}"
            if not any(url and url.endswith(local) for url in photos):
                photos.append(local)
            break
    return list(dict.fromkeys(url for url in photos if url))


def _fallback(event, cards):
    card = match_card(cards, event)
    start = event.date_begin.replace(tzinfo=timezone.utc).astimezone(BERLIN)
    price, sold = _ticket_info(event, card)
    if not sold and hasattr(event, "_groundlift_public_short_description"):
        sold = sold_label("", event._groundlift_public_short_description())
    return {
        "id": event.id,
        "title": clean_title(card.get("name") or event.name) or "GROUNDLIFT",
        "category": card.get("category") or getattr(event, "groundlift_public_category", "") or "",
        "start": start.strftime("%H:%M"),
        "date": start.strftime("%d.%m.%Y"),
        "price": price,
        "sold": sold,
        "photos": _photos(event, card),
        "revision": hashlib.sha256(str(event.write_date).encode()).hexdigest()[:12],
    }


def _programme(env, website, now, fallback_only=False):
    events, outputs, end = _events_and_outputs(env, website, now)
    cards = None
    slides = []
    for event in events:
        output = outputs.get(event.id)
        if output and not fallback_only:
            slides.append({
                "id": event.id, "title": event.name,
                "poster": "/foyer/bild/" + _image_key(event, output),
            })
        else:
            if cards is None:
                cards = public_cards()
            slides.append(_fallback(event, cards))
    return {"slides": slides, "valid_for": max(1, int((end - now).total_seconds()))}


def _raster(encoded):
    """Never serve HTML/SVG or trust a file extension or a browser-supplied MIME type."""
    if not encoded or len(encoded) > 32 * 1024 * 1024:
        return None
    try:
        raw = base64.b64decode(encoded, validate=True)
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as img:
            if img.width * img.height > 16_000_000:
                return None
            img.load()
            return raw, Image.MIME[img.format]
    except (ValueError, binascii.Error, OSError, SyntaxError, KeyError, Image.DecompressionBombError):
        return None


class GroundliftFoyer(http.Controller):
    @http.route("/foyer", **_OPTIONS)
    def foyer(self, **kw):
        return request.make_response(_PAGE.read_bytes(), headers=_HEADERS + [
            ("Content-Type", "text/html; charset=utf-8"),
            ("Content-Security-Policy", _CSP),
        ])

    @http.route("/foyer/programm", **_OPTIONS)
    def programme(self, **kw):
        # If a saved JPG is missing or unreadable the display can request the
        # public replacement for the same set of events. No arbitrary ID input.
        data = _programme(request.env, request.website, fields.Datetime.now(),
                          fallback_only=kw.get("ersatz") == "1")
        return request.make_json_response(data, headers=list(_HEADERS))

    @http.route("/foyer/bild/<string:key>", **_OPTIONS)
    def image(self, key, **kw):
        events, outputs, _end = _events_and_outputs(request.env, request.website, fields.Datetime.now())
        for event in events:
            output = outputs.get(event.id)
            if output and key == _image_key(event, output):
                image = _raster(output.with_context(bin_size=False).image)
                if image:
                    content, mime = image
                    return request.make_response(content, headers=_HEADERS + [("Content-Type", mime)])
                _logger.warning("Foyer: unlesbare Ausgabe %s, verwende Ersatzgrafik.", output.id)
                break
        return request.make_response(b"", status=404, headers=list(_HEADERS))
