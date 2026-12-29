"""Theater Konzert signage and authenticated blackout control."""
from html import escape
from pathlib import Path

from odoo import fields, http
from odoo.http import request

from .foyer import (
    _CSP, _HEADERS, _OPTIONS, _events_and_outputs, _fallback, _image_key, _raster,
)
from .foyer_site import public_cards

_ASSETS = Path(__file__).resolve().parents[1] / "static" / "src" / "theater"
_TEMPLATE_KEY = "theater_konzert"
_CONTROL_OPTIONS = dict(_OPTIONS, auth="user", save_session=True)
_CONTROL_CSP = _CSP.replace("form-action 'none'", "form-action 'self'") + "; frame-ancestors 'none'"


def _programme(env, website, now, fallback_only=False):
    """Same publication and daily rotation rules as Foyer and Sudhaus."""
    events, outputs, end = _events_and_outputs(env, website, now, _TEMPLATE_KEY)
    slides, cards = [], None
    for event in events:
        output = outputs.get(event.id)
        if output and not fallback_only:
            slides.append({
                "id": event.id, "title": event.name,
                "poster": "/theaterkonzert/bild/" + _image_key(event, output),
            })
        else:
            if cards is None:
                cards = public_cards()
            slides.append(_fallback(event, cards))
    return {"slides": slides, "valid_for": max(1, int((end - now).total_seconds()))}


def _state_key(website):
    return "groundlift_graphics.theater_blackout.%s" % website.id


def _blackout(env, website):
    # Read the committed database value on every request, not the
    # per-worker get_param cache. Works across Odoo.sh workers and devices.
    param = env["ir.config_parameter"].sudo().search([
        ("key", "=", _state_key(website)),
    ], limit=1)
    return bool(param and param.value == "1")


def _set_blackout(env, website, blackout):
    env["ir.config_parameter"].sudo().set_param(
        _state_key(website), "1" if blackout else "0",
    )


def _may_control(env, website):
    # The existing graphics ACL is for internal users. Portal and anonymous
    # visitors can never control the show, nor users of another company.
    return (env.user.has_group("base.group_user")
            and website.sudo().company_id in env.user.company_ids)


def _forbidden():
    return request.make_response(
        "Keine Berechtigung für die Theatersteuerung.",
        status=403, headers=_HEADERS + [("Content-Type", "text/plain; charset=utf-8")],
    )


class GroundliftTheaterKonzert(http.Controller):
    @http.route("/theaterkonzert", **_OPTIONS)
    def theaterkonzert(self, **kw):
        return request.make_response(
            (_ASSETS / "index.html").read_bytes(),
            headers=_HEADERS + [
                ("Content-Type", "text/html; charset=utf-8"),
                ("Content-Security-Policy", _CSP),
            ],
        )

    @http.route("/theaterkonzert/programm", **_OPTIONS)
    def programme(self, **kw):
        return request.make_json_response(
            _programme(request.env, request.website, fields.Datetime.now(), kw.get("ersatz") == "1"),
            headers=list(_HEADERS),
        )

    @http.route("/theaterkonzert/bild/<string:key>", **_OPTIONS)
    def image(self, key, **kw):
        events, outputs, _end = _events_and_outputs(
            request.env, request.website, fields.Datetime.now(), _TEMPLATE_KEY,
        )
        for event in events:
            output = outputs.get(event.id)
            if output and key == _image_key(event, output):
                image = _raster(output.with_context(bin_size=False).image)
                if image:
                    return request.make_response(
                        image[0], headers=_HEADERS + [("Content-Type", image[1])],
                    )
                break
        return request.make_response(b"", status=404, headers=list(_HEADERS))

    @http.route("/theaterkonzert/status", **_OPTIONS)
    def status(self, **kw):
        return request.make_json_response(
            {"blackout": _blackout(request.env, request.website)}, headers=list(_HEADERS),
        )

    @http.route("/theatercontrol", **_CONTROL_OPTIONS)
    def control(self, **kw):
        if not _may_control(request.env, request.website):
            return _forbidden()
        blackout = _blackout(request.env, request.website)
        page = (_ASSETS / "control.html").read_text(encoding="utf-8")
        page = page.replace("__THEATER_CSRF__", escape(request.csrf_token(), quote=True))
        page = page.replace("__THEATER_STATUS__", "Blackout" if blackout else "Grafik anzeigen")
        page = page.replace("__THEATER_MODE__", "blackout" if blackout else "show")
        return request.make_response(page, headers=_HEADERS + [
            ("Content-Type", "text/html; charset=utf-8"),
            ("Content-Security-Policy", _CONTROL_CSP),
            ("X-Frame-Options", "DENY"),
        ])

    @http.route("/theatercontrol", **dict(_CONTROL_OPTIONS, methods=["POST"], csrf=True))
    def control_submit(self, mode=None, **kw):
        if not _may_control(request.env, request.website):
            return _forbidden()
        if mode not in ("blackout", "show"):
            return request.make_response(
                "Ungültiger Befehl.", status=400,
                headers=_HEADERS + [("Content-Type", "text/plain; charset=utf-8")],
            )
        _set_blackout(request.env, request.website, mode == "blackout")
        # Standard POST/Redirect/GET: safely reload on the controller even
        # without JS, without repeating a POST on browser refresh.
        return request.make_response(b"", status=303, headers=_HEADERS + [
            ("Location", "/theatercontrol"),
        ])
