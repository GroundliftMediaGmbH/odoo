# -*- coding: utf-8 -*-
"""Add only a navigation control to the existing Sudhaus preparation screen.

Use the Odoo 19 HTTP extension point after the original QWeb rendering. This
avoids depending on private Enterprise OWL template names or asset bundles.
"""
import logging
import re

from odoo import models
from odoo.http import request

_logger = logging.getLogger(__name__)

_PREP_PATH = "/pos_preparation_display/web"
_SUDHAUS_ID = "1"
_MARKER = b"gl_background_music/static/src/preparation_navigation.js"
_ASSETS = (
    b'<link rel="stylesheet" href="/gl_background_music/static/src/preparation_navigation.css?v=19.0.1.0.9"/>'
    b'<script defer="defer" src="/gl_background_music/static/src/preparation_navigation.js?v=19.0.1.0.9"></script>'
)


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _dispatch(cls, endpoint):
        response = super()._dispatch(endpoint)
        # Never change RPCs, other displays, redirects or error responses.
        req = request.httprequest
        if (req.method != "GET" or req.path.rstrip("/") != _PREP_PATH
                or req.args.get("display_id") != _SUDHAUS_ID):
            return response
        try:
            if (getattr(response, "status_code", None) != 200
                    or getattr(response, "mimetype", None) != "text/html"
                    or getattr(response, "direct_passthrough", False)
                    or response.headers.get("Content-Encoding", "identity").lower() != "identity"):
                return response
            if not request.session.uid:
                return response
            user = request.env.user
            if not any(user.has_group(group) for group in (
                "base.group_user", "gl_background_music.group_music_user", "base.group_system"
            )):
                return response
            html = response.get_data()
            if _MARKER in html:
                return response
            closing_head = re.search(rb"</head\s*>", html, re.IGNORECASE)
            if not closing_head:
                return response
            response.set_data(html[:closing_head.start()] + _ASSETS + html[closing_head.start():])
            # The HTML now differs from the original response.
            response.headers.pop("ETag", None)
            response.headers.pop("Content-MD5", None)
            response.headers["Cache-Control"] = "no-store"
        except Exception:
            # A navigation extension must not take the preparation display down.
            _logger.exception("Could not add Sudhaus music navigation")
        return response
