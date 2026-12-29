# Update 19.0.1.5.5 – Terminfortschreibung und Verfallsgrenzen

Basis: 19.0.1.5.4. Oberfläche, Newsletter-Inhalte, Empfängersicherheit und manuelle Konzert-Newsletter unverändert.

## Regelbetrieb

- Der bestehende 5-Minuten-Cron aktualisiert alle drei gespeicherten Zyklusanker auch dann, wenn CleverReach oder einzelne Newsletter-Arten deaktiviert sind. Er überspringt vergangene Tage, behält die ursprüngliche Wochen-/14-Tages-Phase bei und schreibt den aktuellen Zyklus nach Erreichen der Sendezeit fort. Das Intervall für spontane Newsletter bleibt konfigurierbar, weiterhin auf volle Wochen aufgerundet wie in 1.5.4.
- Wöchentliche und 14-tägige Newsletter bleiben am vorgesehenen lokalen Versandtag (Konfigurationszeitzone, standardmäßig Europe/Berlin) sendbar, sofern alle bestehenden Freigaben vorliegen. Ab Mitternacht des Folgetags sind sie gesperrt. Der Cron löscht nicht versendete Aufträge einschließlich ihrer Kalendertermine. Altentwürfe ohne Termin verfallen nach ihrem Erstellungstag; ersetzte Planungsslots werden entfernt. Keine Löschung versendeter Historie oder manueller Konzert-Newsletter.
- Spontan bleibt die Grenze von einem offenen Newsletter und sieben Tagen ab ursprünglicher Erstellung bestehen. Ein verpasster Versandtag blockiert die weitere Versendung; der Datensatz verbleibt bis zum Sieben-Tage-Verfall. Ein alter Newsletter wird nicht automatisch umgeplant. Quellen des verfallenen Sammel-Newsletters werden mit gelöscht.
- Versand-Cron, manuelle Versandaktion, Mailing-Vorbereitung und CleverReach-Release prüfen die Gültigkeit. Watchdog und Planer entfernen alte Periodik-Aufträge vor einer möglichen Umplanung.
- Ist der heutige Termin noch nicht lokal erzeugt, kann der aktive periodische Planer diesen einmalig erstellen. Keine API-Aktion im Wartungsschritt. Versendete Planungsschlüssel werden nicht erneut erzeugt. Zukünftige Planung weiterhin zwei Monate; keine zusätzlichen spontanen Platzhalter.

## Migration

Nach Modulaktualisierung werden alle überfälligen unversendeten periodischen Newsletter sowie abgelaufene/überfällige spontane Newsletter (inklusive zugehöriger Warteschlangeneinträge und Kalendertermine) einmalig bereinigt, auch bei historischen Neben-Konfigurationen. Danach werden alle Versandschalter auf aus und Julius_Test/Testmodus zurückgesetzt; die gespeicherten nächsten Versandtermine werden sofort fortgeschrieben. Bereits versendete Newsletter, Zugangsdaten, Vorlagen und künftige Planungen bleiben erhalten. Nicht abgelaufene spontane Aufträge bleiben bestehen.

Kein Zugriff auf CleverReach durch die Migration. Bereits extern freigegebene Mailings können nicht rückwirkend gestoppt werden.

## Prüfung

Zusätzliche Odoo-TransactionCase-Tests in `tests/test_expiry_and_cycle.py`. Lokale Syntax-/Struktur- und isolierte Logiktests sind kein Ersatz für die Installation in einer Odoo.sh-Staging-Datenbank. Zunächst auf Staging aktualisieren, anschließend prüfen, dass alle Freigaben aus sind, Julius_Test gewählt ist und die Datumsfelder in der Zukunft liegen. Erst danach Production aktualisieren.
