import json
import logging
import os
import posixpath
import re
from datetime import datetime, time, timedelta, timezone
from html import escape
from typing import Iterable
from urllib.parse import urljoin

import paramiko
from zoneinfo import ZoneInfo

from odoo import _, api, fields, models

from .ical_feed import DEFAULT_VENUE_ADDRESS, render_calendar

_logger = logging.getLogger(__name__)

_FINISHED_STAGE_ALIASES = (
    "beendet", "finished", "ended", "completed", "done", "geschlossen", "closed", "abgeschlossen",
)
_BILLING_STAGE_ALIASES = ("Abrechnung", "Billing", "Billed", "Invoicing")
_ANNOUNCED_STAGE_ALIASES = ("announced", "angekündigt", "angekuendigt")


class EventEvent(models.Model):
    _inherit = "event.event"

    groundlift_publish_on_external_site = fields.Boolean(
        string="Auf Groundlift-Website anzeigen",
        default=True,
        tracking=True,
        help="Wenn aktiv, wird die Veranstaltung bei Stufe 'Announced/Angekündigt' "
             "auf die externe public-events-Seite exportiert."
    )
    groundlift_public_image_url = fields.Char(
        string="Externes Eventbild",
        help="Absolute oder relative URL zum Eventbild für die externe Website. "
             "Wenn leer, versucht das Modul das Odoo-Coverbild zu verwenden."
    )
    groundlift_public_ticket_url = fields.Char(
        string="Externe Ticket-URL",
        help="Wenn leer, wird die Odoo-Event-URL bzw. Registrierungs-URL verwendet."
    )
    groundlift_public_category = fields.Char(
        string="Kategorie (Label)",
        default="Live Event",
        help="Textlabel auf der Eventkarte, z. B. 'Kino' oder 'Comedy'.",
    )
    groundlift_public_filter_category = fields.Selection(
        selection=[
            ("music", "Live Musik"),
            ("kabarett_comedy", "Kabarett | Comedy"),
            ("cinema", "Kino"),
            ("party", "Party"),
            ("lesung", "Lesung"),
            ("talk", "Talk"),
            ("Führung", "Führung"),
        ],
        string="Filterkategorie",
        default="music",
        required=True,
    )
    groundlift_public_venue = fields.Char(
        string="Venue-Text",
        default="GROUNDLIFT",
    )
    groundlift_export_sequence = fields.Integer(
        string="Export-Reihenfolge",
        default=10,
        help="Niedrigere Werte erscheinen weiter oben, danach nach Startdatum.",
    )

    # -------------------------------------------------------------------------
    # PUBLIC ACTION
    # -------------------------------------------------------------------------

    def action_groundlift_export_public_site(self):
        self.ensure_one()
        sync_model = self.env["event.event"].sudo()
        stage = sync_model._groundlift_odoo_stage()

        if not sync_model._groundlift_is_export_environment_allowed():
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Groundlift Export blockiert"),
                    "message": _(
                        "Dieser Odoo.sh-Build ist '%s'. Der Export auf die Live-Website "
                        "ist ausschließlich in Production erlaubt."
                    ) % (stage or _("unbekannt")),
                    "type": "warning",
                    "sticky": True,
                },
            }

        exported = sync_model.groundlift_export_public_site()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Groundlift Export"),
                "message": (
                    _("Der Export für die externe public-events-Seite wurde ausgeführt.")
                    if exported
                    else _("Der Export wurde nicht ausgeführt. Bitte Systemparameter und Odoo-Log prüfen.")
                ),
                "type": "success" if exported else "danger",
                "sticky": not exported,
            },
        }

    # -------------------------------------------------------------------------
    # CRUD HOOKS
    # -------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get("groundlift_skip_sync"):
            records._groundlift_apply_website_publication_state()
            if records.filtered(lambda event: event._groundlift_should_trigger_export()):
                self.env["event.event"].sudo().groundlift_export_public_site()
        return records

    def write(self, vals):
        if self.env.context.get("groundlift_skip_sync"):
            return super().write(vals)

        before = {
            event.id: {
                "stage": event._groundlift_stage_state(),
                "public_now": event._groundlift_should_be_public_now(),
            }
            for event in self
        }

        res = super().write(vals)

        tracked_fields = {
            "stage_id",
            "name",
            "date_begin",
            "date_end",
            "groundlift_publish_on_external_site",
            "groundlift_public_image_url",
            "groundlift_public_ticket_url",
            "groundlift_public_category",
            "groundlift_public_filter_category",
            "groundlift_public_venue",
            "address_id",
            "groundlift_export_sequence",
            "website_published",
            "website_url",
            "cover_properties",
            "active",
            "x_studio_event_kurzbeschreibung",
            "x_studio_website_header",
        }

        self._groundlift_apply_website_publication_state()

        needs_export = bool(tracked_fields.intersection(vals.keys()))
        if not needs_export:
            for event in self:
                after_state = {
                    "stage": event._groundlift_stage_state(),
                    "public_now": event._groundlift_should_be_public_now(),
                }
                if before.get(event.id) != after_state:
                    needs_export = True
                    break

        if needs_export:
            self.env["event.event"].sudo().groundlift_export_public_site()

        return res

    # -------------------------------------------------------------------------
    # CRON
    # -------------------------------------------------------------------------

    @api.autovacuum
    def _gc_mark_events_done(self):
        """Use the Groundlift workflow instead of Odoo's automatic End Stage.

        Odoo's standard autovacuum moves every expired event whose stage does
        not have pipe_end set to the first pipe_end stage. That can move a
        manually finished event back to Billing. Only the dedicated Groundlift
        cron below may advance events automatically. Manual action_set_done()
        and normal stage writes remain available.
        """
        return None

    @api.model
    def cron_groundlift_public_events(self):
        if not self._groundlift_sync_enabled():
            _logger.info("Groundlift Event Sync ist deaktiviert.")
            return

        announced_events = self.search([
            ("active", "=", True),
            ("groundlift_publish_on_external_site", "=", True),
            ("date_end", "!=", False),
        ])

        due_for_billing = announced_events.filtered(
            lambda event: event._groundlift_can_auto_bill()
        )
        if due_for_billing:
            # Do not overwrite a simultaneous manual stage change. Recheck
            # the eligibility of the rows after acquiring their write locks.
            due_for_billing = due_for_billing.try_lock_for_update(allow_referencing=True)
            due_for_billing.invalidate_recordset([
                "stage_id", "date_end", "active", "groundlift_publish_on_external_site",
            ])
            due_for_billing = due_for_billing.filtered(
                lambda event: event._groundlift_can_auto_bill()
            )

        billing_stage = self._groundlift_get_or_create_billing_stage() if due_for_billing else False
        if due_for_billing and billing_stage:
            due_for_billing.with_context(groundlift_skip_sync=True).write({
                "stage_id": billing_stage.id,
                "website_published": False,
            })
            _logger.info(
                "Groundlift Event Sync: %s Veranstaltung(en) nach Abrechnung verschoben.",
                len(due_for_billing),
            )

        self.groundlift_export_public_site()

    # -------------------------------------------------------------------------
    # EXPORT ORCHESTRATION
    # -------------------------------------------------------------------------

    @api.model
    def groundlift_export_public_site(self):
        if not self._groundlift_sync_enabled():
            _logger.info("Groundlift Event Sync Export übersprungen: deaktiviert.")
            return False

        # event.event.name is a translated field in Odoo. A manual export runs
        # in the current user's language, while an ir.cron may run in another
        # user's language. Always export in one explicitly configured language
        # so the five-minute cron cannot restore an older translation.
        export_lang = self._groundlift_export_language()
        export_model = self.with_context(lang=export_lang)

        params = export_model._groundlift_get_params()
        if not params["sftp_host"] or not params["sftp_username"] or not params["remote_snippet_path"]:
            _logger.warning("Groundlift Event Sync Export übersprungen: SFTP-Parameter unvollständig.")
            return False

        public_events = export_model._groundlift_collect_public_events()
        snippet_html = export_model._groundlift_render_snippet(public_events)
        payload_json = json.dumps(
            [event._groundlift_as_public_dict() for event in public_events],
            ensure_ascii=False,
            indent=2,
        )

        try:
            self._groundlift_sftp_upload(params["remote_snippet_path"], snippet_html.encode("utf-8"))
            if params["remote_json_path"]:
                self._groundlift_sftp_upload(params["remote_json_path"], payload_json.encode("utf-8"))
            # Same recordset and language as the website, no separate query or cron.
            ics_path = params["remote_ics_path"]
            if ics_path:
                if posixpath.normpath(ics_path) in {
                    posixpath.normpath(path) for path in (
                        params["remote_snippet_path"], params["remote_json_path"]
                    ) if path
                }:
                    raise ValueError("Groundlift Event Sync: ICS path collides with website export.")
                ics_payload = render_calendar(event._groundlift_as_calendar_dict() for event in public_events)
                self._groundlift_sftp_upload(ics_path, ics_payload)
            _logger.info(
                "Groundlift Event Sync: %s Event(s) exportiert (Sprache: %s).",
                len(public_events),
                export_lang,
            )
            return True
        except Exception:
            _logger.exception("Groundlift Event Sync: Export fehlgeschlagen.")
            return False

    @api.model
    def _groundlift_collect_public_events(self):
        records = self.search(
            [
                ("active", "=", True),
                ("groundlift_publish_on_external_site", "=", True),
            ],
            order="groundlift_export_sequence asc, date_begin asc, id asc",
        )
        return records.filtered(lambda event: event._groundlift_should_be_public_now())

    def _groundlift_should_trigger_export(self):
        self.ensure_one()
        return self.groundlift_publish_on_external_site or self._groundlift_is_announced_stage()

    def _groundlift_can_auto_bill(self):
        self.ensure_one()
        return (
            self.active
            and self.groundlift_publish_on_external_site
            and self._groundlift_is_announced_stage()
            and self._groundlift_is_due_for_billing()
        )

    def _groundlift_should_be_public_now(self):
        self.ensure_one()
        if not self.active or not self.groundlift_publish_on_external_site:
            return False
        if not self._groundlift_is_announced_stage():
            return False
        if self._groundlift_is_due_for_billing():
            return False
        return True

    def _groundlift_is_due_for_billing(self):
        self.ensure_one()
        if not self.date_end:
            return False
        now_local = self._groundlift_now_local()
        return now_local >= self._groundlift_removal_datetime_local()

    def _groundlift_removal_datetime_local(self):
        self.ensure_one()
        tz = self._groundlift_timezone()
        end_utc = self._groundlift_ensure_aware_utc(self.date_end)
        end_local = end_utc.astimezone(tz)
        removal_date = end_local.date() + timedelta(days=1)
        expire_hour = int(self.env["ir.config_parameter"].sudo().get_param("groundlift_event_sync.expire_hour", "6"))
        return datetime.combine(removal_date, time(expire_hour, 0, 0), tzinfo=tz)

    # -------------------------------------------------------------------------
    # STAGE HELPERS
    # -------------------------------------------------------------------------

    def _groundlift_stage_state(self):
        self.ensure_one()
        if self._groundlift_is_finished_stage():
            return "finished"
        if self._groundlift_is_billing_stage():
            return "billing"
        if self._groundlift_is_announced_stage():
            return "announced"
        if self._groundlift_is_booked_stage():
            return "booked"
        return "other"

    def _groundlift_is_booked_stage(self):
        self.ensure_one()
        return self._groundlift_stage_matches_aliases("groundlift_event_sync.booked_stage_aliases", ["booked", "gebucht"])

    def _groundlift_is_finished_stage(self):
        self.ensure_one()
        return self._groundlift_stage_matches_aliases(
            "groundlift_event_sync.finished_stage_aliases",
            _FINISHED_STAGE_ALIASES,
            keep_defaults=True,
        )

    def _groundlift_is_announced_stage(self):
        self.ensure_one()
        # Terminal/billing stages always win over an erroneous alias or translation.
        if self._groundlift_is_finished_stage() or self._groundlift_is_billing_stage():
            return False
        return self._groundlift_stage_matches_aliases(
            "groundlift_event_sync.announced_stage_aliases",
            _ANNOUNCED_STAGE_ALIASES,
        )

    def _groundlift_is_billing_stage(self):
        self.ensure_one()
        return not self._groundlift_is_finished_stage() and self._groundlift_stage_matches_aliases(
            "groundlift_event_sync.billing_stage_aliases",
            _BILLING_STAGE_ALIASES,
            keep_defaults=True,
        )

    @api.model
    def _groundlift_stage_alias_set(self, param_key, defaults, keep_defaults=False):
        configured = self.env["ir.config_parameter"].sudo().get_param(param_key) or ""
        parts = [part.strip() for part in configured.split("|") if part.strip()]
        if not parts or keep_defaults:
            parts.extend(defaults)
        return {self._groundlift_normalize_text(part) for part in parts}

    @api.model
    def _groundlift_stage_names(self, stage):
        if not stage:
            return set()
        # Recognize a protective name in any installed translation or the
        # source name, independent of the cron user's language.
        languages = [None] + [code for code, _name in self.env["res.lang"].sudo().get_installed()]
        return {
            self._groundlift_normalize_text(stage.with_context(lang=lang).name)
            for lang in languages
        }

    def _groundlift_stage_matches_aliases(self, param_key, defaults, keep_defaults=False):
        self.ensure_one()
        aliases = self._groundlift_stage_alias_set(param_key, defaults, keep_defaults=keep_defaults)
        return bool(self._groundlift_stage_names(self.stage_id) & aliases)

    @api.model
    def _groundlift_get_or_create_billing_stage(self):
        stage_model = self.env["event.stage"].sudo()
        finished_aliases = self._groundlift_stage_alias_set(
            "groundlift_event_sync.finished_stage_aliases",
            _FINISHED_STAGE_ALIASES,
            keep_defaults=True,
        )
        announced_aliases = {self._groundlift_normalize_text(alias) for alias in _ANNOUNCED_STAGE_ALIASES}
        configured = self.env["ir.config_parameter"].sudo().get_param(
            "groundlift_event_sync.billing_stage_aliases", "Abrechnung|Billing",
        )
        alias_candidates = [alias.strip() for alias in configured.split("|") if alias.strip()]
        alias_candidates = list(dict.fromkeys(alias_candidates + list(_BILLING_STAGE_ALIASES)))
        safe_aliases = [alias for alias in alias_candidates if self._groundlift_normalize_text(alias) not in finished_aliases]
        standard_billing_aliases = {self._groundlift_normalize_text(alias) for alias in _BILLING_STAGE_ALIASES}
        all_stages = stage_model.search([])
        # Prefer configured aliases, but never choose a final stage. Standard
        # billing names take precedence if an announced alias overlaps.
        stage_names = [(stage, self._groundlift_stage_names(stage)) for stage in all_stages]
        for alias in safe_aliases:
            normalized_alias = self._groundlift_normalize_text(alias)
            if normalized_alias in announced_aliases and normalized_alias not in standard_billing_aliases:
                continue
            for stage, names in stage_names:
                if (
                    normalized_alias in names
                    and not names & finished_aliases
                    and (not names & announced_aliases or names & standard_billing_aliases)
                ):
                    return stage

        # Avoid creating duplicate or ambiguous stages when configuration is invalid.
        for alias in safe_aliases:
            normalized_alias = self._groundlift_normalize_text(alias)
            if normalized_alias in announced_aliases or any(normalized_alias in names for _, names in stage_names):
                continue
            max_sequence = max(all_stages.mapped("sequence") or [0])
            return stage_model.create({"name": alias, "sequence": max_sequence + 10})

        _logger.warning("Groundlift Event Sync: keine eindeutige Abrechnungsphase gefunden; Phasenwechsel übersprungen.")
        return stage_model.browse()

    def _groundlift_apply_website_publication_state(self):
        if "website_published" not in self._fields:
            return

        to_publish = self.filtered(lambda event: event._groundlift_should_be_public_now() and not event.website_published)
        to_unpublish = self.filtered(lambda event: not event._groundlift_should_be_public_now() and event.website_published)

        if to_publish:
            to_publish.with_context(groundlift_skip_sync=True).write({"website_published": True})
        if to_unpublish:
            to_unpublish.with_context(groundlift_skip_sync=True).write({"website_published": False})

    # -------------------------------------------------------------------------
    # PUBLIC PAYLOAD + HTML RENDERING
    # -------------------------------------------------------------------------

    def _groundlift_calendar_location(self):
        """Use a complete explicit event address, otherwise the public venue address."""
        self.ensure_one()
        venue = (self.groundlift_public_venue or "GROUNDLIFT").strip() or "GROUNDLIFT"
        address = self.address_id
        # Odoo may use the company's registered office as the default event
        # address. Do not send attendees to the office instead of the venue.
        company_address = self.company_id.partner_id
        if address and address != company_address and address.street and address.city and address.zip:
            street = " ".join(part for part in (address.street, address.street2) if part)
            city = " ".join(part for part in (address.zip, address.city) if part)
            parts = [venue, street, city, address.country_id.name]
            return ", ".join(dict.fromkeys(part for part in parts if part))
        default_address = self.env["ir.config_parameter"].sudo().get_param(
            "groundlift_event_sync.calendar_default_address", DEFAULT_VENUE_ADDRESS
        ) or DEFAULT_VENUE_ADDRESS
        return ", ".join((venue, default_address))

    def _groundlift_as_calendar_dict(self):
        self.ensure_one()
        return {
            "id": self.id,
            "title": self.name or "GROUNDLIFT Veranstaltung",
            "start": self._groundlift_ensure_aware_utc(self.date_begin),
            "end": self._groundlift_ensure_aware_utc(self.date_end) if self.date_end else None,
            "modified": self._groundlift_ensure_aware_utc(self.write_date or self.create_date or self.date_begin),
            "location": self._groundlift_calendar_location(),
            "description": self._groundlift_public_short_description(),
            "url": self._groundlift_public_link(),
        }

    def _groundlift_as_public_dict(self):
        self.ensure_one()
        start_local = self._groundlift_ensure_aware_utc(self.date_begin).astimezone(self._groundlift_timezone())
        return {
            "title": self.name or "",
            "short_description": self._groundlift_public_short_description(),
            "date": start_local.strftime("%Y-%m-%d %H:%M:%S"),
            "price": "Infos & Tickets",
            "image": self._groundlift_public_image(),
            "link": self._groundlift_public_link(),
            "category": self.groundlift_public_category or "Live Event",
            "filter_category": self.groundlift_public_filter_category or "music",
            "venue": self.groundlift_public_venue or "GROUNDLIFT",
            "source": "Odoo SH 19",
        }

    @api.model
    def _groundlift_render_snippet(self, events: Iterable["EventEvent"]):
        events = list(events)
        if not events:
            return '<p style="grid-column: 1/-1; text-align:center;">Derzeit keine Events gefunden.</p>\n'

        html_parts = []
        months = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]

        for event in events:
            start_local = self._groundlift_ensure_aware_utc(event.date_begin).astimezone(self._groundlift_timezone())
            day = f"{start_local.day:02d}"
            month = months[start_local.month - 1]
            time_label = start_local.strftime("%H:%M")
            start_iso = start_local.isoformat()
            title = escape(event.name or "")
            short_description = escape(event._groundlift_public_short_description())
            image = escape(event._groundlift_public_image())
            ticket_url = escape(event._groundlift_public_link())
            category = escape(event.groundlift_public_category or "Live Event")
            venue = escape(event.groundlift_public_venue or "GROUNDLIFT")
            filter_category = escape(event.groundlift_public_filter_category or "music")

            description_meta = f'    <meta itemprop="description" content="{short_description}">\n' if short_description else ""
            short_description_html = (
                f'        <div class="event-short-description" itemprop="description">{short_description}</div>\n'
                if short_description else ""
            )

            html_parts.append(f"""
<article class="event-card-new" data-category="{filter_category}" itemscope itemtype="https://schema.org/Event">
    <meta itemprop="name" content="{title}">
    <meta itemprop="startDate" content="{escape(start_iso)}">
    <meta itemprop="eventAttendanceMode" content="https://schema.org/OfflineEventAttendanceMode">
    <meta itemprop="eventStatus" content="https://schema.org/EventScheduled">
    <meta itemprop="url" content="{ticket_url}">
{description_meta}    <div itemprop="location" itemscope itemtype="https://schema.org/Place">
        <meta itemprop="name" content="{venue}">
    </div>
    <div itemprop="offers" itemscope itemtype="https://schema.org/Offer">
        <meta itemprop="url" content="{ticket_url}">
        <meta itemprop="availability" content="https://schema.org/InStock">
    </div>

    <div class="event-img-wrapper">
        <img src="{image}" alt="{title}" itemprop="image">
        <div class="img-gradient-overlay"></div>
        <div class="event-cat-tag">{category}</div>
        <div class="event-date-badge">
            <span class="badge-day">{day}</span>
            <span class="badge-month">{month}</span>
        </div>
    </div>
    <div class="event-details">
        <div class="event-meta">
            <div class="meta-row">
                <span class="meta-icon">- </span> Beginn: {time_label} Uhr
            </div>
        </div>
{short_description_html}        <h3 itemprop="name">{title}</h3>
        <a href="{ticket_url}" target="_blank" rel="noopener" class="btn-ticket">Infos & Tickets</a>
    </div>
</article>""".strip())

        return "\n\n".join(html_parts) + "\n"

    # -------------------------------------------------------------------------
    # URL / IMAGE HELPERS
    # -------------------------------------------------------------------------

    def _groundlift_public_short_description(self):
        self.ensure_one()
        field_name = "x_studio_event_kurzbeschreibung"
        if field_name not in self._fields:
            return ""
        value = getattr(self, field_name, False)
        if not value:
            return ""
            
        # NEU: HTML-Tags entfernen, sodass nur reiner Text exportiert wird
        text_value = str(value)
        clean_text = re.sub(r'<[^>]+>', '', text_value)
        
        return clean_text.strip()

    def _groundlift_public_link(self):
        self.ensure_one()
        candidates = [
            self.groundlift_public_ticket_url,
            getattr(self, "event_register_url", False),
            self.website_url,
            getattr(self, "event_url", False),
        ]
        for candidate in candidates:
            resolved = self._groundlift_resolve_url(candidate)
            if resolved:
                return resolved
        return self.get_base_url()

    def _groundlift_public_image(self):
        self.ensure_one()
        explicit_image = self._groundlift_resolve_url(self.groundlift_public_image_url)
        if explicit_image:
            return explicit_image

        # NEU: Prüfen, ob das Studio-Feld existiert und ein Bild enthält
        if "x_studio_website_header" in self._fields and getattr(self, "x_studio_website_header", False):
            return f"{self.get_base_url()}/web/image/event.event/{self.id}/x_studio_website_header"

        
        cover_properties = getattr(self, "cover_properties", False)
        if cover_properties:
            try:
                cover_payload = json.loads(cover_properties)
                bg = cover_payload.get("background-image") or cover_payload.get("background_image")
                if bg:
                    match = re.search(r"url\((['\"]?)(.*?)\1\)", bg)
                    if match:
                        image_url = self._groundlift_resolve_url(match.group(2))
                        if image_url:
                            return image_url
            except Exception:
                _logger.debug("Groundlift Event Sync: cover_properties konnten nicht gelesen werden.", exc_info=True)

        if hasattr(self, "image_1920") and self.image_1920:
            return f"{self.get_base_url()}/web/image/event.event/{self.id}/image_1920"

        return f"{self.get_base_url()}/web/image/website/1/logo"

    def _groundlift_resolve_url(self, value):
        if not value:
            return False
        value = value.strip()
        if not value:
            return False
        if value.startswith(("http://", "https://")):
            return value
        return urljoin(self.get_base_url(), value)

    # -------------------------------------------------------------------------
    # SFTP
    # -------------------------------------------------------------------------

    @api.model
    def _groundlift_sftp_upload(self, remote_path, content_bytes):
        params = self._groundlift_get_params()
        transport = paramiko.Transport((params["sftp_host"], params["sftp_port"]))
        try:
            transport.connect(
                username=params["sftp_username"],
                password=params["sftp_password"],
            )
            sftp = paramiko.SFTPClient.from_transport(transport)
            self._groundlift_ensure_remote_dirs(sftp, remote_path)
            tmp_path = f"{remote_path}.tmp"
            with sftp.file(tmp_path, "wb") as handle:
                handle.write(content_bytes)
            try:
                sftp.remove(remote_path)
            except FileNotFoundError:
                pass
            sftp.rename(tmp_path, remote_path)
            sftp.close()
        finally:
            transport.close()

    @api.model
    def _groundlift_ensure_remote_dirs(self, sftp, remote_path):
        directory = posixpath.dirname(remote_path)
        if not directory or directory == "/":
            return

        current = ""
        for part in directory.split("/"):
            if not part:
                continue
            current = f"{current}/{part}"
            try:
                sftp.stat(current)
            except FileNotFoundError:
                sftp.mkdir(current)

    # -------------------------------------------------------------------------
    # PARAMS / TIME
    # -------------------------------------------------------------------------

    @api.model
    def _groundlift_odoo_stage(self):
        """Return Odoo.sh stage: production, staging, dev or an empty string."""
        return (os.environ.get("ODOO_STAGE") or "").strip().lower()

    @api.model
    def _groundlift_is_export_environment_allowed(self):
        """Prevent copied staging/dev databases from overwriting the live Hetzner files."""
        stage = self._groundlift_odoo_stage()
        allow_non_production = self.env["ir.config_parameter"].sudo().get_param(
            "groundlift_event_sync.allow_non_production",
            "False",
        )
        allow_non_production = str(allow_non_production).lower() in {"1", "true", "yes", "on"}

        # Outside Odoo.sh ODOO_STAGE may be absent. In that case the explicit
        # enabled parameter remains authoritative for backwards compatibility.
        return not stage or stage == "production" or allow_non_production

    @api.model
    def _groundlift_sync_enabled(self):
        value = self.env["ir.config_parameter"].sudo().get_param("groundlift_event_sync.enabled", "False")
        enabled = str(value).lower() in {"1", "true", "yes", "on"}
        if not enabled:
            return False

        if not self._groundlift_is_export_environment_allowed():
            _logger.warning(
                "Groundlift Event Sync blockiert: ODOO_STAGE=%s, Datenbank=%s. "
                "Live-Export ist nur in Production erlaubt.",
                self._groundlift_odoo_stage() or "unknown",
                self.env.cr.dbname,
            )
            return False
        return True

    @api.model
    def _groundlift_export_language(self):
        """Return the fixed language used for every public website export."""
        value = self.env["ir.config_parameter"].sudo().get_param(
            "groundlift_event_sync.export_lang",
            "de_DE",
        )
        return (value or "de_DE").strip() or "de_DE"

    @api.model
    def _groundlift_get_params(self):
        icp = self.env["ir.config_parameter"].sudo()
        json_path = icp.get_param(
            "groundlift_event_sync.remote_json_path", "/public_html/events-cache.json"
        )
        snippet_path = icp.get_param(
            "groundlift_event_sync.remote_snippet_path", "/public_html/includes/events-public-snippet.html"
        )
        # Derive the production target from the existing destination.
        # Never upload the ICS feed from a known staging/development build.
        ics_path = (icp.get_param("groundlift_event_sync.remote_ics_path", "") or "").strip()
        if self._groundlift_odoo_stage() not in ("", "production"):
            # Even an opted-in staging export must not inherit the live ICS
            # destination from a copied production database by accident.
            ics_path = ""
        elif not ics_path:
            if json_path:
                basename = posixpath.basename(json_path)
                name = "events.ics" if basename == "events-cache.json" else posixpath.splitext(basename)[0] + ".ics"
                ics_path = posixpath.join(posixpath.dirname(json_path), name)
            else:
                ics_path = posixpath.join(posixpath.dirname(snippet_path), "..", "events.ics")
                ics_path = posixpath.normpath(ics_path)
        return {
            "sftp_host": icp.get_param("groundlift_event_sync.sftp_host", ""),
            "sftp_port": int(icp.get_param("groundlift_event_sync.sftp_port", "22")),
            "sftp_username": icp.get_param("groundlift_event_sync.sftp_username", ""),
            "sftp_password": icp.get_param("groundlift_event_sync.sftp_password", ""),
            "remote_snippet_path": snippet_path,
            "remote_json_path": json_path,
            "remote_ics_path": ics_path,
        }

    @api.model
    def _groundlift_timezone(self):
        tz_name = self.env["ir.config_parameter"].sudo().get_param(
            "groundlift_event_sync.timezone",
            "Europe/Berlin",
        )
        return ZoneInfo(tz_name)

    @api.model
    def _groundlift_now_local(self):
        return datetime.now(timezone.utc).astimezone(self._groundlift_timezone())

    @api.model
    def _groundlift_ensure_aware_utc(self, value):
        if isinstance(value, str):
            value = fields.Datetime.from_string(value)
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @api.model
    def _groundlift_normalize_text(self, text):
        text = (text or "").strip().lower()
        replacements = {
            "ä": "ae",
            "ö": "oe",
            "ü": "ue",
            "ß": "ss",
        }
        for source, target in replacements.items():
            text = text.replace(source, target)
        return re.sub(r"\s+", " ", text)
