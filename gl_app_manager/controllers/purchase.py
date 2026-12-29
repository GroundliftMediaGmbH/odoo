import re
import secrets
import time
from html import escape
from urllib.parse import urlsplit, parse_qsl, urlencode, urlunsplit
from odoo import http
from odoo.http import request
from werkzeug.exceptions import BadRequest
from odoo.addons.website_event_sale.controllers.main import WebsiteEventSaleController
from .location import cfg, reply, NO_STORE, own_tickets, now

FLOW_KEY = 'gl_app_checkout_flows_v2'
FLOW_TTL = 4 * 3600
TOKEN_RE = re.compile(r'[0-9a-f]{48}')


def valid_target(target):
    if not isinstance(target, str) or len(target) > 4000 or '\\' in target or any(ord(x) < 32 or ord(x) == 127 for x in target):
        return None
    try:
        u = urlsplit(target)
    except ValueError:
        return None
    match = re.fullmatch(r'/(?:[a-z]{2}(?:_[A-Z]{2})?/)?event/(?:[^/]+-)?([0-9]+)(?:/register|/page/[^/]+)?/?', u.path)
    return int(match.group(1)) if match and not u.scheme and not u.netloc and not target.startswith('//') else None


def get_flows(session, t):
    raw = session.get(FLOW_KEY) or {}
    return {k: v for k, v in raw.items() if isinstance(v, dict) and v.get('until', 0) >= t} if isinstance(raw, dict) else {}


def get_flow(session, token, t):
    if not isinstance(token, str) or not TOKEN_RE.fullmatch(token):
        return None
    return get_flows(session, t).get(token)


def eligible(flow, order_id, website_id, user_id, buyer_id, order_state, amount, tx_state, owned_ids, all_ids, event_only, enabled):
    """Fail closed: only the specific paid, app-only order in its original tab.
    No account or QR authorization is derived from the app marker."""
    return bool(flow and order_id and flow.get('order') == order_id and flow.get('website') == website_id
                and user_id and buyer_id == user_id and order_state == 'sale' and amount > 0 and tx_state == 'done'
                and enabled and event_only and flow.get('regs') and set(flow['regs']) == set(all_ids) == set(owned_ids))


def confirmation_order(flow, source, last_order_id):
    """Only a checkout confirmation for this exact tab/order may trigger the redirect."""
    if not flow or not flow.get('order') or not isinstance(source, str):
        return None
    if not source.startswith('/') or source.startswith('//') or len(source)>500:
        return None
    order_id=flow['order']
    # Odoo website_sale can end on the regular shop confirmation or the
    # event-specific registration completion page. A portal return includes an ID.
    prefix=r'/(?:[a-z]{2}(?:_[A-Z]{2})?/)?'
    if re.fullmatch(prefix+r'shop/(?:confirmation|payment/confirmation)/?',source):
        return order_id if last_order_id==order_id or (flow.get('native') and not last_order_id) else None
    event_match=re.fullmatch(prefix+r'event/(?:[^/]+-)?([0-9]+)/registration/(?:success|complete|confirm)/?',source)
    if event_match:
        return order_id if int(event_match.group(1))==flow.get('event') and last_order_id in (None,False,order_id) else None
    portal=re.fullmatch(prefix+r'my/orders/([0-9]+)/?',source)
    return order_id if portal and int(portal.group(1))==order_id else None


def marked_target(target, token):
    u=urlsplit(target)
    query=[(key,value) for key,value in parse_qsl(u.query,keep_blank_values=True) if key!='gl_app_flow']
    query.append(('gl_app_flow',token))
    return urlunsplit(('', '', u.path,urlencode(query),'gl_app_flow='+token))


class AppPurchase(http.Controller):
    @http.route('/groundlift/app/buy', type='http', auth='user', website=True, methods=['GET'], sitemap=False)
    def buy(self, target='', **kw):
        event_id = valid_target(target)
        if not event_id:
            raise BadRequest()
        t = int(time.time())
        token = secrets.token_hex(24)
        flows = get_flows(request.session, t)
        # Bound session storage; no legacy session-wide marker is consulted.
        flows = dict(sorted(flows.items(), key=lambda item: item[1]['until'])[-15:])
        flows[token] = {'event': event_id, 'website': request.website.id, 'buyer':request.env.user.partner_id.id,'native':bool(re.search(r'GroundliftCheckout/1\.0\.(?:17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32)\b',request.httprequest.headers.get('User-Agent',''))),'until': t + FLOW_TTL}
        request.session[FLOW_KEY] = flows
        # Tab-specific sessionStorage, not a cookie or global session flag.
        # If storage is unavailable, the explicit URL still identifies the registration;
        # without JS, Odoo's normal checkout remains available.
        body = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>Groundlift</title></head><body style="background:#1b1b1b;color:white;font:16px sans-serif">'
                '<p>Ticketshop wird geöffnet …</p><a id="gl-app-entry" href="' + escape(marked_target(target,token), quote=True) +
                '" data-flow="' + token + '">Zum Ticketshop</a>'
                '<script src="/gl_app_manager/static/src/app_checkout.js?v=19.0.1.7.4" defer></script></body></html>')
        return request.make_response(body, headers=NO_STORE + [('Content-Type', 'text/html; charset=utf-8')])

    @http.route('/groundlift/app/checkout-result', type='http', auth='public', website=True, methods=['GET'], sitemap=False)
    def checkout_result(self, **kw):
        # Called only by the app-originating browser tab, after normal Odoo confirmation.
        token = request.httprequest.headers.get('X-Groundlift-Checkout', '')
        flow = get_flow(request.session, token, time.time())
        source=request.httprequest.headers.get('X-Groundlift-Checkout-Path','/shop/confirmation')
        order_id=confirmation_order(flow,source,request.session.get('sale_last_order_id') or request.session.get('sale_order_id'))
        if not flow or not order_id or flow.get('website') != request.website.id:
            return reply({'redirect': False})
        order = request.env['sale.order'].sudo().browse(order_id).exists()
        config = cfg()
        if not order or not config or not config.tickets_enabled or request.env.user._is_public() or (flow.get('buyer') and flow['buyer']!=request.env.user.partner_id.id):
            return reply({'redirect': False})
        tx = order.get_portal_last_transaction()
        lines = order.order_line.filtered(lambda l: not l.display_type and l.product_uom_qty > 0 and l.price_total > 0)
        regs_model = request.env['event.registration'].sudo().with_context(active_test=False)
        all_regs = regs_model.search([('sale_order_id', '=', order.id), ('state', '!=', 'cancel')])
        owned = regs_model.search(own_tickets() + [('sale_order_id', '=', order.id), ('gl_app_purchase', '=', True), ('event_id.date_end', '>', now())])
        allowed = eligible(flow, order.id, request.website.id, request.env.user.partner_id.id,
                           order.partner_id.id, order.state, order.amount_total, tx.state if tx else '',
                           owned.ids, all_regs.ids, bool(lines and all(l.event_ticket_id for l in lines)), True)
        # Standard Odoo confirmation stays visible whenever there is any uncertainty.
        # Retry briefly only while THIS order is processing; never follow another order.
        retry=bool(not allowed and order.partner_id==request.env.user.partner_id and tx and tx.state in ('pending','authorized','done') and all_regs and set(flow.get('regs',[]))==set(all_regs.ids))
        if allowed:
            flows=get_flows(request.session,time.time()); flows.pop(token,None); request.session[FLOW_KEY]=flows
        return reply({'redirect': allowed,'retry':retry})


class AppEventSale(WebsiteEventSaleController):
    @http.route()
    def registration_confirm(self, event, **post):
        # The token is injected only in the actual app tab's attendee form.
        token = post.pop('gl_app_flow', '')
        request._gl_app_registration_ids=[]
        flow = get_flow(request.session, token, time.time())
        if flow and not flow.get('order') and flow.get('event') == event.id and flow.get('website') == request.website.id and (not flow.get('buyer') or flow['buyer']==request.env.user.partner_id.id):
            request.update_context(gl_app_flow_token=token)
        result=super().registration_confirm(event, **post)
        if flow and request._gl_app_registration_ids:
            self._gl_bind_app_regs(event,request.env['event.registration'].sudo().browse(request._gl_app_registration_ids).exists(),token)
        return result

    def _create_attendees_from_registration_post(self, event, registration_data):
        regs = super()._create_attendees_from_registration_post(event, registration_data)
        token = request.env.context.get('gl_app_flow_token')
        if token:
            request._gl_app_registration_ids=regs.ids
            self._gl_bind_app_regs(event,regs,token)
        return regs

    def _gl_bind_app_regs(self,event,regs,token):
        flow = get_flow(request.session, token, time.time())
        if flow and not flow.get('order') and flow.get('event') == event.id and flow.get('website') == request.website.id and (not flow.get('buyer') or flow['buyer']==request.env.user.partner_id.id):
            app_regs = regs.sudo().filtered(lambda r: r.event_id.id==event.id and r.sale_order_id and r.sale_order_id.website_id.id == request.website.id)
            if app_regs and len(app_regs)==len(regs) and len(app_regs.sale_order_id) == 1:
                app_regs.write({'gl_app_purchase': True})
                flows = get_flows(request.session, time.time())
                flows[token] = dict(flow, order=app_regs.sale_order_id.id, regs=app_regs.ids)
                request.session[FLOW_KEY] = flows
