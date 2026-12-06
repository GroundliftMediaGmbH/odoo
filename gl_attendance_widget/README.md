# Groundlift Attendance Widget API

Odoo 19.sh, dependency `hr_attendance`. Copy the module directory to the custom addons repository; deploy to staging, update the apps list and install (remove Apps filter). No new access group required. Uninstalling this addon does not delete standard attendance records.

Endpoints (JSON-2, POST, Authorization: Bearer PERSONAL_API_KEY, application/json; X-Odoo-Database optional):

- `/json/2/res.users/gl_widget_status`: `{}`
- `/json/2/res.users/gl_widget_set_attendance`: `{"desired": true, "expected_id": 0, "expected_in": false}` (example only; always use the attendance_id and checked_in values from the last status).

The response contains employee name, checked_in boolean, attendance_id, check_in_ms, check_out_ms and server_ms (UTC Unix milliseconds). A state mismatch returns current state with conflict=true and does not apply the requested change. The server uses its own clock and the native Odoo attendance method. The method is scoped to the current authenticated internal user and one active employee in their default company. It does not expose general HR write access. Standard personal attendance must be enabled (`attendance_from_systray`). No GPS data submitted; if you require device tracking for personal attendance, review policy before installing.

The SQL row update serializes concurrent widget transactions for the same employee without modifying functional employee values. Other integrations and standard Odoo clients do not necessarily use this same lock; test parallel channels in staging. No broad access rights or public kiosk endpoint added. The personal API key retains the standard Odoo account permissions.

Not runtime-tested on a live Odoo instance; validate in staging first.

## Version 19.0.1.1.0
Die bestehenden Status- und Buchungsantworten enthalten zusätzlich `weeks` (aktuelle Woche zuerst, danach zwei Vorwochen): `[{"start":"2026-11-30","worked_seconds":123456}, ...]`. `start` ist der lokale Montag in Europe/Berlin. Wochen enden exklusiv am folgenden Montag 00:00. Sommer-/Winterzeit wird berücksichtigt. Abgeschlossene Anwesenheiten innerhalb einer Woche verwenden Odoos gespeicherte `worked_hours`; grenzüberschreitende bzw. offene Anwesenheiten werden mit Odoos `_get_worked_hours_in_range` auf die jeweiligen Wochen aufgeteilt. Die laufende Anwesenheit wird bis zur Serverzeit berücksichtigt, ohne Check-out zu schreiben. Die Berechnung verwendet ausschließlich Anwesenheiten des authentifizierten Mitarbeiters. Keine neuen Modelle oder Datenmigration. Vor dem Android-Update das Modul in Odoo aktualisieren; ältere Android-Versionen ignorieren das zusätzliche Feld.
