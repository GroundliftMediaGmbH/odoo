"""Integration tests for the Sudhaus menu. Run in an Odoo 19 test database."""
import base64
from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

from ..controllers import foyer, foyer_site, sudhaus
from ..models.drink_layout import normalize_config, concert_config, render_card, rows, SIZE, SPLIT
from ..models.drink_card_profile import _gross_price, _format_price


def config(product_id=False):
    return {"footer": "Test", "columns": [[{
        "name": "KATEGORIE", "rows": [
            {"kind": "product", "product_id": product_id, "label": "NEUER NAME",
             "details": "0,33 l", "gap": False},
            {"kind": "product", "product_id": False, "label": "Nicht zugeordnet"},
        ],
    }], []]}


@tagged("post_install", "-at_install")
class TestSudhaus(TransactionCase):

    def _product(self, included=False):
        company = self.env.company
        tax = self.env["account.tax"].create({
            "name": "Sudhaus Test VAT", "amount": 19, "amount_type": "percent",
            "type_tax_use": "sale", "price_include_override": "tax_included" if included else "tax_excluded",
            "company_id": company.id,
        })
        return self.env["product.product"].create({
            "name": "Sudhaus Test Artikel", "type": "consu", "lst_price": 10,
            "sale_ok": True, "company_id": company.id, "taxes_id": [(6, 0, tax.ids)],
        })

    def test_reference_layout_and_schema(self):
        default = normalize_config(concert_config())
        self.assertEqual(len([r for r in rows(default) if r["kind"] == "product"]), 46)
        self.assertFalse(any("price" in r for r in rows(default)))
        with self.assertRaises(ValueError):
            normalize_config({"columns": []})
        card = {"columns": [[{"name": "BIER", "rows": [
            {"kind": "product", "label": "TEST", "details": "0,5 l", "price": "4,50 €"},
        ]}], []], "footer": ""}
        with Image.open(BytesIO(render_card(card))) as image:
            self.assertEqual(image.size, SIZE)
            self.assertEqual(image.getpixel((SPLIT - 1, 200))[3], 0)
            self.assertEqual(image.getpixel((SPLIT, 200)), (218, 65, 34, 255))

    def test_included_and_excluded_taxes(self):
        company = self.env.company
        excluded, included = self._product(False), self._product(True)
        self.assertAlmostEqual(_gross_price(excluded, company)[0], 11.9, places=2)
        self.assertAlmostEqual(_gross_price(included, company)[0], 10.0, places=2)
        self.assertAlmostEqual(_gross_price(excluded.with_context(force_price_include=True), company)[0], 11.9, places=2)

    def test_preset_assignment_and_price_update(self):
        company = self.env.company
        product = self._product()
        event = self.env["event.event"].with_context(groundlift_skip_sync=True).create({
            "name": "Sudhaus Grafik Test", "date_begin": fields.Datetime.now()+timedelta(days=20),
            "date_end": fields.Datetime.now()+timedelta(days=20,hours=2), "company_id": company.id,
        })
        poster = self.env["gl.graphics.poster"].create({"event_id": event.id})
        payload = poster.save_drink_preset(False, "Sudhaus Test", config(product.id))
        self.assertEqual(event.gl_sudhaus_drink_profile_id.id, payload["selected"])
        self.assertEqual(payload["missing"], 1)
        self.assertEqual(payload["products"][0]["price"], _format_price(11.9, company.currency_id))
        previous = payload["revision"]
        product.lst_price = 12
        payload = poster.get_drink_card_data()
        self.assertNotEqual(payload["revision"], previous)
        self.assertEqual(payload["products"][0]["price"], _format_price(14.28, company.currency_id))
        modified = config(product.id)
        modified["columns"][0][0]["name"] = "NEU"
        payload = poster.save_drink_preset(payload["selected"], "Sudhaus Test", modified)
        self.assertEqual(payload["config"]["columns"][0][0]["name"], "NEU")
        profile = event.gl_sudhaus_drink_profile_id
        _cfg, _info, public, _rev, _missing = profile._resolved_card(company, profile)
        self.assertEqual(public["columns"][0][0]["rows"][0]["label"], "NEUER NAME")
        self.assertEqual(len(public["columns"][0][0]["rows"]), 1)
        product.active = False
        self.assertFalse(poster.get_drink_card_data()["products"])
        with self.assertRaises(ValidationError):
            poster.save_drink_preset(profile.id, "Sudhaus Test", modified)

    def test_today_template_selection_and_live_menu(self):
        company = self.env.company
        website = self.env["website"].search([("company_id", "=", company.id)], limit=1)
        if not website:
            self.skipTest("Keine Website für Testfirma")
        events = self.env["event.event"].with_context(groundlift_skip_sync=True)
        stage = self.env["event.stage"].create({"name": "GL Sudhaus Test"})
        self.env["ir.config_parameter"].sudo().set_param(
            "groundlift_event_sync.announced_stage_aliases", "GL Sudhaus Test")
        now = fields.Datetime.now()+timedelta(days=430)
        start, end = foyer_site.day_bounds(now)
        values = {
            "name": "Sudhaus Test", "date_begin": start+timedelta(hours=18),
            "date_end": start+timedelta(hours=20), "date_tz": "Europe/Berlin",
            "website_id": website.id, "company_id": company.id,
            "stage_id": stage.id, "is_published": True,
        }
        if "groundlift_publish_on_external_site" in events._fields:
            values["groundlift_publish_on_external_site"] = True
        event = events.create(values)
        hidden = events.create(dict(values, name="Privat", is_published=False))
        tomorrow = events.create(dict(values, name="Morgen", date_begin=end, date_end=end+timedelta(hours=1)))
        poster = self.env["gl.graphics.poster"].create({"event_id": event.id})
        product = self._product()
        poster.save_drink_preset(False, "Sudhaus Heute Test", config(product.id))
        buf = BytesIO()
        Image.new("RGB", (1922, 1080)).save(buf, "JPEG")
        output = self.env["gl.graphics.output"].create({
            "poster_id": poster.id, "template_key": "sudhaus_main", "template_name": "Sudhaus Main",
            "filename": "test.jpg", "image": base64.b64encode(buf.getvalue()),
        })
        with patch.object(sudhaus, "public_cards", return_value=[]):
            data = sudhaus._programme(self.env, website, now)
            current = next(slide for slide in data["slides"] if slide["id"] == event.id)
            self.assertNotIn(hidden.id, [slide["id"] for slide in data["slides"]])
            self.assertNotIn(tomorrow.id, [slide["id"] for slide in data["slides"]])
            self.assertEqual(current["poster"], "/sudhausmain/bild/"+foyer._image_key(event, output))
            product.lst_price = 11
            changed = next(slide for slide in sudhaus._programme(self.env, website, now)["slides"] if slide["id"] == event.id)
            self.assertEqual(current["poster"], changed["poster"])
            self.assertNotEqual(current["menu"], changed["menu"])
            fallback = next(slide for slide in sudhaus._programme(self.env, website, now, True)["slides"] if slide["id"] == event.id)
            self.assertNotIn("poster", fallback)
            self.assertIn("price", fallback)
            self.assertEqual(fallback["menu"], changed["menu"])
