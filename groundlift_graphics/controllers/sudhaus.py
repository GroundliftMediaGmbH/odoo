"""Public Sudhaus Main signage, with current prices over the saved artwork."""
from pathlib import Path

from odoo import fields, http
from odoo.http import request

from .foyer import (
    _CSP, _HEADERS, _OPTIONS, _events_and_outputs, _fallback, _image_key, _raster,
)
from .foyer_site import public_cards
from ..models.drink_layout import render_card

_PAGE = Path(__file__).resolve().parents[1] / "static" / "src" / "sudhaus" / "index.html"
TEMPLATE = "sudhaus_main"


def _card_for(env, company, event=None):
    profiles = env["gl.drink.card.profile"].sudo().with_company(company)
    profile = profiles._profile_for_event(event, company)
    _config, _info, card, revision, _missing = profiles._resolved_card(company, profile)
    return card, revision


def _menu_url(event_id, revision):
    return f"/sudhausmain/karte/{event_id}?v={revision}"


def _programme(env, website, now, fallback_only=False):
    events, outputs, end = _events_and_outputs(env, website, now, TEMPLATE)
    company = website.sudo().company_id
    profiles = env["gl.drink.card.profile"].sudo().with_company(company)
    signatures = {}

    def menu_for(event=None):
        profile = profiles._profile_for_event(event, company)
        ident = profile.id or 0
        if ident not in signatures:
            signatures[ident] = profiles._resolved_card(company, profile)[3]
        return _menu_url(event.id if event else 0, signatures[ident])

    slides, cards = [], None
    for event in events:
        output = outputs.get(event.id)
        if output and not fallback_only:
            slide = {
                "id": event.id, "title": event.name,
                "poster": "/sudhausmain/bild/" + _image_key(event, output),
            }
        else:
            if cards is None:
                cards = public_cards()
            slide = _fallback(event, cards)
        slide["menu"] = menu_for(event)
        slides.append(slide)
    return {"slides": slides, "welcome_menu": menu_for() if not slides else "",
            "valid_for": max(1, int((end - now).total_seconds()))}


class GroundliftSudhausMain(http.Controller):
    @http.route("/sudhausmain", **_OPTIONS)
    def sudhausmain(self, **kw):
        return request.make_response(_PAGE.read_bytes(), headers=_HEADERS + [
            ("Content-Type", "text/html; charset=utf-8"),
            ("Content-Security-Policy", _CSP + "; font-src 'self'"),
        ])

    @http.route("/sudhausmain/programm", **_OPTIONS)
    def programme(self, **kw):
        return request.make_json_response(
            _programme(request.env, request.website, fields.Datetime.now(), kw.get("ersatz") == "1"),
            headers=list(_HEADERS),
        )

    @http.route("/sudhausmain/bild/<string:key>", **_OPTIONS)
    def image(self, key, **kw):
        events, outputs, _end = _events_and_outputs(
            request.env, request.website, fields.Datetime.now(), TEMPLATE,
        )
        for event in events:
            output = outputs.get(event.id)
            if output and key == _image_key(event, output):
                image = _raster(output.with_context(bin_size=False).image)
                if image:
                    return request.make_response(image[0], headers=_HEADERS + [("Content-Type", image[1])])
                break
        return request.make_response(b"", status=404, headers=list(_HEADERS))

    @http.route("/sudhausmain/karte/<int:event_id>", **_OPTIONS)
    def menu(self, event_id, **kw):
        company = request.website.sudo().company_id
        event = None
        if event_id:
            events, _outputs, _end = _events_and_outputs(
                request.env, request.website, fields.Datetime.now(), TEMPLATE,
            )
            event = events.filtered(lambda e: e.id == event_id)
            if not event:
                return request.make_response(b"", status=404, headers=list(_HEADERS))
        card, _revision = _card_for(request.env, company, event)
        return request.make_response(render_card(card), headers=_HEADERS + [("Content-Type", "image/png")])
