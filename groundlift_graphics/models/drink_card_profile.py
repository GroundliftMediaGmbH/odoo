import base64
import hashlib
import json
import re
import unicodedata

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .drink_layout import concert_config, normalize_config, render_card, rows, VERSION


def _match_key(value):
    return "".join(c for c in unicodedata.normalize("NFKC", value or "").casefold() if c.isalnum())


def _gross_price(product, company):
    # lst_price includes any variant surcharge. Respect price-included taxes.
    # Use the regular unit price and the company's tax inclusion settings.
    # A caller's pricelist, UoM or force_price_include context must not alter it.
    product = product.sudo().with_context({}, allowed_company_ids=[company.id]).with_company(company)
    currency = product.currency_id or company.currency_id
    taxes = product.taxes_id.filtered(lambda tax: tax.company_id == company)
    value = taxes.with_company(company).compute_all(
        product.lst_price, currency, 1.0, product=product,
    )["total_included"]
    return currency.round(value), currency


def _format_price(value, currency):
    return f"{value:.2f}".replace(".", ",") + " " + ("€" if currency.name == "EUR" else currency.name)


class DrinkCardProfile(models.Model):
    _name = 'gl.drink.card.profile'
    _description = 'Getränkekarten-Profil'
    _order = 'name, id'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, index=True)
    config_json = fields.Json(default=dict)

    @api.model
    def _product_domain(self, company):
        return [("active", "=", True), ("sale_ok", "=", True),
                ("company_id", "in", [False, company.id])]

    @api.model
    def _products(self, company, ids=None):
        domain = self._product_domain(company)
        if ids is not None:
            domain.append(("id", "in", list(ids)))
        return self.env["product.product"].with_company(company).with_context(
            lang="de_DE", display_default_code=False,
        ).search(domain, order="name, id")

    @api.model
    def _seed_config(self, company):
        config = concert_config()
        index = {}
        for product in self._products(company):
            for name in {product.name, product.display_name}:
                index.setdefault(_match_key(name), set()).add(product.id)
        for row in rows(config):
            if row["kind"] != "product":
                continue
            keys = {row["label"], (row["label"] + " " + row["details"]).strip(), *row["aliases"]}
            candidates = set().union(*(index.get(_match_key(key), set()) for key in keys))
            if len(candidates) == 1:
                row["product_id"] = candidates.pop()
        return normalize_config(config)

    @api.model
    def _default_profile(self, company):
        return self.with_company(company).search([
            ("company_id", "=", company.id), ("name", "=", "Konzert"),
        ], limit=1)

    @api.model
    def _ensure_concert_profiles(self):
        # Called by module data on installation/upgrade. Never overwrite an
        # already configured menu. Unmatched reference rows stay editable.
        for company in self.env["res.company"].sudo().search([]):
            profiles = self.sudo().with_company(company)
            if not profiles.with_context(active_test=False)._default_profile(company):
                profiles.create({
                    "company_id": company.id, "name": "Konzert",
                    "config_json": profiles._seed_config(company),
                })

    def _usable_config(self, company):
        self.ensure_one()
        try:
            return normalize_config(self.config_json)
        except ValueError:
            # Earlier versions contained the JSON field but no menu editor.
            return self._seed_config(company) if self.name == "Konzert" else normalize_config({"columns": [[], []]})

    @api.model
    def _profile_for_event(self, event, company):
        assigned = event.gl_sudhaus_drink_profile_id.id if event else False
        if assigned:
            profile = self.with_company(company).search([
                ("id", "=", assigned), ("company_id", "=", company.id), ("active", "=", True),
            ], limit=1)
            if profile:
                return profile
        return self._default_profile(company)

    @api.model
    def _resolved_card(self, company, profile):
        config = profile._usable_config(company) if profile else self._seed_config(company)
        ids = {row["product_id"] for row in rows(config) if row["kind"] == "product" and row["product_id"]}
        products = {p.id: p for p in self._products(company, ids)}
        info = {}
        for product in products.values():
            amount, currency = _gross_price(product, company)
            info[product.id] = {"id": product.id, "name": product.display_name,
                                "price": _format_price(amount, currency), "code": product.default_code or ""}
        missing = 0
        columns = []
        for column in config["columns"]:
            public_groups = []
            for group in column:
                visible = []
                pending_section = None
                for row in group["rows"]:
                    if row["kind"] == "section":
                        pending_section = {"kind": "section", "label": row["label"],
                                           "details": row["details"], "gap": row["gap"]}
                        continue
                    product = info.get(row["product_id"])
                    if not product:
                        missing += 1
                        continue
                    if pending_section:
                        visible.append(pending_section)
                        pending_section = None
                    visible.append({"kind": "product", "label": row["label"] or product["name"],
                                    "details": row["details"], "gap": row["gap"], "price": product["price"]})
                if visible:
                    public_groups.append({"name": group["name"], "rows": visible})
            columns.append(public_groups)
        card = {"columns": columns, "footer": config["footer"]}
        # This version also changes when a linked product price/tax/name changes.
        revision = hashlib.sha256((VERSION + json.dumps(card, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:20]
        return config, info, card, revision, missing

    @api.model
    def _editor_payload(self, company, event, include_image=True):
        profile = self._profile_for_event(event, company)
        config, products, card, revision, missing = self._resolved_card(company, profile)
        profiles = self.with_company(company).search([("company_id", "=", company.id)])
        payload = {
            "selected": profile.id or False, "name": profile.name if profile else "Konzert",
            "profiles": [{"id": record.id, "name": record.name} for record in profiles],
            "config": config, "products": list(products.values()),
            "revision": revision, "missing": missing,
        }
        if include_image:
            payload["image"] = base64.b64encode(render_card(card)).decode("ascii")
        return payload

    @api.model
    def _validate_for_company(self, config, company):
        try:
            config = normalize_config(config)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        ids = {r["product_id"] for r in rows(config) if r["kind"] == "product" and r["product_id"]}
        if not ids.issubset(set(self._products(company, ids).ids)):
            raise ValidationError(_("Ein Produkt ist nicht mehr aktiv, verkaufbar oder gehört zu einem anderen Unternehmen. Bitte die Zuordnung prüfen."))
        return config
