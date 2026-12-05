import logging
import re
from odoo import models
from odoo.http import request

_logger=logging.getLogger(__name__)
_ASSET=b'<script defer="defer" src="/gl_event_consumption/static/src/navigation.js?v=3"></script>'
_STYLE=b'<link rel="stylesheet" href="/gl_event_consumption/static/src/navigation.css?v=3"/>'

class IrHttp(models.AbstractModel):
    _inherit='ir.http'
    @classmethod
    def _dispatch(cls, endpoint):
        response=super()._dispatch(endpoint)
        # Same post-render technique as the existing music integration. Never intercept RPCs.
        try:
            req=request.httprequest
            path=req.path.rstrip('/')
            pos=bool(re.fullmatch(r'/pos/ui/\d+(?:/.*)?',path))
            prep=path=='/pos_preparation_display/web' and req.args.get('display_id')=='1'
            if req.method!='GET' or not(pos or prep) or not request.session.uid or not request.env.user.has_group('stock.group_stock_user'):
                return response
            if getattr(response,'status_code',0)!=200 or getattr(response,'mimetype',None)!='text/html' or getattr(response,'direct_passthrough',False) or response.headers.get('Content-Encoding','identity').lower()!='identity':
                return response
            html=response.get_data()
            if _ASSET in html: return response
            head=re.search(rb'</head\s*>',html,re.I)
            if not head: return response
            response.set_data(html[:head.start()]+_STYLE+_ASSET+html[head.start():])
            response.headers.pop('ETag',None); response.headers.pop('Content-MD5',None)
            response.headers['Cache-Control']='no-store'
        except Exception:
            _logger.exception('GL Strichlisten-Navigation konnte nicht hinzugefügt werden')
        return response
