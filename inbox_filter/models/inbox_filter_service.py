# -*- coding: utf-8 -*-
import json
import logging
import math
import re
import urllib.error
import urllib.request
from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError

from .inbox_filter_prompt import (
    ACTION_REQUIRED_CATEGORY_CODES,
    ARCHIVE_CATEGORY_CODES,
    CATEGORY_CODES,
    CATEGORY_SELECTION_ITEMS,
)

_logger = logging.getLogger(__name__)

CATEGORY_LABELS = dict(CATEGORY_SELECTION_ITEMS)


class InboxFilterRateLimitError(UserError):
    """Interne, transiente Ausnahme: Verarbeitung später fortsetzen, nicht als dauerhaften Fehler behandeln."""

    inbox_filter_rate_limit = True

    def __init__(self, message, retry_seconds=5):
        super().__init__(message)
        self.retry_seconds = max(1, int(math.ceil(float(retry_seconds or 5))))


class InboxFilterService(models.AbstractModel):
    _name = "inbox.filter.service"
    _description = "Inbox Filter Service"

    # ---------------------------------------------------------------------
    # Public entry points
    # ---------------------------------------------------------------------
    @api.model
    def run_sort_new_leads_action(self):
        stats = self.run_sort_new_leads()
        message = self._format_stats_message(stats)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Inbox Filter"),
                "message": message,
                "type": "warning" if stats.get("error") or stats.get("action_required") or stats.get("rate_limited") else "success",
                "sticky": bool(stats.get("action_required") or stats.get("rate_limited")),
            },
        }

    @api.model
    def run_sort_new_leads(self, limit=None):
        self._ensure_api_key()
        new_stage = self._find_stage(["Neu", "New"])
        if not new_stage:
            raise UserError(_("Die CRM-Phase 'Neu' wurde nicht gefunden."))

        if limit is None:
            limit = self._get_int_param("inbox_filter.limit", 50)
        domain = [("stage_id", "=", new_stage.id), ("active", "=", True), ("inbox_filter_moved_out", "=", False)]
        leads = self.env["crm.lead"].search(domain, order="create_date asc", limit=limit or None)

        stats = self._empty_stats()
        for lead in leads:
            stats["processed"] += 1
            try:
                decision = self.classify_lead(lead)
                category = decision.get("category") or "review"
                if category not in CATEGORY_CODES:
                    category = "review"
                    decision["category"] = "review"
                history = self.env["inbox.filter.history"].create_from_lead(lead, decision)
                self.apply_decision(lead, history, decision)
                stats[category] += 1
                if category in ACTION_REQUIRED_CATEGORY_CODES:
                    stats["action_required"] += 1
            except InboxFilterRateLimitError as exc:
                # Nicht alle folgenden Leads als Fehler markieren, wenn lediglich das zeitliche API-Budget
                # gerade erschöpft ist. Der nächste Sortierlauf kann nach dem Reset sauber fortsetzen.
                stats["processed"] = max(0, stats["processed"] - 1)
                stats["rate_limited"] = True
                stats["retry_seconds"] = exc.retry_seconds
                _logger.info("Inbox Filter sort run paused by rate limiter for ~%ss", exc.retry_seconds)
                break
            except Exception as exc:  # noqa: BLE001 - in Odoo soll ein Lead den Gesamtlauf nicht abbrechen
                _logger.exception("Inbox Filter failed for lead %s", lead.id)
                stats["error"] += 1
                try:
                    self.env["inbox.filter.history"].sudo().create_error_from_lead(lead, exc)
                except Exception:  # noqa: BLE001
                    _logger.exception("Inbox Filter could not create error history for lead %s", lead.id)
        return stats

    @api.model
    def auto_sort_lead(self, lead):
        """Sort a single lead automatically when it enters the CRM stage Neu.

        This method is deliberately non-blocking: API or mapping errors are logged
        and, where possible, written to the Inbox Filter history, but they must not
        prevent Odoo from creating the CRM lead.
        """
        if self.env.context.get("inbox_filter_skip_auto"):
            return False
        if not self._is_auto_sort_enabled():
            return False
        if not self._get_param("inbox_filter.openai_api_key"):
            _logger.info("Inbox Filter automatic sorting skipped: no OpenAI API token configured.")
            return False

        lead = lead.with_context(inbox_filter_skip_auto=True)
        new_stage = self._find_stage(["Neu", "New"])
        if not new_stage:
            _logger.warning("Inbox Filter automatic sorting skipped: CRM stage Neu/New not found.")
            return False
        if not lead.exists() or not self._record_value(lead, "active", True) or lead.stage_id.id != new_stage.id or lead.inbox_filter_moved_out:
            return False

        try:
            decision = self.classify_lead(lead)
            category = decision.get("category") or "review"
            if category not in CATEGORY_CODES:
                decision["category"] = "review"
            history = self.env["inbox.filter.history"].sudo().create_from_lead(lead, decision)
            history.message_post(body=_("Automatischer Sortierlauf beim Eingang in CRM Neu."))
            self.apply_decision(lead, history, decision)
            return True
        except Exception as exc:  # noqa: BLE001
            _logger.exception("Inbox Filter automatic sorting failed for lead %s", lead.id)
            try:
                self.env["inbox.filter.history"].sudo().create_error_from_lead(lead, exc)
            except Exception:  # noqa: BLE001
                _logger.exception("Inbox Filter could not create automatic error history for lead %s", lead.id)
            return False

    @api.model
    def classify_lead(self, lead):
        payload = self._build_classification_payload(lead)
        system_prompt = self._build_system_prompt()
        raw = self._call_openai_json(system_prompt, payload, self._classification_schema())
        return self._normalize_decision(raw)

    @api.model
    def reclassify_history_record(self, history):
        history.ensure_one()
        history._ensure_not_locked()

        # Vorhandene (auch archivierte) Leads können analysiert werden, ohne sie vor dem API-Aufruf
        # bereits nach CRM: Neu zurückzuschieben. So hinterlässt eine Rate-Limit-Pause keine
        # unnötige sichtbare Zwischenverschiebung.
        lead = history.with_context(active_test=False).lead_id.exists()
        if lead:
            decision = self.classify_lead(lead)
            lead = history.get_or_restore_lead()
        else:
            # Nur wenn der ursprüngliche Datensatz tatsächlich gelöscht wurde, muss er für die
            # Klassifizierung aus dem Snapshot rekonstruiert werden.
            lead = history.get_or_restore_lead()
            decision = self.classify_lead(lead)

        category = decision.get("category") if decision.get("category") in CATEGORY_CODES else "review"
        decision["category"] = category
        # Mapping-/Verschiebefehler dürfen keine halbfertigen Zielzustände committen. Der API-Aufruf
        # liegt bewusst vor dem Savepoint, damit Rate-Limit-Metadaten nicht zurückgerollt werden.
        with self.env.cr.savepoint():
            history.with_context(inbox_filter_allow_locked_write=True).write({
                "name": "%s → %s" % (lead.display_name, category),
                "category": category,
                "confidence": decision.get("confidence") or 0.0,
                "reason": decision.get("reason") or "",
                "summary": decision.get("summary") or "",
                "gpt_response_json": json.dumps(decision, ensure_ascii=False, indent=2),
                "status": "reclassified",
                "error_message": False,
                "retry_count": 0,
                "last_retry_at": fields.Datetime.now(),
                "next_retry_at": False,
            })
            self.apply_decision(lead, history, decision)
            history.with_context(inbox_filter_allow_locked_write=True).write({"status": "reclassified"})
            history.message_post(body=_("Datensatz wurde per Button 'Neu erkennen' erneut klassifiziert."))
        return history

    @api.model
    def reclassify_all_history_records_action(self):
        stats = self.reclassify_all_history_records()
        message = _(
            "Alle nicht gesperrten Historien-Datensätze wurden neu geprüft: %(processed)s verarbeitet, "
            "%(skipped_locked)s perfekt erkannte übersprungen, %(error)s Fehler."
        ) % stats
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Inbox Filter"),
                "message": message,
                "type": "warning" if stats.get("error") else "success",
                "sticky": bool(stats.get("error")),
            },
        }

    @api.model
    def reclassify_all_history_records(self):
        self._ensure_api_key()
        History = self.env["inbox.filter.history"].sudo()
        stats = {"processed": 0, "skipped_locked": 0, "error": 0}
        stats["skipped_locked"] = History.search_count([("perfect_recognized", "=", True), ("active", "=", True)])
        histories = History.search([("perfect_recognized", "=", False), ("active", "=", True),
                                    ("manual_thread_transferred", "=", False), ("lead_id.inbox_filter_moved_out", "!=", True)], order="create_date asc")
        for history in histories:
            try:
                self.reclassify_history_record(history)
                stats["processed"] += 1
            except Exception as exc:  # noqa: BLE001
                _logger.exception("Inbox Filter reclassify failed for history %s", history.id)
                stats["error"] += 1
                try:
                    history.with_context(inbox_filter_allow_locked_write=True).write({
                        "status": "error",
                        "error_message": str(exc),
                    })
                    history.message_post(body=tools.html_escape(str(exc)))
                except Exception:  # noqa: BLE001
                    _logger.exception("Could not write reclassify error to history %s", history.id)
        return stats

    @api.model
    def create_learning_note(self, history, corrected_category):
        """Backward-compatible wrapper used by older code paths."""
        notes = self.create_balanced_learning_notes(history, corrected_category)
        return notes.get(corrected_category) or ""

    @api.model
    def create_balanced_learning_notes(self, history, corrected_category):
        """Create prompt notes for the corrected category and, where useful, exclusions for other prompts.

        The goal is not to rewrite the base prompts, but to keep the filter sharp by adding compact
        contrast rules after manual corrections.
        """
        corrected_category = corrected_category if corrected_category in CATEGORY_CODES else "review"
        old_category = history.category if history.category in CATEGORY_CODES else "review"
        prompt = (
            "Erstelle aus dieser manuellen Korrektur kurze Lernregeln für den Inbox-Filter. "
            "Prüfe alle Kategorien gegeneinander. Gib für die korrigierte Kategorie eine positive Regel aus. "
            "Gib für andere Kategorien nur dann eine Ausschlussregel aus, wenn Verwechslungsgefahr besteht. "
            "Ändere keine Grunddefinitionen, sondern formuliere präzise Zusatzregeln. "
            "Jede Lernregel maximal 450 Zeichen, Deutsch, ohne unnötige personenbezogene Daten. "
            "Leere learning_note, wenn keine Änderung nötig ist."
        )
        prompts = self.env["inbox.filter.prompt"].search([], order="sequence")
        payload = {
            "corrected_category": corrected_category,
            "old_category": old_category,
            "lead_title": history.original_lead_name,
            "lead_text": history.effective_raw_input or history.raw_input,
            "old_reason": history.reason,
            "manual_correction_reason": self.env.context.get("inbox_filter_manual_learning_reason", ""),
            "manual_destination": self.env.context.get("inbox_filter_manual_learning_destination", ""),
            "available_categories": [{"code": p.code, "name": p.name, "prompt": (p.prompt or "")[:1500]} for p in prompts],
        }
        try:
            result = self._call_openai_json(prompt, payload, self._balanced_learning_schema())
            notes = {}
            for item in result.get("notes") or []:
                code = item.get("category")
                note = (item.get("learning_note") or "").strip()
                if code in CATEGORY_CODES and note:
                    notes[code] = note
            if notes:
                return notes
        except Exception as exc:  # noqa: BLE001
            _logger.warning("Balanced learning-note generation failed: %s", exc)

        title = (history.original_lead_name or "ohne Titel")[:80]
        notes = {
            corrected_category: "Manuelle Korrektur: Ähnliche Fälle wie '%s' sollen künftig als %s behandelt werden." % (
                title,
                CATEGORY_LABELS.get(corrected_category, corrected_category),
            )
        }
        if old_category and old_category != corrected_category:
            notes[old_category] = "Ausschluss aus manueller Korrektur: Ähnliche Fälle wie '%s' nicht als %s werten, wenn sie besser zu %s passen." % (
                title,
                CATEGORY_LABELS.get(old_category, old_category),
                CATEGORY_LABELS.get(corrected_category, corrected_category),
            )
        return notes

    # ---------------------------------------------------------------------
    # Decision application
    # ---------------------------------------------------------------------
    @api.model
    def apply_decision(self, lead, history, decision):
        category = decision.get("category") or "review"
        if category == "qualified":
            return self._apply_qualified(lead, history, decision)
        if category == "band_request":
            return self._apply_band_request(lead, history, decision)
        if category == "spam":
            return self._apply_archive_category(lead, history, decision, "SPAM", "SPAM / aus CRM Neu entfernt")
        if category == "newsletter":
            return self._apply_archive_category(lead, history, decision, "Newsletter", "Newsletter / aus CRM Neu entfernt")
        if category == "cinema_delivery_report":
            return self._apply_archive_category(lead, history, decision, "Kino Lieferung/Report", "Inbox Filter Archiv: Kino Lieferung/Report")
        if category == "invoice":
            return self._apply_archive_category(lead, history, decision, "Rechnung", "Inbox Filter Archiv: Rechnungen")
        if category == "shipping_tracking":
            return self._apply_archive_category(lead, history, decision, "Versand / Paketverfolgung", "Inbox Filter Archiv: Versand / Paketverfolgung")
        if category == "ticket_order":
            return self._apply_ticket_order(lead, history, decision)
        if category == "production":
            return self._apply_production(lead, history, decision)
        if category == "soft_bounce":
            return self._apply_archive_category(lead, history, decision, "Softbounce / Auto-Antwort", "Inbox Filter Archiv: Softbounces / Auto-Antworten")
        if category == "todo":
            return self._apply_todo(lead, history, decision)
        if category == "support":
            return self._apply_support(lead, history, decision)
        return self._apply_review(lead, history, decision)

    def _apply_qualified(self, lead, history, decision):
        stage = self._get_or_create_stage("Qualifiziert", sequence=20)
        lead.with_context(inbox_filter_skip_auto=True).write({"stage_id": stage.id, "active": True})
        lead.message_post(body=self._format_internal_note("Inbox Filter: als Lead qualifiziert", decision))
        history.write({
            "target_stage_id": stage.id,
            "moved_to": "CRM: Qualifiziert",
            "status": "applied",
        })
        self._notify_action_required(history, _("Neuer qualifizierter CRM-Eingang"), lead.display_name, target=lead)

    def _apply_band_request(self, lead, history, decision):
        stage = self._get_or_create_stage("Bandanfragen", sequence=25)
        lead.with_context(inbox_filter_skip_auto=True).write({"stage_id": stage.id, "active": True})
        lead.message_post(body=self._format_internal_note("Inbox Filter: als Bandanfrage erkannt", decision))
        history.write({
            "target_stage_id": stage.id,
            "moved_to": "CRM: Bandanfragen",
            "status": "applied",
        })

    def _apply_archive_category(self, lead, history, decision, title, moved_to):
        lead.with_context(inbox_filter_skip_auto=True).write({"active": False})
        history.write({
            "moved_to": moved_to,
            "status": "applied",
        })
        history.message_post(body=self._format_internal_note("Inbox Filter: %s archiviert" % title, decision))

    def _apply_review(self, lead, history, decision):
        stage = self._get_or_create_stage("Zu prüfen", sequence=30)
        lead.with_context(inbox_filter_skip_auto=True).write({"stage_id": stage.id, "active": True})
        lead.message_post(body=self._format_internal_note("Inbox Filter: manuell prüfen", decision))
        history.write({
            "target_stage_id": stage.id,
            "moved_to": "CRM: Zu prüfen",
            "status": "applied",
        })

    def _apply_production(self, lead, history, decision):
        record = self._resolve_target_record(decision)
        if not record:
            decision = dict(decision)
            decision["reason"] = (decision.get("reason") or "") + " | Kein eindeutiges Projekt/Event gefunden."
            history.write({"gpt_response_json": json.dumps(decision, ensure_ascii=False, indent=2)})
            return self._apply_review(lead, history, decision)

        intro = self._format_production_chatter_note(lead, decision, include_original=False)
        self._post_original_mail_to_target(record, lead, intro_html=intro, message_type="comment")
        lead.with_context(inbox_filter_skip_auto=True).write({"active": False})
        values = {
            "moved_to": "%s: %s" % (record._description or record._name, record.display_name),
            "status": "applied",
        }
        if record._name == "project.project":
            values["project_id"] = record.id
        elif record._name == "event.event":
            values["event_id"] = record.id
        history.write(values)

    def _apply_todo(self, lead, history, decision):
        employee = self._resolve_employee(decision)
        if not employee or not employee.user_id:
            decision = dict(decision)
            decision["reason"] = (decision.get("reason") or "") + " | Kein Mitarbeiter mit verknüpftem Benutzer gefunden."
            history.write({"gpt_response_json": json.dumps(decision, ensure_ascii=False, indent=2)})
            return self._apply_review(lead, history, decision)

        target = self._resolve_target_record(decision) or lead
        self._schedule_todo(target, employee.user_id, lead, decision)
        lead.with_context(inbox_filter_skip_auto=True).write({"active": False})
        history.write({
            "employee_id": employee.id,
            "user_id": employee.user_id.id,
            "moved_to": "ToDo: %s" % employee.name,
            "status": "applied",
        })

    def _apply_support(self, lead, history, decision):
        ticket = self._create_support_ticket(lead, decision, ticket_kind="Kundensupport")
        if not ticket:
            decision = dict(decision)
            decision["reason"] = (decision.get("reason") or "") + " | Helpdesk ist nicht installiert; Support-Ticket konnte nicht erstellt werden."
            history.write({"gpt_response_json": json.dumps(decision, ensure_ascii=False, indent=2)})
            return self._apply_review(lead, history, decision)
        lead.with_context(inbox_filter_skip_auto=True).write({"active": False})
        history.write({
            "moved_to": "Kundensupport: %s" % ticket.display_name,
            "status": "applied",
            "ticket_ref_model": ticket._name,
            "ticket_ref_id": ticket.id,
        })
        self._notify_action_required(history, _("Neues Kundensupport-Ticket"), ticket.display_name, target=ticket)

    def _apply_ticket_order(self, lead, history, decision):
        decision = dict(decision)
        decision["support_reason"] = decision.get("support_reason") or _("Kartenbestellung / Ticketreservierung")
        ticket = self._create_support_ticket(lead, decision, ticket_kind="Kartenbestellung")
        if not ticket:
            decision["reason"] = (decision.get("reason") or "") + " | Helpdesk ist nicht installiert; Kartenbestellung konnte nicht als Ticket erstellt werden."
            history.write({"gpt_response_json": json.dumps(decision, ensure_ascii=False, indent=2)})
            return self._apply_review(lead, history, decision)
        lead.with_context(inbox_filter_skip_auto=True).write({"active": False})
        history.write({
            "moved_to": "Kundensupport / Kartenbestellung: %s" % ticket.display_name,
            "status": "applied",
            "ticket_ref_model": ticket._name,
            "ticket_ref_id": ticket.id,
        })
        self._notify_action_required(history, _("Neue Kartenbestellung"), ticket.display_name, target=ticket)

    # ---------------------------------------------------------------------
    # Manual correction helpers used by history/wizards
    # ---------------------------------------------------------------------
    @api.model
    def manual_mark_qualified(self, history):
        history._ensure_not_locked()
        lead = history.get_or_restore_lead()
        decision = history.decision_dict()
        decision["category"] = "qualified"
        self._apply_qualified(lead, history, decision)
        history._learn_from_manual_correction("qualified")

    @api.model
    def manual_mark_band_request(self, history):
        history._ensure_not_locked()
        lead = history.get_or_restore_lead()
        decision = history.decision_dict()
        decision["category"] = "band_request"
        self._apply_band_request(lead, history, decision)
        history._learn_from_manual_correction("band_request")

    @api.model
    def manual_mark_cinema_delivery_report(self, history):
        history._ensure_not_locked()
        lead = history.get_or_restore_lead()
        decision = history.decision_dict()
        decision["category"] = "cinema_delivery_report"
        self._apply_archive_category(lead, history, decision, "Kino Lieferung/Report", "Inbox Filter Archiv: Kino Lieferung/Report")
        history._learn_from_manual_correction("cinema_delivery_report")

    @api.model
    def manual_mark_archive_category(self, history, category):
        history._ensure_not_locked()
        if category not in ARCHIVE_CATEGORY_CODES:
            raise UserError(_("Diese Kategorie ist keine Archiv-Kategorie."))
        lead = history.get_or_restore_lead()
        decision = history.decision_dict()
        decision["category"] = category
        label = CATEGORY_LABELS.get(category, category)
        self._apply_archive_category(lead, history, decision, label, "Inbox Filter Archiv: %s" % label)
        history._learn_from_manual_correction(category)

    @api.model
    def manual_assign_production(self, history, project=None, event=None):
        history._ensure_not_locked()
        lead = history.get_or_restore_lead()
        target = project or event
        if not target:
            raise UserError(_("Bitte Projekt oder Veranstaltung auswählen."))
        decision = history.decision_dict()
        decision.update({
            "category": "production",
            "target_model": target._name,
            "target_id": target.id,
            "target_name": target.display_name,
        })
        self._apply_production(lead, history, decision)
        history._learn_from_manual_correction("production")

    @api.model
    def manual_assign_todo(self, history, employee):
        history._ensure_not_locked()
        if not employee:
            raise UserError(_("Bitte Mitarbeiter auswählen."))
        lead = history.get_or_restore_lead()
        decision = history.decision_dict()
        decision.update({
            "category": "todo",
            "employee_id": employee.id,
            "employee_name": employee.name,
        })
        self._apply_todo(lead, history, decision)
        history._learn_from_manual_correction("todo")

    @api.model
    def manual_assign_support(self, history):
        history._ensure_not_locked()
        lead = history.get_or_restore_lead()
        decision = history.decision_dict()
        decision["category"] = "support"
        self._apply_support(lead, history, decision)
        history._learn_from_manual_correction("support")

    @api.model
    def manual_assign_ticket_order(self, history):
        history._ensure_not_locked()
        lead = history.get_or_restore_lead()
        decision = history.decision_dict()
        decision["category"] = "ticket_order"
        self._apply_ticket_order(lead, history, decision)
        history._learn_from_manual_correction("ticket_order")

    # ---------------------------------------------------------------------
    # Odoo helpers
    # ---------------------------------------------------------------------
    def _get_param(self, key, default=None):
        """Read Inbox Filter configuration robustly."""
        settings_map = {
            "inbox_filter.openai_api_key": "openai_api_key",
            "inbox_filter.openai_model": "openai_model",
            "inbox_filter.openai_url": "openai_url",
            "inbox_filter.customer_care_email": "customer_care_email",
            "inbox_filter.limit": "limit",
            "inbox_filter.auto_sort_enabled": "auto_sort_enabled",
            "inbox_filter.rate_limit_tpm": "rate_limit_tpm",
            "inbox_filter.rate_safety_percent": "rate_safety_percent",
            "inbox_filter.min_request_interval": "min_request_interval",
            "inbox_filter.classification_max_completion_tokens": "classification_max_completion_tokens",
            "inbox_filter.error_retry_enabled": "error_retry_enabled",
        }
        field_name = settings_map.get(key)
        if field_name and "inbox.filter.settings" in self.env.registry.models:
            settings = self.env["inbox.filter.settings"].sudo().get_singleton()
            value = settings[field_name]
            if value not in (False, None, ""):
                if isinstance(value, str):
                    return value.strip()
                return value

        value = self.env["ir.config_parameter"].sudo().get_param(key, default)
        if isinstance(value, str):
            return value.strip()
        return value

    def _get_int_param(self, key, default=0):
        value = self._get_param(key, default)
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return default

    def _ensure_api_key(self):
        if not self._get_param("inbox_filter.openai_api_key"):
            raise UserError(_("Bitte zuerst in Inbox Filter > Einstellungen den OpenAI API Token hinterlegen."))

    def _is_auto_sort_enabled(self):
        value = self._get_param("inbox_filter.auto_sort_enabled", True)
        if isinstance(value, str):
            return value.strip().lower() not in ("0", "false", "no", "nein", "off", "")
        return bool(value)

    def _find_stage(self, names):
        lowered = [n.lower() for n in names]
        stages = self.env["crm.stage"].search([])
        for stage in stages:
            if (stage.name or "").strip().lower() in lowered:
                return stage
        for stage in stages:
            name = (stage.name or "").strip().lower()
            if any(n in name for n in lowered):
                return stage
        return self.env["crm.stage"]

    def _get_or_create_stage(self, name, sequence=10):
        stage = self._find_stage([name])
        if stage:
            return stage
        return self.env["crm.stage"].create({"name": name, "sequence": sequence})

    def _resolve_target_record(self, decision):
        model = decision.get("target_model")
        target_id = decision.get("target_id")
        if model not in ("project.project", "event.event") or not target_id:
            return None
        try:
            target_id = int(target_id)
        except (TypeError, ValueError):
            return None
        if model not in self.env.registry.models:
            return None
        record = self.env[model].browse(target_id).exists()
        return record if record else None

    def _resolve_employee(self, decision):
        employee_id = decision.get("employee_id")
        employee_name = decision.get("employee_name")
        Employee = self.env["hr.employee"]
        employee = Employee
        if employee_id:
            try:
                employee = Employee.browse(int(employee_id)).exists()
            except (TypeError, ValueError):
                employee = Employee
        if not employee and employee_name:
            employee = Employee.search([("name", "ilike", employee_name)], limit=1)
        return employee

    def _schedule_todo(self, target, user, source_lead, decision):
        activity_type = self.env.ref("mail.mail_activity_data_todo")
        deadline = fields.Date.context_today(self) + timedelta(days=1)
        intro = self._format_internal_note("Inbox Filter: ToDo aus CRM-Eingang", decision)
        intro += Markup("<p><b>Ursprünglicher Lead:</b> %s</p>") % source_lead.display_name

        # Im ToDo selbst soll der komplette Inhalt lesbar sein. Anhänge hängen wir
        # zusätzlich an einen Chatter-Eintrag des Zielobjekts, weil mail.activity
        # keine eigene Attachment-Ablage für diese Übergabe bietet.
        activity_body = intro + self._format_original_mail_html(source_lead)
        self.env["mail.activity"].create({
            "activity_type_id": activity_type.id,
            "res_model_id": self.env["ir.model"]._get_id(target._name),
            "res_id": target.id,
            "user_id": user.id,
            "date_deadline": deadline,
            "summary": decision.get("suggested_title") or self._record_value(source_lead, "name", "") or _("Inbox Filter ToDo"),
            "note": activity_body,
        })

        if target._name == source_lead._name and target.id == source_lead.id:
            # Originalmail und Anhänge liegen bereits am CRM-Datensatz. Nur die
            # Zuordnungsnotiz ergänzen, damit keine Attachment-Duplikate entstehen.
            target.message_post(body=intro)
        else:
            self._post_original_mail_to_target(target, source_lead, intro_html=intro, message_type="comment")

    def _create_support_ticket(self, lead, decision, ticket_kind="Kundensupport"):
        if "helpdesk.ticket" not in self.env.registry.models:
            return None
        Ticket = self.env["helpdesk.ticket"].sudo()
        vals = {}
        title = decision.get("suggested_title") or self._record_value(lead, "name", "") or _("Kundensupport-Anfrage")
        if ticket_kind and ticket_kind not in title:
            title = "%s: %s" % (ticket_kind, title)
        if "name" in Ticket._fields:
            vals["name"] = title
        if "description" in Ticket._fields:
            # Die Beschreibung enthält nicht mehr nur eine plaintext/escaped Kopie,
            # sondern den tatsächlich gerenderten Original-Mailbody.
            vals["description"] = self._support_description(lead, decision, ticket_kind=ticket_kind)
        lead_contact_name = self._record_value(lead, "contact_name", "") or ""
        lead_partner_name = self._record_value(lead, "partner_name", "") or ""
        lead_email_from = self._record_value(lead, "email_from", "") or ""
        lead_partner = self._record_value(lead, "partner_id", False)
        if "partner_name" in Ticket._fields and (lead_contact_name or lead_partner_name):
            vals["partner_name"] = lead_contact_name or lead_partner_name
        if "partner_email" in Ticket._fields and lead_email_from:
            vals["partner_email"] = lead_email_from
        if "partner_id" in Ticket._fields and lead_partner:
            vals["partner_id"] = lead_partner.id
        if "team_id" in Ticket._fields:
            team = self._find_customer_care_team()
            if team:
                vals["team_id"] = team.id
        ticket = Ticket.create(vals)
        ticket.message_post(body=self._format_internal_note("Inbox Filter: aus CRM an Kundensupport übergeben", decision))
        self._post_original_as_email_to_ticket(ticket, lead, decision, ticket_kind=ticket_kind)
        return ticket

    def _post_original_as_email_to_ticket(self, ticket, lead, decision, ticket_kind="Kundensupport"):
        intro = self._support_intro_html(lead, decision, ticket_kind=ticket_kind)
        self._post_original_mail_to_target(ticket, lead, intro_html=intro, message_type="email")

    def _get_original_mail_data(self, lead):
        if not lead or not lead.exists():
            return {}, self.env["mail.message"]
        data = self.env["inbox.filter.history"].sudo()._extract_original_mail_message(lead)
        message = self.env["mail.message"].sudo()
        message_id = data.get("message_id")
        if message_id:
            message = message.browse(int(message_id)).exists()
        return data, message

    def _get_source_mail_attachments(self, lead, source_message=None):
        Attachment = self.env["ir.attachment"].sudo()
        attachments = Attachment
        if source_message and source_message.exists():
            attachments = source_message.sudo().attachment_ids

        # Defensive Fallback: Manche Mail-Routen hängen Dateien am Zieldatensatz
        # an, ohne dass sie in message.attachment_ids auftauchen. Beim ersten
        # Sortierlauf (jetzt Pre-Commit) sind diese Dateien bereits vorhanden.
        if not attachments and lead and lead.exists():
            domain = [("res_model", "=", lead._name), ("res_id", "=", lead.id)]
            if "res_field" in Attachment._fields:
                domain.append(("res_field", "=", False))
            attachments = Attachment.search(domain, order="id asc")
        return attachments

    def _copy_mail_attachments(self, source_attachments, target):
        """Kopiert Mail-Anhänge ins Ziel und vermeidet identische Duplikate.

        Das ist besonders für den Reparatur-/Synchronisieren-Button wichtig: Ein
        zweiter Klick soll dieselbe PDF/JPG-Datei nicht erneut erzeugen.
        """
        Attachment = self.env["ir.attachment"].sudo()
        copied = Attachment
        id_map = {}

        existing = Attachment.search([
            ("res_model", "=", target._name),
            ("res_id", "=", target.id),
        ])
        existing_by_key = {}
        for item in existing:
            key = (item.name or "", item.checksum or "", item.file_size or 0, item.mimetype or "")
            existing_by_key.setdefault(key, item)

        for attachment in source_attachments.sudo():
            key = (
                attachment.name or "",
                attachment.checksum or "",
                attachment.file_size or 0,
                attachment.mimetype or "",
            )
            new_attachment = existing_by_key.get(key)
            if not new_attachment:
                values = {
                    "res_model": target._name,
                    "res_id": target.id,
                }
                if "res_field" in attachment._fields:
                    values["res_field"] = False
                try:
                    new_attachment = attachment.copy(values)
                except Exception:  # noqa: BLE001
                    _logger.exception(
                        "Inbox Filter could not copy attachment %s to %s,%s",
                        attachment.id, target._name, target.id,
                    )
                    continue
                existing_by_key[key] = new_attachment
            copied |= new_attachment
            id_map[attachment.id] = new_attachment.id
        return copied, id_map

    def _rewrite_attachment_links(self, html_body, attachment_id_map):
        html_body = html_body or ""
        for old_id, new_id in (attachment_id_map or {}).items():
            replacements = (
                ("/web/image/ir.attachment/%s/" % old_id, "/web/image/ir.attachment/%s/" % new_id),
                ("/web/content/ir.attachment/%s/" % old_id, "/web/content/ir.attachment/%s/" % new_id),
                ("/web/image/%s" % old_id, "/web/image/%s" % new_id),
                ("/web/content/%s" % old_id, "/web/content/%s" % new_id),
            )
            for old, new in replacements:
                html_body = html_body.replace(old, new)
        return html_body

    def _post_original_mail_to_target(self, target, lead, intro_html=None, message_type="comment"):
        """Kopiert die vollständige Originalmail inklusive Attachments ins Ziel.

        Diese Methode ist absichtlich zentral für Helpdesk, Projekt/Event, ToDo
        und Inbox-Filter-Historie. So gibt es nicht mehr mehrere leicht
        unterschiedliche/abgeschnittene Darstellungen derselben Mail.
        """
        data, source_message = self._get_original_mail_data(lead)
        source_attachments = self._get_source_mail_attachments(lead, source_message)
        copied_attachments, attachment_id_map = self._copy_mail_attachments(source_attachments, target)

        source_html = data.get("body_html") or ""
        if source_html and attachment_id_map:
            source_html = self._rewrite_attachment_links(source_html, attachment_id_map)

        original = self._format_original_mail_html(lead, mail_data=data, body_html=source_html or None)
        body = (intro_html or Markup("")) + original
        subject = data.get("subject") or self._record_value(lead, "name", "") or target.display_name

        kwargs = {
            "body": body,
            "subject": subject,
            "message_type": message_type,
            "subtype_xmlid": "mail.mt_comment",
        }
        if copied_attachments:
            kwargs["attachment_ids"] = copied_attachments.ids

        if message_type == "email":
            email_from = data.get("email_from") or self._record_value(lead, "email_from", "") or ""
            if email_from:
                kwargs["email_from"] = email_from
            if source_message and source_message.author_id:
                kwargs["author_id"] = source_message.author_id.id

        try:
            return target.message_post(**kwargs)
        except Exception as exc:  # noqa: BLE001
            # Einige Zielmodelle akzeptieren keine message_type=email-Metadaten.
            # Inhalt und Attachments müssen trotzdem erhalten bleiben.
            _logger.warning("Inbox Filter mail copy fallback for %s,%s: %s", target._name, target.id, exc)
            fallback = {
                "body": body,
                "subject": subject,
                "subtype_xmlid": "mail.mt_comment",
            }
            if copied_attachments:
                fallback["attachment_ids"] = copied_attachments.ids
            return target.message_post(**fallback)

    def _find_customer_care_team(self):
        if "helpdesk.team" not in self.env.registry.models:
            return None
        Team = self.env["helpdesk.team"].sudo()
        configured_email = (self._get_param("inbox_filter.customer_care_email", "customer-care@groundlift.odoo.com") or "").lower()
        alias_name = configured_email.split("@")[0]
        domains = []
        if "alias_id" in Team._fields:
            domains.append([("alias_id.alias_name", "=", alias_name)])
        domains += [
            [("name", "ilike", "customer")],
            [("name", "ilike", "kunden")],
            [("name", "ilike", "support")],
        ]
        for domain in domains:
            team = Team.search(domain, limit=1)
            if team:
                return team
        return Team.search([], limit=1)

    def _notify_action_required(self, history, title, message, target=None):
        body = Markup("<p><b>%s</b></p><p>%s</p>") % (title, message or "")
        try:
            history.message_post(body=body)
        except Exception:  # noqa: BLE001
            _logger.exception("Could not post action-required notification to history %s", history.id)
        if target:
            try:
                target.message_post(body=body)
            except Exception:  # noqa: BLE001
                _logger.exception("Could not post action-required notification to target %s", target)
        user = self.env.user
        for method_name in ("notify_success", "notify_info", "notify_warning"):
            method = getattr(user, method_name, None)
            if method:
                try:
                    method(message=message or "", title=title, sticky=True)
                    return
                except Exception:  # noqa: BLE001
                    continue

    # ---------------------------------------------------------------------
    # Prompt and context construction
    # ---------------------------------------------------------------------
    def _build_system_prompt(self):
        # Stellt sicher, dass neue Kategorien/Prompts nach einem Upgrade existieren
        # und der alte Mischprompt SPAM/Newsletter getrennt wird.
        for code in CATEGORY_CODES:
            self.env["inbox.filter.prompt"].get_prompt_by_code(code)
        prompts = self.env["inbox.filter.prompt"].search([], order="sequence")
        category_prompts = "\n\n".join([
            "### %s (%s)\n%s" % (p.name, p.code, p.get_effective_prompt()) for p in prompts
        ])
        category_lines = "\n".join(["- %s: %s" % (code, label) for code, label in CATEGORY_SELECTION_ITEMS])
        return """
Du bist ein strenger CRM-Inbox-Klassifizierer für Groundlift Studio / Groundlift Creative World.
Du entscheidest genau EINE Kategorie für eine neue CRM-Anfrage.

Kategorien:
%s

Wichtige Trennregeln:
- SPAM und Newsletter sind getrennt. Newsletter niemals als spam ausgeben, wenn es eine normale Rundmail oder Informationsmail ist.
- Softbounces / automatische Antworten sind eine eigene Kategorie und weder spam noch newsletter.
- Rechnungen, Versand-/Pakettracking und Kino-Lieferreports sind eigene Archivkategorien.
- Kartenbestellungen sind eigene Kategorie ticket_order und erfordern Kundendienstbearbeitung.
- Gib production nur aus, wenn ein eindeutiges Projekt oder Event aus den Kandidaten passt.
- Gib todo nur aus, wenn ein eindeutiger Mitarbeiter aus den Kandidaten passt.
- Gib target_id nur aus, wenn der passende Kandidat eindeutig ist.
- Bandanfragen sind neue künstlerische/bookingbezogene Anfragen und gehören in band_request, nicht in qualified, außer es geht eindeutig um eine bezahlte Studio-/Eventlocation-/Produktionsbuchung durch einen Kunden.
- Kundentickets, vergessene Brillen/Handschuhe/Jacken, Besucherrückfragen und verlorene Gegenstände gehören in support, auch wenn eine Veranstaltung erwähnt wird.
- Bühnenanweisungen, Tech-Rider, Setlisten, Soundcheck, Backline, Ablaufpläne und Produktionsunterlagen gehören zu production, wenn das Projekt/Event eindeutig ist.
- KDMs, DCP-Lieferungen, Kino-Zahlenmeldungen, Kino-Verleihreports und Kinolieferstatus gehören zu cinema_delivery_report, nicht zu production und nicht zu support.
- Wenn nichts sicher passt: review. Nicht raten.
- Liefere nur JSON im vorgegebenen Schema.

Filterdefinitionen:
%s
""" % (category_lines, category_prompts)

    def _build_classification_payload(self, lead):
        return {
            "lead": self._lead_to_payload(lead),
            "candidate_events": self._event_candidates(),
            "candidate_projects": self._project_candidates(),
            "candidate_employees": self._employee_candidates(),
        }

    def _lead_to_payload(self, lead):
        name = self._record_value(lead, "name", "") or ""
        contact_name = self._record_value(lead, "contact_name", "") or ""
        partner_name = self._record_value(lead, "partner_name", "") or ""
        email_from = self._record_value(lead, "email_from", "") or ""
        phone = self._record_value(lead, "phone", "") or ""
        mobile = self._record_value(lead, "mobile", "") or ""
        description = self._record_value(lead, "description", "") or ""
        description_text = tools.html2plaintext(description).strip()

        history_model = self.env["inbox.filter.history"].sudo()
        mail_data = history_model._extract_original_mail_message(lead)
        message_text = mail_data.get("body") or description_text
        raw_text = history_model._format_lead_raw_input(lead)

        create_date = self._record_value(lead, "create_date")
        return {
            "id": lead.id,
            "subject": name or mail_data.get("subject") or "",
            "name": name,
            "contact_name": contact_name,
            "partner_name": partner_name,
            "email_from": email_from or mail_data.get("email_from") or "",
            "phone": phone,
            "mobile": mobile,
            "description_text": message_text,
            "raw_text": raw_text,
            "mail_message_subject": mail_data.get("subject") or "",
            "mail_message_from": mail_data.get("email_from") or "",
            "mail_message_body": mail_data.get("body") or "",
            "create_date": fields.Datetime.to_string(create_date) if create_date else None,
        }

    def _record_value(self, record, field_name, default=False):
        if not record or field_name not in getattr(record, "_fields", {}):
            return default
        return record[field_name]

    def _event_candidates(self):
        Event = self.env["event.event"].sudo()
        now = fields.Datetime.now()
        date_from = now - timedelta(days=90)
        date_to = now + timedelta(days=365)
        domain = ["|", ("date_begin", "=", False), "&", ("date_begin", ">=", date_from), ("date_begin", "<=", date_to)]
        events = Event.search(domain, order="date_begin desc", limit=80)
        return [{
            "id": e.id,
            "name": e.name,
            "date_begin": fields.Datetime.to_string(e.date_begin) if e.date_begin else None,
            "date_end": fields.Datetime.to_string(e.date_end) if e.date_end else None,
        } for e in events]

    def _project_candidates(self):
        Project = self.env["project.project"].sudo()
        projects = Project.search([("active", "=", True)], order="write_date desc", limit=80)
        return [{"id": p.id, "name": p.name} for p in projects]

    def _employee_candidates(self):
        Employee = self.env["hr.employee"].sudo()
        employees = Employee.search([("active", "=", True)], order="name asc", limit=120)
        return [{
            "id": e.id,
            "name": e.name,
            "work_email": e.work_email,
            "user_id": e.user_id.id if e.user_id else None,
        } for e in employees]

    # ---------------------------------------------------------------------
    # API schemas and calls
    # ---------------------------------------------------------------------
    def _classification_schema(self):
        return {
            "name": "inbox_filter_decision",
            "strict": True,
            "schema": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "category": {"type": "string", "enum": CATEGORY_CODES},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "reason": {"type": "string"},
                    "summary": {"type": "string"},
                    "suggested_title": {"type": "string"},
                    "target_model": {"type": "string", "enum": ["", "project.project", "event.event"]},
                    "target_id": {"type": "integer"},
                    "target_name": {"type": "string"},
                    "employee_id": {"type": "integer"},
                    "employee_name": {"type": "string"},
                    "support_reason": {"type": "string"},
                    "safe_to_archive_original": {"type": "boolean"},
                },
                "required": [
                    "category", "confidence", "reason", "summary", "suggested_title",
                    "target_model", "target_id", "target_name", "employee_id", "employee_name",
                    "support_reason", "safe_to_archive_original",
                ],
            },
        }

    def _learning_schema(self):
        return {
            "name": "inbox_filter_learning_note",
            "strict": True,
            "schema": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "learning_note": {"type": "string"},
                },
                "required": ["learning_note"],
            },
        }

    def _balanced_learning_schema(self):
        return {
            "name": "inbox_filter_balanced_learning_notes",
            "strict": True,
            "schema": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "notes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "category": {"type": "string", "enum": CATEGORY_CODES},
                                "learning_note": {"type": "string"},
                            },
                            "required": ["category", "learning_note"],
                        },
                    },
                },
                "required": ["notes"],
            },
        }

    def _call_openai_json(self, system_prompt, payload, schema):
        api_key = self._get_param("inbox_filter.openai_api_key")
        url = self._get_param("inbox_filter.openai_url", "https://api.openai.com/v1/chat/completions")
        model = self._get_param("inbox_filter.openai_model", "gpt-4.1-mini")
        if not api_key:
            raise UserError(_("OpenAI API Token fehlt."))

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]
        schema_name = (schema or {}).get("name") or ""
        max_completion_tokens = self._max_completion_tokens_for_schema(schema_name)
        request_payload = {
            "model": model,
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": schema,
            },
            "max_completion_tokens": max_completion_tokens,
        }
        try:
            data = self._http_json(url, api_key, request_payload)
        except InboxFilterRateLimitError:
            raise
        except UserError as exc:
            _logger.warning("Structured output failed, trying json_object fallback: %s", exc)
            request_payload["response_format"] = {"type": "json_object"}
            fallback_instruction = (
                "Antworte als valides JSON mit exakt diesen Keys: "
                + ", ".join(schema["schema"]["required"])
            )
            request_payload["messages"] = messages + [{"role": "system", "content": fallback_instruction}]
            data = self._http_json(url, api_key, request_payload, skip_min_interval=True)

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise UserError(_("Unerwartete OpenAI-Antwort: %s") % data) from exc
        return self._parse_json_content(content)

    def _max_completion_tokens_for_schema(self, schema_name):
        if schema_name == "inbox_filter_decision":
            return max(300, self._get_int_param("inbox_filter.classification_max_completion_tokens", 1200))
        if schema_name in ("inbox_filter_learning_note", "inbox_filter_balanced_learning_notes"):
            return 2400
        if schema_name == "inbox_filter_prompt_regeneration":
            return 12000
        return 2400

    def _http_json(self, url, api_key, payload, skip_min_interval=False):
        estimated_tokens = self._estimate_request_tokens(payload)
        self._reserve_api_capacity(estimated_tokens, skip_min_interval=skip_min_interval)
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": "Bearer %s" % api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                raw = response.read().decode("utf-8")
                self._update_rate_state_from_headers(response.headers)
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            if exc.code == 429:
                retry_seconds = self._rate_limit_retry_seconds(exc.headers, body)
                self._remember_rate_limit_error(exc.headers, body, retry_seconds)
                raise InboxFilterRateLimitError(
                    _("OpenAI Rate-Limit erreicht. Automatische Fortsetzung in ca. %(seconds)s Sekunden.") % {"seconds": int(math.ceil(retry_seconds))},
                    retry_seconds=retry_seconds,
                ) from exc
            raise UserError(_("OpenAI API Fehler %(code)s: %(body)s") % {"code": exc.code, "body": body[:1500]}) from exc
        except urllib.error.URLError as exc:
            raise UserError(_("OpenAI API nicht erreichbar: %s") % exc) from exc

    def _estimate_request_tokens(self, payload):
        """Konservative Schätzung ohne zusätzliche Python-Abhängigkeit wie tiktoken.

        Für deutschen/englischen CRM-Text rechnen wir absichtlich mit nur ca. 3 Zeichen pro Token
        und addieren die maximal reservierte Ausgabe plus Overhead. Dadurch wird eher zu früh als
        zu spät pausiert.
        """
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        max_output = int(payload.get("max_completion_tokens") or 0)
        return max(1, int(math.ceil(len(raw) / 3.0)) + max_output + 500)

    def _reserve_api_capacity(self, estimated_tokens, skip_min_interval=False):
        settings = self.env["inbox.filter.settings"].sudo().get_singleton()
        now = fields.Datetime.now()

        if settings.rate_blocked_until and settings.rate_blocked_until > now:
            wait = (settings.rate_blocked_until - now).total_seconds()
            raise InboxFilterRateLimitError(_("Lokale Rate-Limit-Pause aktiv."), retry_seconds=wait)

        min_interval = max(0.0, float(settings.min_request_interval or 0.0))
        if settings.rate_last_request_at and min_interval and not skip_min_interval:
            elapsed = (now - settings.rate_last_request_at).total_seconds()
            if elapsed < min_interval:
                raise InboxFilterRateLimitError(
                    _("API-Anfragen werden zur Vermeidung kurzer Lastspitzen zeitlich verteilt."),
                    retry_seconds=min_interval - elapsed,
                )

        # Wenn OpenAI selbst verbleibende Token + Reset gemeldet hat, hat diese Information Vorrang.
        if settings.rate_reset_at and settings.rate_reset_at > now and settings.rate_remaining_tokens >= 0:
            reserve_factor = max(0.50, min(0.98, (settings.rate_safety_percent or 85) / 100.0))
            if estimated_tokens > int(settings.rate_remaining_tokens * reserve_factor):
                wait = max(1.0, (settings.rate_reset_at - now).total_seconds())
                raise InboxFilterRateLimitError(_("Zu wenig OpenAI-Tokenbudget bis zum nächsten Reset."), retry_seconds=wait)

        window_start = settings.rate_window_started_at
        used = settings.rate_window_tokens or 0
        if not window_start or (now - window_start).total_seconds() >= 60:
            window_start = now
            used = 0

        observed = settings.rate_observed_limit_tokens or 0
        fallback = settings.rate_limit_tpm or 200000
        limit = observed if observed > 0 else fallback
        safety = max(50, min(98, settings.rate_safety_percent or 85)) / 100.0
        budget = max(1, int(limit * safety))
        if used + estimated_tokens > budget:
            elapsed = max(0.0, (now - window_start).total_seconds())
            raise InboxFilterRateLimitError(
                _("Lokales TPM-Budget ausgeschöpft; kurze Pause bis zum nächsten Minutenfenster."),
                retry_seconds=max(1.0, 60.0 - elapsed),
            )

        settings.with_context(inbox_filter_skip_param_sync=True).write({
            "rate_window_started_at": window_start,
            "rate_window_tokens": used + estimated_tokens,
            "rate_last_request_at": now,
            "rate_blocked_until": False,
        })

    def _update_rate_state_from_headers(self, headers):
        if not headers:
            return
        settings = self.env["inbox.filter.settings"].sudo().get_singleton()
        vals = {}
        limit = self._safe_header_int(headers.get("x-ratelimit-limit-tokens"))
        remaining = self._safe_header_int(headers.get("x-ratelimit-remaining-tokens"))
        reset_seconds = self._parse_duration_seconds(headers.get("x-ratelimit-reset-tokens"))
        if limit is not None:
            vals["rate_observed_limit_tokens"] = limit
        if remaining is not None:
            vals["rate_remaining_tokens"] = remaining
        if reset_seconds is not None:
            vals["rate_reset_at"] = fields.Datetime.now() + timedelta(seconds=max(0.0, reset_seconds))
        if vals:
            vals["rate_blocked_until"] = False
            settings.with_context(inbox_filter_skip_param_sync=True).write(vals)

    def _remember_rate_limit_error(self, headers, body, retry_seconds):
        settings = self.env["inbox.filter.settings"].sudo().get_singleton()
        now = fields.Datetime.now()
        vals = {
            "rate_blocked_until": now + timedelta(seconds=max(1.0, retry_seconds)),
        }
        limit = self._safe_header_int(headers.get("x-ratelimit-limit-tokens")) if headers else None
        remaining = self._safe_header_int(headers.get("x-ratelimit-remaining-tokens")) if headers else None
        if limit is None:
            match = re.search(r"Limit\s*(?:[:=]|\s)\s*([0-9]+(?:\.[0-9]+)?)", body or "", flags=re.I)
            if match:
                limit = int(float(match.group(1)))
        if remaining is not None:
            vals["rate_remaining_tokens"] = remaining
        if limit is not None:
            vals["rate_observed_limit_tokens"] = limit
        vals["rate_reset_at"] = now + timedelta(seconds=max(1.0, retry_seconds))
        settings.with_context(inbox_filter_skip_param_sync=True).write(vals)

    def _rate_limit_retry_seconds(self, headers, body):
        if headers:
            retry_after = headers.get("Retry-After") or headers.get("retry-after")
            try:
                if retry_after:
                    return max(1.0, float(retry_after))
            except (TypeError, ValueError):
                pass
            reset_seconds = self._parse_duration_seconds(headers.get("x-ratelimit-reset-tokens"))
            if reset_seconds is not None:
                return max(1.0, reset_seconds)
        match = re.search(r"try again in\s+([0-9]+(?:\.[0-9]+)?)\s*(ms|s|sec|seconds)?", body or "", flags=re.I)
        if match:
            value = float(match.group(1))
            unit = (match.group(2) or "s").lower()
            return max(1.0, value / 1000.0 if unit == "ms" else value)
        return 5.0

    def _parse_duration_seconds(self, value):
        if not value:
            return None
        text = str(value).strip().lower()
        try:
            return float(text)
        except ValueError:
            pass
        total = 0.0
        matched = False
        for number, unit in re.findall(r"([0-9]+(?:\.[0-9]+)?)(ms|s|m|h)", text):
            matched = True
            amount = float(number)
            if unit == "ms":
                total += amount / 1000.0
            elif unit == "s":
                total += amount
            elif unit == "m":
                total += amount * 60.0
            elif unit == "h":
                total += amount * 3600.0
        return total if matched else None

    def _safe_header_int(self, value):
        if value in (None, ""):
            return None
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None

    def _parse_json_content(self, content):
        content = (content or "").strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", content, flags=re.S)
            if match:
                return json.loads(match.group(0))
            raise UserError(_("OpenAI hat kein valides JSON geliefert: %s") % content[:500])

    def _normalize_decision(self, decision):
        decision = decision or {}
        normalized = {
            "category": decision.get("category") if decision.get("category") in CATEGORY_CODES else "review",
            "confidence": float(decision.get("confidence") or 0),
            "reason": decision.get("reason") or "",
            "summary": decision.get("summary") or "",
            "suggested_title": decision.get("suggested_title") or "",
            "target_model": decision.get("target_model") or "",
            "target_id": int(decision.get("target_id") or 0),
            "target_name": decision.get("target_name") or "",
            "employee_id": int(decision.get("employee_id") or 0),
            "employee_name": decision.get("employee_name") or "",
            "support_reason": decision.get("support_reason") or "",
            "safe_to_archive_original": bool(decision.get("safe_to_archive_original")),
        }
        if normalized["category"] == "production" and not normalized["target_id"]:
            normalized["category"] = "review"
            normalized["reason"] += " | Kategorie geändert: production ohne eindeutige target_id."
        if normalized["category"] == "todo" and not normalized["employee_id"] and not normalized["employee_name"]:
            normalized["category"] = "review"
            normalized["reason"] += " | Kategorie geändert: todo ohne eindeutigen Mitarbeiter."
        return normalized

    # ---------------------------------------------------------------------
    # Formatting
    # ---------------------------------------------------------------------
    def _empty_stats(self):
        stats = {"processed": 0, "action_required": 0, "error": 0}
        for code in CATEGORY_CODES:
            stats[code] = 0
        return stats

    def _format_stats_message(self, stats):
        parts = [_("%(processed)s verarbeitet") % stats]
        for code, label in CATEGORY_SELECTION_ITEMS:
            count = stats.get(code, 0)
            if count:
                parts.append("%s %s" % (count, label))
        if stats.get("action_required"):
            parts.append(_("%(action_required)s mit Handlungsbedarf") % stats)
        if stats.get("error"):
            parts.append(_("%(error)s Fehler") % stats)
        if stats.get("rate_limited"):
            parts.append(_("Rate-Limit-Pause; bitte in ca. %(retry_seconds)s Sekunden fortsetzen") % stats)
        return _("Inbox Filter abgeschlossen: %s.") % ", ".join(parts)

    def _format_internal_note(self, title, decision):
        # Odoo 19 escaped normale Python-Strings in message_post bewusst. HTML,
        # das von unserer Anwendung selbst erzeugt wird, muss deshalb explizit
        # als Markup gekennzeichnet sein; sonst erscheinen <p>, <b> usw. als Text.
        return Markup("""
            <p><b>%s</b></p>
            <ul>
                <li><b>Kategorie:</b> %s</li>
                <li><b>Sicherheit:</b> %s</li>
                <li><b>Begründung:</b> %s</li>
                <li><b>Zusammenfassung:</b> %s</li>
            </ul>
        """) % (
            title,
            CATEGORY_LABELS.get(decision.get("category"), decision.get("category") or ""),
            str(decision.get("confidence") or ""),
            decision.get("reason") or "",
            decision.get("summary") or "",
        )

    def _format_production_chatter_note(self, lead, decision, include_original=True):
        intro = Markup("""
            <p><b>Inbox Filter: Anfrage aus CRM-Eingang zugeordnet</b></p>
            <p><b>Ursprünglicher CRM-Datensatz:</b> %s</p>
            <p><b>Zusammenfassung:</b> %s</p>
            <p><b>Begründung:</b> %s</p>
        """) % (
            lead.display_name,
            decision.get("summary") or "",
            decision.get("reason") or "",
        )
        if include_original:
            return intro + self._format_original_mail_html(lead)
        return intro

    def _support_intro_html(self, lead, decision, ticket_kind="Kundensupport"):
        return Markup("""
            <p><b>Aus CRM Inbox Filter übernommen</b></p>
            <p><b>Typ:</b> %s</p>
            <p><b>Zusammenfassung:</b> %s</p>
            <p><b>Support-Grund:</b> %s</p>
            <p><b>Kontakt:</b> %s / %s / %s</p>
        """) % (
            ticket_kind or "Kundensupport",
            decision.get("summary") or "",
            decision.get("support_reason") or decision.get("reason") or "",
            self._record_value(lead, "contact_name", "") or self._record_value(lead, "partner_name", "") or "",
            self._record_value(lead, "email_from", "") or "",
            self._record_value(lead, "phone", "") or self._record_value(lead, "mobile", "") or "",
        )

    def _support_description(self, lead, decision, ticket_kind="Kundensupport"):
        return self._support_intro_html(lead, decision, ticket_kind=ticket_kind) + self._format_original_mail_html(lead)

    def _format_original_mail_html(self, lead, mail_data=None, body_html=None):
        mail_data = mail_data if mail_data is not None else self._get_original_mail_data(lead)[0]
        subject = mail_data.get("subject") or self._record_value(lead, "name", "") or ""
        sender = mail_data.get("email_from") or self._record_value(lead, "email_from", "") or ""
        sent_date = mail_data.get("date") or ""

        if body_html is None:
            body_html = mail_data.get("body_html") or ""
        if body_html:
            # mail.message.body ist beim Eingang bereits von Odoo sanitisiert.
            original_content = Markup(body_html)
        else:
            body_text = mail_data.get("body") or ""
            if not body_text:
                description = self._record_value(lead, "description", "") or ""
                body_text = tools.html2plaintext(description).strip()
            if body_text:
                original_content = Markup('<pre style="white-space: pre-wrap; font-family: inherit;">%s</pre>') % body_text
            else:
                original_content = Markup("<p><i>Kein Nachrichtentext vorhanden.</i></p>")

        meta = Markup("<p><b>Von:</b> %s<br/><b>Betreff:</b> %s") % (sender, subject)
        if sent_date:
            meta += Markup("<br/><b>Datum:</b> %s") % sent_date
        meta += Markup("</p>")

        return (
            Markup('<div class="o_inbox_filter_original_mail"><hr/><p><b>Originalnachricht</b></p>')
            + meta
            + Markup("<hr/>")
            + original_content
            + Markup("</div>")
        )

    def _format_original_text_html(self, lead):
        # Abwärtskompatibler Methodenname für ältere Aufrufer. Die Darstellung
        # verwendet jetzt HTML, wenn die Originalmail HTML enthielt.
        return self._format_original_mail_html(lead)


    # ---------------------------------------------------------------------
    # Explicit CRM transfer (no reclassification and no mail resend)
    # ---------------------------------------------------------------------
    def _manual_move_previous(self, lead):
        History = self.env['inbox.filter.history'].with_context(active_test=False)
        history = History.search([('lead_id', '=', lead.id)], order='id desc', limit=1)
        if history.category in CATEGORY_CODES:
            return history, history.category
        stage = (lead.stage_id.name or '').strip().lower()
        category = ('band_request' if stage == 'bandanfragen' else
                    'review' if stage in ('neu', 'new', 'zu prüfen', '') else 'qualified')
        return history, category

    def _manual_move_note(self, record, body):
        """An audit note without message_post's follower notifications."""
        return self.env['mail.message'].sudo().create({
            'model': record._name, 'res_id': record.id,
            'body': body, 'message_type': 'comment',
            'subtype_id': self.env.ref('mail.mt_note').id, 'is_internal': True,
            'author_id': self.env.user.partner_id.id,
        })

    def _manual_move_check_company(self, lead, target):
        company = target.company_id if 'company_id' in target._fields else False
        if company and (company not in self.env.companies or (lead.company_id and company != lead.company_id)):
            raise UserError(_('Das Ziel gehört zu einem anderen Unternehmen.'))

    def _manual_move_ticket(self, lead, team, category):
        team.check_access('read')
        self._manual_move_check_company(lead, team)
        Ticket = self.env['helpdesk.ticket']
        vals = {'name': lead.name, 'team_id': team.id}
        optional = {
            'partner_id': lead.partner_id.id,
            'partner_name': lead.contact_name or lead.partner_name,
            'partner_email': lead.email_from,
            'partner_phone': lead.phone or self._record_value(lead, 'mobile', False),
            'priority': lead.priority,
            'description': self._format_original_mail_html(lead),
        }
        vals.update({key: value for key, value in optional.items() if key in Ticket._fields and value})
        if category == 'ticket_order':
            vals['name'] = _('Kartenbestellung: %s') % lead.name
        # No automatic subscription/creation message; actual existing emails are
        # moved below, not posted a second time.
        ticket = Ticket.with_context(tracking_disable=True, mail_create_nosubscribe=True,
                                     mail_create_nolog=True, mail_auto_subscribe_no_notify=True).create(vals)
        ticket.check_access('write')
        return ticket

    def _manual_move_thread(self, lead, target, history):
        """Use Odoo's native thread transfer, retaining original Message-IDs."""
        lead.check_access('write')
        target.check_access('write')
        if not hasattr(target, 'message_change_thread') or 'message_ids' not in target._fields:
            raise UserError(_('Das ausgewählte Ziel unterstützt keinen Chatter.'))
        self._manual_move_check_company(lead, target)
        # Record-level attachments keep their IDs, including inline image links.
        attachments = self.env['ir.attachment'].sudo().search([
            ('res_model', '=', lead._name), ('res_id', '=', lead.id), ('res_field', '=', False),
        ])
        attachments.write({'res_model': target._name, 'res_id': target.id})
        # Odoo's method remaps model-specific subtypes as appropriate and moves
        # the real messages rather than recreating them with new Message-IDs.
        lead.sudo().message_change_thread(target.sudo())
        # Open activities must be moved before archive: Odoo can remove them on archive.
        activities = self.env['mail.activity'].sudo().search([
            ('res_model', '=', lead._name), ('res_id', '=', lead.id),
        ])
        if activities:
            activity_target = target if 'activity_ids' in target._fields else history
            activities.write({
                'res_model_id': self.env['ir.model']._get_id(activity_target._name),
                'res_id': activity_target.id,
            })
        # CRM descriptions are editable and not necessarily part of the email thread.
        if lead.description:
            self._manual_move_note(target, Markup('<p><b>%s</b></p>%s') % (
                _('CRM-Beschreibung (Stand bei Übergabe)'), Markup(lead.description)))

    def _manual_move_from_crm(self, wizard):
        wizard.ensure_one()
        wizard.check_access('read')
        lead = wizard.lead_id.exists()
        if not lead or not self.env.user.has_group('base.group_user'):
            raise UserError(_('Kein gültiger CRM-Datensatz.'))
        lead.check_access('write')
        # Serialize two concurrent attempts on the same CRM record.
        self.env.cr.execute('SELECT id FROM crm_lead WHERE id = %s FOR UPDATE', (lead.id,))
        lead.invalidate_recordset()
        if lead.inbox_filter_moved_out:
            raise UserError(_('Dieser CRM-Datensatz wurde bereits verschoben.'))
        choice = wizard.destination
        if choice not in dict(wizard._selection_destination()):
            raise UserError(_('Dieses Ziel ist nicht mehr verfügbar.'))
        category = ('support' if choice.startswith('support:') else
                    'production' if choice in ('project', 'event', 'task') else choice)
        history, previous = self._manual_move_previous(lead)
        if history.perfect_recognized and not wizard.override_lock:
            raise UserError(_('Bitte die Korrektur der bisherigen Bestätigung ausdrücklich bestätigen.'))
        if history:
            history.check_access('write')
        else:
            history = self.env['inbox.filter.history'].create_from_lead(lead, {
                'category': previous, 'reason': _('Bisheriger CRM-Status, ohne vorhandene Filterhistorie.'),
            }).with_env(self.env)
        # Learn against the ORIGINAL category, before replacing the decision.
        if history.category != previous:
            history.with_context(inbox_filter_allow_locked_write=True).write({'category': previous})
        previous_reason = history.reason or ''
        reason = (wizard.reason or '').strip()
        decision = history.decision_dict()
        decision.update({
            'category': category, 'previous_category': previous,
            'previous_reason': previous_reason,
            'reason': reason or _('Manuell im CRM verschoben.'),
            'confidence': 1.0, 'suggested_title': lead.name,
            'target_model': '', 'target_id': 0, 'target_name': '',
            'employee_id': 0, 'employee_name': '', 'support_reason': '',
        })
        vals = {
            'category': category, 'status': 'corrected', 'confidence': 1.0,
            'reason': decision['reason'], 'error_message': False,
            'retry_count': 0, 'next_retry_at': False, 'last_retry_at': False,
            'target_stage_id': False, 'project_id': False, 'event_id': False,
            'employee_id': False, 'user_id': False,
            'ticket_ref_model': False, 'ticket_ref_id': 0,
            'manual_thread_transferred': False,
        }
        target = lead
        transferred = False
        if category in ('support', 'ticket_order'):
            team_id = choice.split(':', 1)[1] if category == 'support' else wizard.helpdesk_team
            if not team_id or team_id not in dict(wizard._selection_helpdesk_team()):
                raise UserError(_('Bitte ein verfügbares Kundendienst-Team auswählen.'))
            team = self.env['helpdesk.team'].browse(int(team_id)).exists()
            if not team:
                raise UserError(_('Das Kundendienst-Team existiert nicht mehr.'))
            target = self._manual_move_ticket(lead, team, category)
            vals.update(ticket_ref_model=target._name, ticket_ref_id=target.id,
                        moved_to=_('Kundendienst: %(team)s / %(ticket)s') % {'team': team.display_name, 'ticket': target.display_name})
            decision['helpdesk_team_id'] = team.id
            decision['helpdesk_team_name'] = team.display_name
            transferred = True
        elif category == 'production':
            target = {'project': wizard.project_id, 'event': wizard.event_id, 'task': wizard.task_id}[choice].exists()
            if not target:
                raise UserError(_('Bitte das konkrete Ziel auswählen.'))
            target.check_access('write')
            self._manual_move_check_company(lead, target)
            if choice == 'project':
                vals['project_id'] = target.id
            elif choice == 'event':
                vals['event_id'] = target.id
            else:
                vals.update(ticket_ref_model=target._name, ticket_ref_id=target.id)
            vals['moved_to'] = '%s: %s' % (dict(wizard._selection_destination())[choice], target.display_name)
            transferred = True
        elif category in ('qualified', 'band_request', 'review'):
            stage_name = {'qualified': 'Qualifiziert', 'band_request': 'Bandanfragen', 'review': 'Zu prüfen'}[category]
            Stage = self.env['crm.stage']
            stages = Stage.search([('name', '=ilike', stage_name)])
            if 'team_ids' in Stage._fields:
                stages = stages.filtered(lambda stage: not stage.team_ids or lead.team_id in stage.team_ids)
            stage = stages[:1] or Stage.create({'name': stage_name, 'sequence': 30})
            lead.with_context(inbox_filter_skip_auto=True, tracking_disable=True).write({'stage_id': stage.id, 'active': True})
            vals.update(target_stage_id=stage.id, moved_to='CRM: %s' % stage.display_name)
        elif category == 'todo':
            employee = wizard.employee_id.exists()
            if not employee or not employee.user_id or not employee.user_id.active:
                raise UserError(_('Bitte einen Mitarbeiter mit aktivem Odoo-Benutzer auswählen.'))
            employee.check_access('read')
            self._manual_move_check_company(lead, employee)
            # Keep the original in CRM archive, create an activity on the active history.
            # This avoids losing the new activity when the lead is archived.
            if history.status == 'corrected' and history.category == 'todo' and history.employee_id == employee and not lead.active:
                raise UserError(_('Dieser Vorgang wurde bereits diesem Mitarbeiter als ToDo zugewiesen.'))
            target = history
            vals.update(employee_id=employee.id, user_id=employee.user_id.id, moved_to='ToDo: %s' % employee.name)
            decision.update(employee_id=employee.id, employee_name=employee.name)
        elif category in ARCHIVE_CATEGORY_CODES:
            target = history
            vals['moved_to'] = 'Inbox Filter Archiv: %s' % CATEGORY_LABELS[category]
        else:
            raise UserError(_('Unbekanntes Ziel.'))

        # Existing open activities are preserved as an audit snapshot when an
        # archive filter is chosen; they should not continue as pending work.
        if not transferred and category not in ('qualified', 'band_request', 'review'):
            activities = lead.activity_ids.sudo()
            if activities:
                lines = Markup('').join(Markup('<li>%s – %s – %s%s</li>') % (
                    a.summary or a.activity_type_id.display_name, a.user_id.display_name,
                    a.date_deadline or '', Markup('<div>%s</div>') % Markup(a.note or '')) for a in activities)
                self._manual_move_note(history, Markup('<p><b>%s</b></p><ul>%s</ul>') % (_('Offene CRM-Aktivitäten vor Archivierung'), lines))
                if category == 'todo':
                    activities.write({'res_model_id': self.env['ir.model']._get_id(history._name), 'res_id': history.id})
        if transferred:
            self._manual_move_thread(lead, target, history)
            vals['manual_thread_transferred'] = True
            decision.update(target_model=target._name, target_id=target.id, target_name=target.display_name)
        if category not in ('qualified', 'band_request', 'review'):
            lead.with_context(inbox_filter_skip_auto=True, tracking_disable=True).write({
                'active': False, 'inbox_filter_moved_out': transferred,
            })
        if category == 'todo':
            self.env['mail.activity'].create({
                'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                'res_model_id': self.env['ir.model']._get_id(history._name), 'res_id': history.id,
                'user_id': wizard.employee_id.user_id.id, 'date_deadline': fields.Date.context_today(self) + timedelta(days=1),
                'summary': lead.name, 'note': Markup('<p>%s</p><p>%s</p>') % (reason, history.raw_input or lead.name),
            })
        # Reuse the balanced live-learning mechanism (with its offline fallback).
        # Do not train on team-only/target-only changes within the same category.
        if previous != category:
            history.with_context(inbox_filter_manual_learning_reason=reason,
                                 inbox_filter_manual_learning_destination=vals['moved_to'])._learn_from_manual_correction(category)
        vals.update(name='%s → %s' % (lead.name, CATEGORY_LABELS[category]),
                    gpt_response_json=json.dumps(decision, ensure_ascii=False, indent=2),
                    perfect_recognized=True, active=True)
        history.with_context(inbox_filter_allow_locked_write=True).write(vals)
        # Older duplicate sorting histories must not be used by a batch to restore
        # or reclassify the same CRM lead behind the user's back.
        older = self.env['inbox.filter.history'].with_context(active_test=False).search([
            ('lead_id', '=', lead.id), ('id', '!=', history.id), ('perfect_recognized', '=', False),
        ])
        if older:
            older.write({'perfect_recognized': True})
        note = Markup('<p><b>%s</b></p><p>%s → %s</p><p>%s: %s</p>') % (
            _('Inbox Filter: manuell verschoben'), CATEGORY_LABELS[previous], vals['moved_to'], _('Begründung'), decision['reason'])
        self._manual_move_note(history, note)
        if target != history:
            self._manual_move_note(target, note)
        if target != lead:
            self._manual_move_note(lead, note)
        return {
            'type': 'ir.actions.act_window', 'name': target.display_name,
            'res_model': target._name, 'res_id': target.id, 'view_mode': 'form',
            'target': 'current', 'context': {'active_test': False},
        }
