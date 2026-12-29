from odoo import models, _
from odoo.exceptions import ValidationError


class SudhausPoster(models.Model):
    _inherit = "gl.graphics.poster"

    def _drink_context(self, operation="read"):
        self.ensure_one()
        self.check_access(operation)
        event = self.event_id
        event.check_access("read")
        company = self.company_id
        if company not in self.env.companies or (event.company_id and event.company_id != company):
            raise ValidationError(_("Das Unternehmen der Grafik passt nicht zur Veranstaltung."))
        profiles = self.env["gl.drink.card.profile"].with_company(company)
        return profiles, company, event

    def get_drink_card_data(self):
        profiles, company, event = self._drink_context()
        return profiles._editor_payload(company, event)

    def get_drink_preset(self, profile_id):
        profiles, company, _event = self._drink_context()
        profile = profiles.search([("id", "=", profile_id), ("company_id", "=", company.id)], limit=1)
        if not profile:
            raise ValidationError(_("Dieses Getränke-Preset ist nicht verfügbar."))
        config, info, _card, _revision, missing = profiles._resolved_card(company, profile)
        return {"id": profile.id, "name": profile.name, "config": config,
                "products": list(info.values()), "missing": missing}

    def search_drink_products(self, query=""):
        profiles, company, _event = self._drink_context()
        query = str(query or "").strip()[:100]
        if len(query) < 2:
            return []
        model = self.env["product.product"].with_company(company).with_context(lang="de_DE", display_default_code=False)
        domain = profiles._product_domain(company)
        matches = model.name_search(query, domain, "ilike", 35)
        # Reuse the same company-aware calculation as the raster generator.
        from .drink_card_profile import _gross_price, _format_price
        return [{"id": p.id, "name": p.display_name,
                 "price": _format_price(*_gross_price(p, company)), "code": p.default_code or ""}
                for p in profiles._products(company, [ident for ident, _name in matches])]

    def _assign_drink_profile(self, event, profile):
        # A user authorized to edit this poster can choose its event's graphic
        # preset. The delegated write is limited to this graphic-only field.
        event.sudo().write({"gl_sudhaus_drink_profile_id": profile.id})
        self.write({"drink_card_profile_id": profile.id})

    def apply_drink_preset(self, profile_id):
        profiles, company, event = self._drink_context("write")
        profile = profiles.search([("id", "=", profile_id), ("company_id", "=", company.id)], limit=1)
        if not profile:
            raise ValidationError(_("Dieses Getränke-Preset ist nicht verfügbar."))
        self._assign_drink_profile(event, profile)
        return profiles._editor_payload(company, event)

    def save_drink_preset(self, profile_id, name, config):
        profiles, company, event = self._drink_context("write")
        name = (name or "").strip() if isinstance(name, str) else ""
        if not name or len(name) > 80:
            raise ValidationError(_("Bitte einen Preset-Namen mit maximal 80 Zeichen eingeben."))
        config = profiles._validate_for_company(config, company)
        profile = profiles.search([("id", "=", profile_id), ("company_id", "=", company.id)], limit=1) if profile_id else profiles.browse()
        if profile_id and not profile:
            raise ValidationError(_("Dieses Getränke-Preset ist nicht verfügbar."))
        if profile and profile.name == "Konzert" and name != "Konzert":
            raise ValidationError(_("Das Standard-Preset Konzert behält seinen Namen. Nutze 'Als neues Preset speichern' für eine Kopie."))
        duplicate = profiles.with_context(active_test=False).search([
            ("company_id", "=", company.id), ("name", "=ilike", name), ("id", "!=", profile.id or 0),
        ], limit=1)
        if duplicate:
            raise ValidationError(_("Ein Preset mit diesem Namen existiert bereits."))
        vals = {"name": name, "config_json": config}
        if profile:
            profile.write(vals)
        else:
            profile = profiles.create({**vals, "company_id": company.id})
        self._assign_drink_profile(event, profile)
        return profiles._editor_payload(company, event)
