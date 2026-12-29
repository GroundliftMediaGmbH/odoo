import json
from datetime import timedelta
from odoo import http, fields
from odoo.http import request
from ..models.manager import ACTIONS

class GroundliftAPI(http.Controller):
    @http.route('/groundlift/app/v1/screenshot-policy',type='http',auth='public',methods=['GET'],sitemap=False,save_session=False)
    def screenshot_policy(self, **kw):
        cfg=request.env['gl.app.settings'].sudo().search([],order='id',limit=1)
        return request.make_json_response({
            'schema':1,'screenshots_locked':bool(cfg.screenshots_locked) if cfg else True,
        },headers=[('Cache-Control','no-store')])


    @http.route('/groundlift/app/v1/catalog',type='http',auth='public',methods=['GET'],sitemap=False)
    def catalog(self, **kw):
        now=fields.Datetime.now()
        cfg=request.env['gl.app.settings'].sudo().search([],order='id',limit=1)
        rows=request.env['gl.app.content'].sudo().search([('published','=',True),'|',('publish_from','=',False),('publish_from','<=',now),'|',('publish_until','=',False),('publish_until','>',now)],limit=500)
        result={'schema':1,'items':[r._public_data() for r in rows]}
        result.update({k:bool(cfg[k]) if cfg else k!='analytics' for k in ('events','cinema','live','vouchers','analytics')})
        result['app_tiles']=request.env['gl.app.text'].sudo()._tile_overrides()
        result['app_texts']=request.env['gl.app.text'].sudo()._overrides(legacy=kw.get('copy_schema')!='2')
        result['friends_contacts']=bool(cfg and cfg.friends_enabled and cfg.friends_contact_enabled)
        result['moments']=bool(cfg and cfg.moments_enabled and cfg.push)
        return request.make_json_response(result,headers=[('Cache-Control','no-store')])

    @http.route('/groundlift/app/v1/media/<int:content_id>',type='http',auth='public',methods=['GET'],sitemap=False)
    def media(self, content_id, **kw):
        now=fields.Datetime.now()
        cfg=request.env['gl.app.settings'].sudo().search([],order='id',limit=1)
        content=request.env['gl.app.content'].sudo().browse(content_id).exists()
        headers=[('Cache-Control','no-store')]
        if (cfg and not cfg.live) or not content or not content._media_available(now):
            return request.make_json_response({'ok':False},status=404,headers=headers)
        return request.make_json_response({'schema':1,'item':content._public_data()},headers=headers)

    @http.route('/groundlift/app/v1/metric' ,type='http',auth='public',methods=['POST'],csrf=False,sitemap=False)
    def metric(self,**kw):
        cfg=request.env['gl.app.settings'].sudo().search([],order='id',limit=1)
        if not cfg or not cfg.analytics: return request.make_json_response({'ok':False},status=403)
        if not request.httprequest.content_length or request.httprequest.content_length>512: return request.make_json_response({'ok':False},status=400)
        try: action=json.loads(request.httprequest.get_data())['action']
        except (ValueError,TypeError,KeyError): return request.make_json_response({'ok':False},status=400)
        if not isinstance(action,str) or action not in dict(ACTIONS): return request.make_json_response({'ok':False},status=400)
        # Global ingestion cap; no IP/device identifiers persisted by this module.
        request.env.cr.execute('SELECT pg_try_advisory_xact_lock(%s)',(613728410,))
        if not request.env.cr.fetchone()[0]: return request.make_json_response({'ok':False},status=429)
        model=request.env['gl.app.metric'].sudo()
        if model.search_count([('create_date','>',fields.Datetime.now()-timedelta(minutes=1))])>=120: return request.make_json_response({'ok':False},status=429)
        model.create({'action':action})
        return request.make_json_response({'ok':True})

    @http.route('/groundlift/app/v1/thumbnail/<int:content_id>',type='http',auth='public',methods=['GET'],sitemap=False)
    def thumbnail(self, content_id, **kw):
        import base64
        from io import BytesIO
        from PIL import Image
        from werkzeug.exceptions import NotFound
        now=fields.Datetime.now()
        content=request.env['gl.app.content'].sudo().with_context(bin_size=False).browse(content_id).exists()
        if (not content or content.kind!='video' or not content.published or
                (content.publish_from and content.publish_from>now) or
                (content.publish_until and content.publish_until<=now) or not content.thumbnail_upload):
            raise NotFound()
        try:
            data=base64.b64decode(content.thumbnail_upload,validate=True)
            if len(data)>8*1024*1024: raise ValueError('size')
            with Image.open(BytesIO(data)) as im:
                if im.width*im.height>1280*1280: raise ValueError('size')
                out=BytesIO(); im.convert('RGB').save(out,format='JPEG',quality=88)
        except (ValueError,OSError,TypeError):
            raise NotFound() from None
        return request.make_response(out.getvalue(),headers=[('Content-Type','image/jpeg'),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff')])
