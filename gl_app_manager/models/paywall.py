import re
from urllib.parse import urlsplit, parse_qs, urlencode
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


def vimeo_embed(value, offset=0):
    """Only official Vimeo video/event iframe URLs; never arbitrary HTML or JS."""
    try:
        u = urlsplit(value or '')
        if u.scheme != 'https' or u.username or u.password or u.port not in (None,443): return ''
        path = u.path.rstrip('/')
        h = parse_qs(u.query).get('h',[''])[0]
        if u.hostname in ('vimeo.com','www.vimeo.com'):
            m = re.fullmatch(r'/(\d+)(?:/([a-zA-Z0-9]+))?',path)
            if m:
                path = '/video/'+m[1]; h = h or m[2] or ''
            elif re.fullmatch(r'/event/\d+/embed',path): pass
            else: return ''
        elif u.hostname == 'player.vimeo.com' and re.fullmatch(r'/video/\d+',path): pass
        else: return ''
        host = 'vimeo.com' if path.startswith('/event/') else 'player.vimeo.com'
        q = {'autoplay':'1','playsinline':'1','title':'0','byline':'0','portrait':'0','dnt':'1'}
        if h and re.fullmatch(r'[a-zA-Z0-9]+',h): q['h']=h
        return 'https://'+host+path+'?'+urlencode(q)+(f'#t={int(offset)}s' if offset>0 and path.startswith('/video/') else '')
    except (ValueError,TypeError): return ''


def vimeo_url_error(value):
    """Explain unsupported input without exposing private URLs or changing the allowlist."""
    if vimeo_embed(value):
        return ''
    if not value or not value.strip():
        return _('Keine URL eingetragen. Bitte die Vimeo-Video- oder Player-URL eintragen.')
    if value.lstrip().startswith('<'):
        return _('HTML-/iframe-Code erkannt. Bitte nur die HTTPS-Adresse aus dem src-Attribut eintragen.')
    try:
        u = urlsplit(value)
        host = u.hostname or ''
        port = u.port
    except (ValueError, TypeError):
        return _('Ungültige URL. Bitte eine vollständige HTTPS-Adresse aus Vimeo kopieren.')
    if u.scheme != 'https' or not host or u.username or u.password or port not in (None, 443):
        return _('Nur vollständige HTTPS-URLs ohne Zugangsdaten und ohne abweichenden Port sind zulässig.')
    if host in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be', 'www.youtu.be', 'youtube-nocookie.com', 'www.youtube-nocookie.com'):
        return _('YouTube ist nur für kostenlose Inhalte zugelassen. Für die Paywall bitte Vimeo verwenden.')
    if host not in ('vimeo.com', 'www.vimeo.com', 'player.vimeo.com'):
        return _('Dieser Anbieter wird für die Paywall nicht unterstützt. Bitte eine direkte Vimeo-Video- oder Event-Embed-URL verwenden.')
    path = u.path.rstrip('/')
    if re.match(r'^/(?:showcase|album)(?:/|$)', path):
        return _('Vimeo-Showcase erkannt (Videosammlung). Die Paywall unterstützt keine Showcase- oder Playlist-URLs. Bitte ein einzelnes Video aus dem Showcase öffnen oder den offiziellen Live-Event-Player verwenden.')
    if re.match(r'^/event(?:/|$)', path):
        return _('Vimeo-Live-Event erkannt, aber kein unterstütztes Player-Format. In Vimeo den Event öffnen, Embed / Player only wählen und die src-Adresse aus dem iframe kopieren. Unterstütztes Format: https://vimeo.com/event/123456/embed.')
    return _('Vimeo-URL erkannt, aber kein unterstützter Einzelvideo-Link. Beispiele: https://vimeo.com/123456 oder https://player.vimeo.com/video/123456. Bei nicht gelisteten Videos den von Vimeo bereitgestellten Hash beibehalten.')


def paywall_url_errors(url, published):
    """One effective source for all paid playback, including the timed preview."""
    if (published or url) and not vimeo_embed(url):
        return [_('Ziel-/Stream-URL: %s') % vimeo_url_error(url)]
    return []


def access_state(mode, started, session_match, expires, now):
    if mode=='forever': return 'full'
    if mode!='once': return 'used'
    if not started: return 'new'
    if session_match and expires and expires>now: return 'full'
    return 'used'


def protect_metadata(result, amount, currency, preview_minutes, mode):
    return dict(result,url='',embed_url='',paywall=True,price_gross=amount,price_currency=currency,preview_minutes=preview_minutes,paywall_mode=mode)


class Content(models.Model):
    _inherit='gl.app.content'
    paywall_product_id=fields.Many2one('product.product',string='Paywall: Odoo-Produkt',domain="[('sale_ok','=',True),('type','=','service')]",ondelete='restrict')
    paywall_company_id=fields.Many2one('res.company',string='Verkaufsgesellschaft',default=lambda self:self.env.company)
    paywall_mode=fields.Selection([('forever','Dauerhaft / beliebig oft'),('once','Eine Wiedergabesitzung (bis 6 Stunden)')],default='forever',required=True,string='Kaufberechtigung')
    preview_minutes=fields.Integer(default=0,string='Gratis-Vorschau (Minuten)',help='0 = Zahlung vor Beginn. Ab 1 Minute läuft derselbe Vimeo-Player bis zum Ablauf der einmaligen Gratis-Zeit pro Kundenkonto. Auch Pausen zählen.')
    preview_url=fields.Char(string='Alte Vorschau-URL (nicht mehr verwendet)', readonly=True, copy=False)
    paywall_currency_id=fields.Many2one('res.currency',related='paywall_company_id.currency_id')
    paywall_gross=fields.Monetary(string='Bruttopreis',compute='_compute_paywall_gross',currency_field='paywall_currency_id')

    @api.depends('paywall_product_id','paywall_company_id')
    def _compute_paywall_gross(self):
        for r in self:
            r.paywall_gross=r._paywall_price()[0] if r.paywall_product_id and r.paywall_company_id else 0

    def _paywall_price(self):
        self.ensure_one()
        company=self.paywall_company_id or self.env.company
        product=self.paywall_product_id.with_company(company)
        currency=company.currency_id
        taxes=product.taxes_id.filtered(lambda t:t.company_id==company)
        total=taxes.compute_all(product.lst_price,currency=currency,quantity=1,product=product)['total_included']
        return currency.round(total),currency

    @api.constrains('paywall_product_id','paywall_company_id','paywall_mode','preview_minutes','url','embed_url','kind','source','published')
    def _validate_paywall(self):
        for r in self:
            if not r.paywall_product_id: continue
            if r.kind not in ('live','video') or r.source!='browser': raise ValidationError(_('Paywall nur für eingebettete Vimeo-Livestreams oder Vimeo-Mediathek-Videos. Bitte als Quelle In-App-Player wählen.'))
            if not r.paywall_company_id or not r.paywall_product_id.sale_ok or r.paywall_product_id.type!='service': raise ValidationError(_('Bitte ein verkaufbares Dienstleistungsprodukt und eine Gesellschaft wählen.'))
            if r.paywall_product_id.company_id and r.paywall_product_id.company_id!=r.paywall_company_id: raise ValidationError(_('Produkt und Verkaufsgesellschaft stimmen nicht überein.'))
            if r.preview_minutes<0 or r.preview_minutes>180: raise ValidationError(_('Vorschau: 0 bis 180 Minuten.'))
            errors = paywall_url_errors(r.url, r.published)
            if errors:
                raise ValidationError(_('Paywall: Bitte folgende Videoquellen korrigieren:') + '\n\n' + '\n\n'.join(errors))
            if r._paywall_price()[0]<=0: raise ValidationError(_('Der Bruttopreis muss positiv sein.'))

    def action_publish_plan(self):
        self._validate_paywall()
        return super().action_publish_plan()

    def _public_data(self):
        result=super()._public_data()
        if self.paywall_product_id:
            amount,currency=self._paywall_price()
            result=protect_metadata(result,amount,currency.name,self.preview_minutes,self.paywall_mode)
        return result


class SaleOrder(models.Model):
    _inherit='sale.order'
    gl_media_content_id=fields.Many2one('gl.app.content',index=True,copy=False,ondelete='restrict',readonly=True)
    gl_media_product_id=fields.Many2one('product.product',copy=False,ondelete='restrict',readonly=True)
    gl_media_mode=fields.Selection([('forever','Dauerhaft'),('once','Einmalig')],copy=False,readonly=True)
    gl_media_started=fields.Datetime(copy=False,readonly=True)
    gl_media_until=fields.Datetime(copy=False,readonly=True)
    gl_media_session=fields.Char(copy=False,readonly=True,groups='base.group_system')

    def _gl_media_paid(self):
        self.ensure_one()
        if not self.gl_media_content_id or not self.gl_media_product_id or self.state!='sale' or self.amount_total<=0: return False
        lines=self.order_line.filtered(lambda l:not l.display_type and not l.is_downpayment)
        if len(lines)!=1 or lines.product_id!=self.gl_media_product_id or lines.product_uom_qty!=1: return False
        # Authorized/pending/test transactions never grant access. Refund transactions reduce the sum.
        allow_test=self.env['ir.config_parameter'].sudo().get_param('gl_app.paywall_allow_test_payments','0')=='1'
        txs=self.transaction_ids
        # Refund children may not themselves carry the sale-order association.
        txs |= txs.mapped('child_transaction_ids').filtered(lambda t:t.operation=='refund')
        paid=sum((-abs(t.amount) if t.operation=='refund' else t.amount) for t in txs if t.state=='done' and t.operation!='validation' and t.currency_id==self.currency_id and (allow_test or t.is_live))
        # Posted credit notes revoke access (conservative: any credit note linked to this order).
        if self.invoice_ids.filtered(lambda m:m.state=='posted' and m.move_type=='out_refund'): return False
        return self.currency_id.compare_amounts(paid,self.amount_total)>=0


class Preview(models.Model):
    _name='gl.app.media.preview'
    _description='Einmalige Medienvorschau pro Kundenkonto'
    _content_partner_unique=models.Constraint('UNIQUE(content_id,partner_id)','Vorschau bereits gestartet.')
    content_id=fields.Many2one('gl.app.content',required=True,ondelete='cascade',index=True)
    partner_id=fields.Many2one('res.partner',required=True,ondelete='cascade',index=True)
    started=fields.Datetime(required=True)
    expires=fields.Datetime(required=True)
    seconds=fields.Integer(required=True)
