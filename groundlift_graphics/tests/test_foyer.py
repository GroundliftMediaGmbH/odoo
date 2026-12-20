"""Regression tests for the public display. No external website requests."""
import base64
from datetime import datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from odoo import fields
from odoo.tests import TransactionCase, tagged

from ..controllers import foyer, foyer_site


@tagged("post_install", "-at_install")
class TestFoyer(TransactionCase):

    def test_calendar_boundaries(self):
        for day, expected_hours in ((datetime(2026, 3, 29, 12), 23),
                                    (datetime(2026, 10, 25, 12), 25)):
            start, end = foyer_site.day_bounds(day)
            self.assertEqual(end - start, timedelta(hours=expected_hours))
        self.assertEqual(
            foyer_site.day_bounds(datetime(2026, 12, 31, 23)),
            (datetime(2026, 12, 31, 23), datetime(2027, 1, 1, 23)),
        )

    def test_public_card(self):
        html = """
          <article class="event-card-new" itemscope="">
            <meta itemprop="name" content="Bühne &amp; Band – AUSVERKAUFT">
            <meta itemprop="startDate" content="2026-07-14T20:30:00+02:00">
            <div itemprop="location"><meta itemprop="name" content="Anderer Name"></div>
            <img itemprop="image" src="https://groundlift.odoo.com/web/image/event.event/17/x_studio_website_header">
            <div class="event-cat-tag">Konzert</div>
            <a class="btn-ticket" href="https://groundlift.odoo.com/event/buhne-17/register">Infos</a>
          </article>"""
        cards = foyer_site.parse_cards(html.encode())
        event = SimpleNamespace(id=17, name="Bühne & Band", date_begin=datetime(2026, 7, 14, 18, 30))
        card = foyer_site.match_card(cards, event)
        self.assertEqual(foyer_site.clean_title(card["name"]), event.name)
        self.assertTrue(card["sold"])
        self.assertEqual(card["category"], "Konzert")
        self.assertFalse(foyer_site.match_card([dict(card, ref="18")], event))
        anonymous = dict(card, ref="")
        self.assertEqual(foyer_site.match_card([anonymous], event), anonymous)
        self.assertFalse(foyer_site.match_card([anonymous, anonymous], event))
        event.date_begin += timedelta(hours=1)
        self.assertFalse(foyer_site.match_card(cards, event))
        self.assertFalse(foyer_site.image_url("javascript:alert(1)"))
        self.assertFalse(foyer_site.image_url("data:text/html,test"))
        self.assertTrue(foyer_site.sold_label("Konzert", "AUSVERKAUFT! Heute im Theater."))
        self.assertFalse(foyer_site.sold_label("Konzert", "Nach 20 ausverkauften Shows"))
        self.assertFalse(foyer_site.sold_label("Konzert – fast ausverkauft"))

    def test_sold_out_logic(self):
        limited = SimpleNamespace(price=25, seats_limited=True, seats_max=12, seats_available=0)
        open_ticket = SimpleNamespace(price=25, seats_limited=False, seats_max=0, seats_available=0)
        free = SimpleNamespace(price=0)
        self.assertTrue(foyer._at_capacity(limited))
        self.assertFalse(foyer._at_capacity(open_ticket))
        event = SimpleNamespace(name="Test", event_ticket_ids=[free])
        self.assertEqual(foyer._ticket_info(event, {}), ("Eintritt frei", False))
        event.event_ticket_ids = []
        self.assertEqual(foyer._ticket_info(event, {}), ("Auf Anfrage", False))

    def test_only_raster_graphics(self):
        buffer = BytesIO()
        Image.new("RGB", (160, 90), "#002E59").save(buffer, "JPEG")
        raw = buffer.getvalue()
        self.assertEqual(foyer._raster(base64.b64encode(raw)), (raw, "image/jpeg"))
        self.assertFalse(foyer._raster(base64.b64encode(b"<svg></svg>")))
        self.assertFalse(foyer._raster(base64.b64encode(raw[:30])))

    def test_only_published_today_and_latest_entrance_output(self):
        website = self.env["website"].search([("company_id", "=", self.env.company.id)], limit=1)
        if not website:
            self.skipTest("Keine Website für die Testfirma")
        events = self.env["event.event"].with_context(groundlift_skip_sync=True)
        stage = self.env["event.stage"].create({"name": "GL Foyer Test"})
        self.env["ir.config_parameter"].sudo().set_param(
            "groundlift_event_sync.announced_stage_aliases", "GL Foyer Test",
        )
        now = fields.Datetime.now() + timedelta(days=430)
        start, end = foyer_site.day_bounds(now)
        values = {
            "name": "Foyer Test", "date_begin": start + timedelta(hours=18),
            "date_end": start + timedelta(hours=20), "date_tz": "Europe/Berlin",
            "website_id": website.id, "company_id": self.env.company.id,
            "stage_id": stage.id, "is_published": True,
        }
        if "groundlift_publish_on_external_site" in events._fields:
            values["groundlift_publish_on_external_site"] = True
        event = events.create(values)
        hidden = events.create(dict(values, name="Privat", is_published=False))
        tomorrow = events.create(dict(values, name="Morgen", date_begin=end, date_end=end + timedelta(hours=1)))
        poster = self.env["gl.graphics.poster"].create({"event_id": event.id})
        buf = BytesIO()
        Image.new("RGB", (160, 90)).save(buf, "JPEG")
        output = self.env["gl.graphics.output"].create({
            "poster_id": poster.id, "template_key": "foyer_eingang",
            "template_name": "Foyer Eingang", "filename": "test.jpg",
            "image": base64.b64encode(buf.getvalue()),
        })
        output.copy({"template_key": "foyer", "template_name": "Foyer", "image": output.image})
        selected, outputs, _end = foyer._events_and_outputs(self.env, website, now)
        self.assertIn(event.id, selected.ids)
        self.assertNotIn(hidden.id, selected.ids)
        self.assertNotIn(tomorrow.id, selected.ids)
        self.assertEqual(outputs[event.id].id, output.id)
        poster.active = False
        with patch.object(foyer, "public_cards", return_value=[]):
            programme = foyer._programme(self.env, website, now)
        slide = next(item for item in programme["slides"] if item["id"] == event.id)
        self.assertNotIn("poster", slide)
        self.assertIn("price", slide)
        event.is_published = False
        selected, outputs, _end = foyer._events_and_outputs(self.env, website, now)
        self.assertNotIn(event.id, selected.ids)
        self.assertNotIn(event.id, outputs)
