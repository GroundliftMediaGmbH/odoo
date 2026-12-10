import base64
import json
from datetime import date, datetime

from odoo.tests.common import TransactionCase


class TestGraphicsPoster(TransactionCase):
    def test_split_event_name(self):
        poster_model = self.env["gl.graphics.poster"]
        title, subtitle = poster_model._split_event_name(
            "Mensch, Otto! - Zu Gast: Vanessa Eden"
        )
        self.assertEqual(title, "Mensch, Otto!")
        self.assertEqual(subtitle, "Zu Gast: Vanessa Eden")

    def test_filename_component_transliterates_umlauts(self):
        value = self.env["gl.graphics.poster"]._filename_component(
            "Kaulis Ü-40 Disco"
        )
        self.assertEqual(value, "Kaulis_ue_40_Disco")

    def test_output_filename_contains_dates_name_and_format(self):
        template = self.env["gl.graphics.template"].create(
            {"name": "Kino Test", "output_suffix": "Kino"}
        )
        event = self.env["event.event"].create(
            {
                "name": "Kaulis Ü-40 Disco - Tanz in den Mai",
                "date_begin": datetime(2026, 4, 30, 18, 0, 0),
                "date_end": datetime(2026, 4, 30, 21, 0, 0),
                "date_tz": "Europe/Berlin",
            }
        )
        filename = self.env["gl.graphics.poster"]._build_output_filename(
            event=event,
            format_suffix=template.output_suffix,
            base_name="Kaulis Ü-40 Disco",
            creation_date=date(2026, 6, 17),
        )
        self.assertEqual(
            filename,
            "20260617-20260430 Kaulis_ue_40_Disco_Kino.jpg",
        )


    def test_graphics_button_reuses_latest_active_poster(self):
        event = self.env["event.event"].create(
            {
                "name": "Grafik Wiederverwenden",
                "date_begin": datetime(2026, 9, 21, 17, 0, 0),
                "date_end": datetime(2026, 9, 21, 20, 0, 0),
                "date_tz": "Europe/Berlin",
            }
        )
        poster = self.env["gl.graphics.poster"].create({"event_id": event.id})
        action = event.action_create_graphics_poster()
        self.assertEqual(action["params"]["poster_id"], poster.id)
        self.assertEqual(
            self.env["gl.graphics.poster"].search_count([("event_id", "=", event.id)]),
            1,
        )

    def test_qr_generation_returns_png(self):
        value = self.env["gl.graphics.poster"].generate_qr_base64(
            "https://groundlift.de/event/test"
        )
        raw = base64.b64decode(value)
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_format_standard_is_frozen_at_creation(self):
        model = self.env["gl.graphics.poster"]
        params = self.env["ir.config_parameter"].sudo()
        key = "groundlift_graphics.template_defaults.kino"
        image = {"offsetX": 123, "offsetY": -45, "scale": 1.4, "rotation": 12}
        params.set_param(key, json.dumps({"image": image, "imageCustom": False, "textStyles": {"event_title": {"dx": 77, "size": 50}}}))
        event = self.env["event.event"].create({"name": "Layout Snapshot", "date_begin": datetime(2026, 12, 8, 18), "date_end": datetime(2026, 12, 8, 22)})
        first = model.create({"event_id": event.id})
        self.assertEqual(first.editor_state["globalImage"], image)
        self.assertEqual(first.editor_state["variants"]["kino"]["textStyles"]["event_title"]["dx"], 77)
        params.set_param(key, json.dumps({"image": image, "imageCustom": False, "textStyles": {"event_title": {"dx": 0, "size": 0}}}))
        second = model.create({"event_id": event.id})
        self.assertEqual(first.editor_state["variants"]["kino"]["textStyles"]["event_title"]["dx"], 77)
        self.assertEqual(second.editor_state["variants"]["kino"]["textStyles"]["event_title"]["dx"], 0)
        first.save_editor_data({"ticket_price_text": "", "admission_time_text": ""})
        self.assertFalse(first.ticket_price_text)
        self.assertFalse(first.admission_time_text)

    def test_lowest_ticket_price_uses_price_incl(self):
        company = self.env.company
        tax = self.env["account.tax"].create({"name": "Grafik Test 19%", "amount": 19, "amount_type": "percent", "type_tax_use": "sale", "price_include_override": "tax_excluded", "company_id": company.id})
        product = self.env["product.product"].create({"name": "Grafik Ticket", "type": "service", "lst_price": 30, "taxes_id": [(6, 0, tax.ids)]})
        event = self.env["event.event"].create({"name": "Brutto Test", "date_begin": datetime(2026, 12, 8, 18), "date_end": datetime(2026, 12, 8, 22), "company_id": company.id})
        ticket_model = self.env["event.event.ticket"]
        ticket_model.create({"name": "Bezahlt", "event_id": event.id, "product_id": product.id, "price": 30})
        ticket_model.create({"name": "Gratis", "event_id": event.id, "product_id": product.id, "price": 0})
        expected = f"35,70 {company.currency_id.name}"
        self.assertEqual(self.env["gl.graphics.poster"]._lowest_positive_ticket_price_text(event), expected)
