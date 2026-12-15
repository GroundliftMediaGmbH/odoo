"""Optional companion panel for the existing Groundlift Sudhaus display.
The path and display ID match the gl_background_music integration in Production.
No enterprise private OWL imports, no POS order writes.
"""
import logging
import re
from odoo import models
from odoo.http import request
from .preorder import settings

_logger=logging.getLogger(__name__)
MARKER=b'gl_app_manager/static/src/preorder_display.js'
ASSETS=(b'<link rel="stylesheet" href="/gl_app_manager/static/src/preorder_display.css?v=1"/>'
        b'<script defer="defer" src="/gl_app_manager/static/src/preorder_display.js?v=1"></script>')

class IrHttp(models.AbstractModel):
    _inherit='ir.http'
    @classmethod
    def _dispatch(cls,endpoint):
        response=super()._dispatch(endpoint)
        req=request.httprequest
        if req.method!='GET' or req.path.rstrip('/')!='/pos_preparation_display/web' or req.args.get('display_id')!='1':return response
        try:
            if not request.session.uid or not any(request.env.user.has_group(g) for g in ('gl_app_manager.group_app_kitchen','gl_app_manager.group_app_manager','base.group_system')):return response
            c=settings(request.env)
            if not c or not c.preorder_enabled:return response
            if getattr(response,'status_code',None)!=200 or getattr(response,'mimetype',None)!='text/html' or getattr(response,'direct_passthrough',False) or response.headers.get('Content-Encoding','identity').lower()!='identity':return response
            body=response.get_data()
            if MARKER in body:return response
            head=re.search(rb'</head\s*>',body,re.I)
            if not head:return response
            response.set_data(body[:head.start()]+ASSETS+body[head.start():]);response.headers.pop('ETag',None);response.headers.pop('Content-MD5',None);response.headers['Cache-Control']='no-store'
        except Exception:_logger.exception('Groundlift App: Vorbestellungs-Navigation nicht geladen')
        return response
