# -*- coding: utf-8 -*-
from hmac import compare_digest

from odoo import http
from odoo.http import request


class ArtistPortalTicketSummaryController(http.Controller):

    @http.route(
        '/event/artist-ticket-summary/<int:summary_id>/<string:token>',
        type='http', auth='public', website=True, sitemap=False, methods=['GET'],
    )
    def artist_portal_ticket_summary(self, summary_id, token, **kwargs):
        summary = request.env['gl.artist.portal.ticket.summary'].sudo().browse(summary_id).exists()
        # This token is completely independent of the existing artist portal.
        # Compare bytes so even a malformed non-ASCII token returns a 404.
        if (not summary or not summary.enabled or not summary.access_token
                or not compare_digest(summary.access_token.encode('utf-8'), token.encode('utf-8'))
                or not summary._selected_tickets()):
            return request.not_found()

        # Pass only the two display values, never events, registration records,
        # attendee names, prices, ticket IDs or the original artist portal token.
        html = request.render(
            'gl_event_artist_portal.artist_portal_ticket_summary_page',
            {'summary_name': summary.name, 'summary_total': summary.ticket_total},
            lazy=False,
        )
        # With lazy=False, Odoo 19 returns rendered Markup, not an HTTP
        # response. Wrap the rendered HTML before applying response headers.
        return request.make_response(str(html), headers=[
            ('Content-Type', 'text/html; charset=utf-8'),
            ('Cache-Control', 'no-store, private, max-age=0'),
            ('Pragma', 'no-cache'),
            ('Referrer-Policy', 'no-referrer'),
            ('X-Robots-Tag', 'noindex, nofollow, noarchive'),
            ('X-Content-Type-Options', 'nosniff'),
            ('X-Frame-Options', 'DENY'),
        ])
