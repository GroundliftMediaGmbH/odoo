import json
import re
from urllib.parse import urlsplit, parse_qs
import requests
from odoo import fields, models, _
from odoo.exceptions import UserError
from .paywall import vimeo_embed


def thumbnail_source(value):
    """Return a fixed provider and canonical oEmbed input; never fetch a user-supplied host."""
    try:
        u=urlsplit(value or '')
        if u.scheme!='https' or u.username or u.password or u.port not in (None,443): return None
        host=u.hostname
        parts=u.path.strip('/').split('/')
        ident=''
        if host=='youtu.be' and len(parts)==1: ident=parts[0]
        elif host in ('youtube.com','www.youtube.com','m.youtube.com','youtube-nocookie.com','www.youtube-nocookie.com'):
            if u.path=='/watch': ident=parse_qs(u.query).get('v',[''])[0]
            elif len(parts)==2 and parts[0] in ('embed','shorts','live','v'): ident=parts[1]
        if re.fullmatch(r'[A-Za-z0-9_-]{11}',ident): return 'youtube','https://www.youtube.com/watch?v='+ident
        normalized=vimeo_embed(value)
        if normalized:
            v=urlsplit(normalized)
            if v.hostname=='player.vimeo.com':
                ident=v.path.split('/')[-1]; h=parse_qs(v.query).get('h',[''])[0]
                return 'vimeo','https://vimeo.com/'+ident+('/'+h if h else '')
        return None
    except (ValueError,TypeError): return None


def valid_thumbnail(provider,value):
    try:
        u=urlsplit(value or '')
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443): return False
        host=u.hostname
        return (host in ('i.ytimg.com','img.youtube.com') if provider=='youtube' else host=='vimeocdn.com' or host.endswith('.vimeocdn.com'))
    except (ValueError,TypeError): return False


def get_provider_thumbnail(provider,canonical,referer=''):
    endpoint={'youtube':'https://www.youtube.com/oembed','vimeo':'https://vimeo.com/api/oembed.json'}[provider]
    headers={'Accept':'application/json'}
    if referer: headers['Referer']=referer
    # No arbitrary remote URLs, redirects or unbounded response body.
    with requests.get(endpoint,params={'url':canonical,'format':'json'},headers=headers,timeout=(3,5),allow_redirects=False,stream=True) as response:
        if response.status_code!=200: raise ValueError('HTTP '+str(response.status_code))
        chunks=bytearray()
        for chunk in response.iter_content(8192):
            chunks.extend(chunk)
            if len(chunks)>131072: raise ValueError('Antwort zu groß')
        data=json.loads(chunks)
        result=data.get('thumbnail_url') if isinstance(data,dict) else None
        if not isinstance(result,str) or not valid_thumbnail(provider,result): raise ValueError('Kein zulässiges Vorschaubild')
        return result


class ContentThumbnail(models.Model):
    _inherit='gl.app.content'
    thumbnail_upload=fields.Image(string='Eigenes Thumbnail hochladen',max_width=1280,max_height=1280,attachment=True)
    thumbnail_auto_url=fields.Char(string='Thumbnail vom Videoanbieter',readonly=True,copy=False)
    thumbnail_auto_source=fields.Char(readonly=True,copy=False)

    def _thumbnail_source(self):
        self.ensure_one()
        return thumbnail_source(self.url if self.paywall_product_id else (self.embed_url or self.url))

    def _thumbnail_current(self):
        self.ensure_one()
        src=self._thumbnail_source()
        return self.thumbnail_auto_url if src and self.thumbnail_auto_source==src[1] and valid_thumbnail(src[0],self.thumbnail_auto_url) else ''

    def _fetch_thumbnail(self):
        self.ensure_one()
        src=self._thumbnail_source()
        if not src: raise UserError(_('Thumbnail: Bitte einen direkten YouTube- oder Vimeo-Einzelvideo-Link eingeben (kein Showcase).'))
        base=self.env['ir.config_parameter'].sudo().get_param('web.base.url','')
        try:
            image=get_provider_thumbnail(*src,referer=base.rstrip('/')+'/')
        except (requests.RequestException,ValueError,TypeError) as exc:
            # Never include the unlisted video hash or remote request URL in an error.
            raise UserError(_('Thumbnail konnte nicht vom Videoanbieter geladen werden. Bitte Video- und Einbettungsfreigabe prüfen oder ein eigenes Bild hochladen.')) from None
        self.write({'thumbnail_auto_url':image,'thumbnail_auto_source':src[1]})

    def action_fetch_thumbnail(self):
        self.ensure_one()
        self.check_access('write')
        if self.kind!='video': raise UserError(_('Thumbnail-Abruf ist für Mediathekvideos vorgesehen.'))
        self._fetch_thumbnail()
        msg=_('Thumbnail übernommen.')
        if self.thumbnail_upload or self.image_url: msg=_('Thumbnail übernommen. Das eigene Bild bzw. die manuelle Bild-URL hat weiterhin Vorrang; zum Wechsel bitte diese leeren.')
        return {'type':'ir.actions.client','tag':'display_notification','params':{'title':_('Video-Thumbnail'),'message':msg,'type':'success','next':{'type':'ir.actions.client','tag':'reload'}}}

    def action_publish_plan(self):
        self.ensure_one()
        result=super().action_publish_plan()
        if self.kind=='video' and not self.thumbnail_upload and not self.image_url and not self._thumbnail_current():
            try:
                self._fetch_thumbnail()
            except UserError as exc:
                # Thumbnail failure is not a reason to block publishing or the queued push.
                params=result.get('params',{})
                params['message']=(params.get('message') or '')+' '+str(exc)
                params['type']='warning';params['sticky']=True
        return result

    def _public_data(self):
        result=super()._public_data()
        if self.kind=='video':
            if self.with_context(bin_size=True).thumbnail_upload:
                base=self.env['ir.config_parameter'].sudo().get_param('web.base.url','').rstrip('/')
                if base.startswith('https://'):
                    result['image']=f'{base}/groundlift/app/v1/thumbnail/{self.id}?v={int(self.write_date.timestamp()) if self.write_date else 0}'
            elif not self.image_url:
                result['image']=self._thumbnail_current() or ''
        return result
