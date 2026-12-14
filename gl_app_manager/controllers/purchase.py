import re
import secrets
import time
from html import escape
from urllib.parse import urlsplit
from odoo import http
from odoo.http import request
from werkzeug.exceptions import BadRequest
from odoo.addons.website_event_sale.controllers.main import WebsiteEventSaleController
from .location import cfg, reply, NO_STORE, own_tickets, now
from datetime import timedelta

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


class AppPurchase(http.Controller):
    @http.route('/groundlift/app/buy', type='http', auth='public', website=True, methods=['GET'], sitemap=False)
    def buy(self, target='', **kw):
        event_id = valid_target(target)
        if not event_id:
            raise BadRequest()
        t = int(time.time())
        token = secrets.token_hex(24)
        flows = get_flows(request.session, t)
        # Bound session storage; no legacy session-wide marker is consulted.
        flows = dict(sorted(flows.items(), key=lambda item: item[1]['until'])[-15:])
        flows[token] = {'event': event_id, 'website': request.website.id, 'until': t + FLOW_TTL}
        request.session[FLOW_KEY] = flows
        # Tab-specific sessionStorage, not a cookie or global session flag.
        # If JavaScript/storage is blocked the link performs an ordinary web purchase.
        body = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>Groundlift</title></head><body style="background:#1b1b1b;color:white;font:16px sans-serif">'
                '<p>Ticketshop wird geöffnet …</p><a id="gl-app-entry" href="' + escape(target, quote=True) +
                '" data-flow="' + token + '">Zum Ticketshop</a>'
                '<script src="/gl_app_manager/static/src/app_checkout.js?v=19.0.1.5.2" defer></script></body></html>')
        return request.make_response(body, headers=NO_STORE + [('Content-Type', 'text/html; charset=utf-8')])

    @http.route('/groundlift/app/checkout-result', type='http', auth='public', website=True, methods=['GET'], sitemap=False)
    def checkout_result(self, **kw):
        # Called only by the app-originating browser tab, after normal Odoo confirmation.
        token = request.httprequest.headers.get('X-Groundlift-Checkout', '')
        flow = get_flow(request.session, token, time.time())
        order_id = request.session.get('sale_last_order_id')
        if not flow or not order_id or flow.get('order') != order_id or flow.get('website') != request.website.id:
            return reply({'redirect': False})
        order = request.env['sale.order'].sudo().browse(order_id).exists()
        config = cfg()
        if not order or not config or not config.tickets_enabled or request.env.user._is_public():
            return reply({'redirect': False})
        tx = order.get_portal_last_transaction()
        lines = order.order_line.filtered(lambda l: not l.display_type and l.product_uom_qty > 0 and l.price_total > 0)
        regs_model = request.env['event.registration'].sudo().with_context(active_test=False)
        all_regs = regs_model.search([('sale_order_id', '=', order.id), ('state', '!=', 'cancel')])
        owned = regs_model.search(own_tickets() + [('sale_order_id', '=', order.id), ('gl_app_purchase', '=', True), ('event_id.date_end', '>=', now()-timedelta(days=1))])
        allowed = eligible(flow, order.id, request.website.id, request.env.user.partner_id.id,
                           order.partner_id.id, order.state, order.amount_total, tx.state if tx else '',
                           owned.ids, all_regs.ids, bool(lines and all(l.event_ticket_id for l in lines)), True)
        # Standard Odoo confirmation stays visible whenever there is any uncertainty.
        return reply({'redirect': allowed})


class AppEventSale(WebsiteEventSaleController):
    @http.route()
    def registration_confirm(self, event, **post):
        # The token is injected only in the actual app tab's attendee form.
        token = post.pop('gl_app_flow', '')
        flow = get_flow(request.session, token, time.time())
        if flow and not flow.get('order') and flow.get('event') == event.id and flow.get('website') == request.website.id:
            request.update_context(gl_app_flow_token=token)
        return super().registration_confirm(event, **post)

    def _create_attendees_from_registration_post(self, event, registration_data):
        regs = super()._create_attendees_from_registration_post(event, registration_data)
        token = request.env.context.get('gl_app_flow_token')
        flow = get_flow(request.session, token, time.time())
        if flow and not flow.get('order') and flow.get('event') == event.id and flow.get('website') == request.website.id:
            app_regs = regs.sudo().filtered(lambda r: r.sale_order_id and r.sale_order_id.website_id.id == request.website.id)
            if app_regs and len(app_regs.sale_order_id) == 1:
                app_regs.write({'gl_app_purchase': True})
                flows = get_flows(request.session, time.time())
                flows[token] = dict(flow, order=app_regs.sale_order_id.id, regs=app_regs.ids)
                request.session[FLOW_KEY] = flows
        return regs
