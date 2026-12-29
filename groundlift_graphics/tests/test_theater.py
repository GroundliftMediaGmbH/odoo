"""Odoo regression tests for the Theater Konzert display and its state."""
import base64
from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from odoo import fields
from odoo.tests import TransactionCase, tagged

from ..controllers import foyer, foyer_site, theater


@tagged("post_install", "-at_install")
class TestTheater(TransactionCase):

    def test_persistent_blackout_and_website_isolation(self):
        # Artificial website ids are sufficient here; no website is modified.
        first, second = SimpleNamespace(id=-1), SimpleNamespace(id=-2)
        params = self.env["ir.config_parameter"].sudo()
        for website in (first, second):
            params.set_param(theater._state_key(website), False)
        self.assertFalse(theater._blackout(self.env, first))
        theater._set_blackout(self.env, first, True)
        self.assertTrue(theater._blackout(self.env, first))
        self.assertFalse(theater._blackout(self.env, second))
        theater._set_blackout(self.env, first, True)  # idempotent
        theater._set_blackout(self.env, first, False)
        self.assertFalse(theater._blackout(self.env, first))
        self.assertEqual(params.get_param(theater._state_key(first)), "0")

    def test_controller_permission(self):
        company = self.env.company
        website = SimpleNamespace(sudo=lambda: SimpleNamespace(company_id=company))

        def env(internal, companies):
            return SimpleNamespace(user=SimpleNamespace(
                has_group=lambda group: internal and group == "base.group_user",
                company_ids=companies,
            ))

        self.assertTrue(theater._may_control(env(True, [company]), website))
        self.assertFalse(theater._may_control(env(False, [company]), website))
        self.assertFalse(theater._may_control(env(True, []), website))

    def test_today_theater_template_and_publication_gate(self):
        company = self.env.company
        website = self.env["website"].search([("company_id", "=", company.id)], limit=1)
        if not website:
            self.skipTest("Keine Website für Testfirma")
        events = self.env["event.event"].with_context(groundlift_skip_sync=True)
        stage = self.env["event.stage"].create({"name": "GL Theater Test"})
        self.env["ir.config_parameter"].sudo().set_param(
            "groundlift_event_sync.announced_stage_aliases", "GL Theater Test",
        )
        now = fields.Datetime.now() + timedelta(days=430)
        start, end = foyer_site.day_bounds(now)
        values = {
            "name": "Theater Test", "date_begin": start + timedelta(hours=18),
            "date_end": start + timedelta(hours=20), "date_tz": "Europe/Berlin",
            "website_id": website.id, "company_id": company.id,
            "stage_id": stage.id, "is_published": True,
        }
        if "groundlift_publish_on_external_site" in events._fields:
            values["groundlift_publish_on_external_site"] = True
        event = events.create(values)
        hidden = events.create(dict(values, name="Privat", is_published=False))
        tomorrow = events.create(dict(values, name="Morgen", date_begin=end, date_end=end + timedelta(hours=1)))
        poster = self.env["gl.graphics.poster"].create({"event_id": event.id})
        buf = BytesIO()
        Image.new("RGB", (1920, 1080)).save(buf, "JPEG")
        output = self.env["gl.graphics.output"].create({
            "poster_id": poster.id, "template_key": "theater_konzert",
            "template_name": "Theater Konzert", "filename": "test.jpg",
            "image": base64.b64encode(buf.getvalue()),
        })
        other = output.copy({"template_key": "foyer_eingang", "template_name": "Foyer Eingang", "image": output.image})
        with patch.object(theater, "public_cards", return_value=[]):
            data = theater._programme(self.env, website, now)
            current = next(slide for slide in data["slides"] if slide["id"] == event.id)
            self.assertNotIn(hidden.id, [slide["id"] for slide in data["slides"]])
            self.assertNotIn(tomorrow.id, [slide["id"] for slide in data["slides"]])
            self.assertEqual(current["poster"], "/theaterkonzert/bild/" + foyer._image_key(event, output))
            self.assertNotEqual(current["poster"], "/theaterkonzert/bild/" + foyer._image_key(event, other))
            fallback = next(slide for slide in theater._programme(self.env, website, now, True)["slides"] if slide["id"] == event.id)
            self.assertNotIn("poster", fallback)
            self.assertIn("price", fallback)
