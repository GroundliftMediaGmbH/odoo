import re
import time
from urllib.parse import urlsplit
from odoo import http
from odoo.http import request
from werkzeug.exceptions import BadRequest
from odoo.addons.website_event_sale.controllers.main import WebsiteEventSaleController

class AppPurchase(http.Controller):
    @http.route('/groundlift/app/buy',type='http',auth='public',website=True,methods=['GET'],sitemap=False)
    def buy(self,target='',**kw):
        # Only same-site, known Odoo event paths. No arbitrary redirect.
        u=urlsplit(target)
        match=re.fullmatch(r'/(?:[a-z]{2}(?:_[A-Z]{2})?/)?event/(?:[^/]+-)?([0-9]+)(?:/register|/page/[^/]+)?/?',u.path)
        if u.scheme or u.netloc or not match or '\\' in target or any(ord(x)<32 for x in target):raise BadRequest()
        request.session['gl_app_entry']={'event':int(match.group(1)),'until':int(time.time())+3600}
        return request.redirect(target,code=303)

class AppEventSale(WebsiteEventSaleController):
    @http.route()
    def registration_confirm(self,event,**post):
        return super().registration_confirm(event,**post)

    def _create_attendees_from_registration_post(self,event,registration_data):
        regs=super()._create_attendees_from_registration_post(event,registration_data)
        marker=request.session.get('gl_app_entry') or {}
        if marker.get('event')==event.id and marker.get('until',0)>=time.time():
            regs.sudo().filtered(lambda r:r.sale_order_id and r.sale_order_id.website_id).write({'gl_app_purchase':True})
            request.session.pop('gl_app_entry',None)
        return regs
