"""Optional location-selectable companion panel for Odoo preparation displays.
No enterprise private OWL imports, no POS order writes.
"""
import logging
import ast
from pathlib import Path
import re
from odoo import models
from odoo.http import request
from .preorder import settings

_logger=logging.getLogger(__name__)
# Content URLs follow the module version automatically on every upgrade.
DISPLAY_REVISION=ast.literal_eval((Path(__file__).resolve().parents[1]/'__manifest__.py').read_text())['version']
MARKER=b'gl_app_manager/static/src/preorder_display.js'
ASSETS=(f'<link id="gl-preorder-css" rel="stylesheet" href="/gl_app_manager/static/src/preorder_display.css?v={DISPLAY_REVISION}"/>'
        f'<script id="gl-preorder-js" defer="defer" src="/gl_app_manager/static/src/preorder_display.js?v={DISPLAY_REVISION}"></script>').encode()

class IrHttp(models.AbstractModel):
    _inherit='ir.http'
    @classmethod
    def _dispatch(cls,endpoint):
        response=super()._dispatch(endpoint)
        req=request.httprequest
        if req.method!='GET' or req.path.rstrip('/')!='/pos_preparation_display/web':return response
        try:
            # Never cache the main prep page with an old or missing companion.
            if getattr(response,'status_code',None)==200 and getattr(response,'mimetype',None)=='text/html':
                response.headers['Cache-Control']='private, no-store, max-age=0'
                response.headers.pop('ETag',None)
            if not request.session.uid or not any(request.env.user.has_group(g) for g in ('gl_app_manager.group_app_kitchen','gl_app_manager.group_app_manager','base.group_system')):return response
            c=settings(request.env)
            if not c or not c.preorder_enabled:return response
            if getattr(response,'status_code',None)!=200 or getattr(response,'mimetype',None)!='text/html' or getattr(response,'direct_passthrough',False) or response.headers.get('Content-Encoding','identity').lower()!='identity':return response
            body=response.get_data()
            if MARKER in body:return response
            head=re.search(rb'</head\s*>',body,re.I)
            if not head:return response
            response.set_data(body[:head.start()]+ASSETS+body[head.start():]);response.headers.pop('ETag',None);response.headers.pop('Content-MD5',None);response.headers['Cache-Control']='private, no-store, max-age=0'
        except Exception:_logger.exception('Groundlift App: Vorbestellungs-Navigation nicht geladen')
        return response
