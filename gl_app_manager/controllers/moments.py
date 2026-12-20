import hashlib
import json
import re
import secrets
from datetime import timedelta
from odoo import fields,http
from odoo.http import request
from werkzeug.exceptions import NotFound
from .location import reply,NO_STORE,cfg

HEX=re.compile(r'[a-f0-9]{64}')
def hashed(s):return hashlib.sha256(s.encode()).hexdigest()

def page(template,values):
    from .app_copy import app_markup
    return request.make_response(app_markup(request.render(template,values,lazy=False)),headers=NO_STORE+[('Content-Type','text/html; charset=utf-8')])

class MomentAPI(http.Controller):
    @http.route('/groundlift/app/v1/moments/device',type='http',auth='public',methods=['POST'],csrf=False,sitemap=False,save_session=False)
    def device(self,**kw):
        r=request.httprequest
        if r.mimetype!='application/json' or not r.content_length or r.content_length>8192:return reply({'ok':False},400)
        try:d=json.loads(r.get_data());secret=d['secret'];action=d['action']
        except (ValueError,TypeError,KeyError):return reply({'ok':False},400)
        if not isinstance(secret,str) or not HEX.fullmatch(secret) or action not in ('pair','sync','stop'):return reply({'ok':False},400)
        dev=request.env['gl.app.moment.device'].sudo(); now=fields.Datetime.now(); sh=hashed(secret)
        request.env.cr.execute('SELECT pg_try_advisory_xact_lock(%s)',(613728419,))
        if not request.env.cr.fetchone()[0]:return reply({'ok':False},429)
        row=dev.search([('secret_hash','=',sh)],limit=1)
        if action=='stop':row.unlink();return reply({'ok':True})
        token=d.get('token')
        if not isinstance(token,str) or not 20<=len(token)<=4096 or not re.fullmatch(r'[A-Za-z0-9_:\-\.]+',token):return reply({'ok':False},400)
        if action=='sync':
            if not row:return reply({'ok':False,'paired':False},404)
            row.write({'token':token,'last_seen':now});return reply({'ok':True,'paired':bool(row.partner_id)})
        if dev.search_count([('create_date','>',now-timedelta(minutes=1))],limit=100)>=100:return reply({'ok':False},429)
        # Explicit re-pair removes the previous account association before creating a new code.
        code=secrets.token_hex(32);vals={'token':token,'last_seen':now,'partner_id':False,'pairing_hash':hashed(code),'pairing_until':now+timedelta(minutes=10)}
        if row:row.write(vals)
        else:dev.create(dict(vals,secret_hash=sh))
        return reply({'ok':True,'code':code})

    @http.route('/groundlift/app/moments/connect',type='http',auth='user',methods=['GET','POST'],website=True,sitemap=False)
    def connect(self,code='',**kw):
        if not HEX.fullmatch(code or ''):raise NotFound()
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)',(613728419,))
        row=request.env['gl.app.moment.device'].sudo().search([('pairing_hash','=',hashed(code)),('pairing_until','>',fields.Datetime.now()),('partner_id','=',False)],limit=1)
        if not row:raise NotFound()
        if request.httprequest.method=='POST':
            row.write({'partner_id':request.env.user.partner_id.id,'pairing_hash':False,'pairing_until':False,'last_seen':fields.Datetime.now()})
            return page('gl_app_manager.moment_connect',{'complete':True,'code':''})
        return page('gl_app_manager.moment_connect',{'complete':False,'code':code})
