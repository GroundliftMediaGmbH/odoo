# Update 19.0.1.5.4

## Versandtermine

- Datum und Sendetag sind für alle drei automatischen Newsletter bidirektional synchronisiert (onchange, ORM write/create und Constraint). Bei zwei widersprüchlichen expliziten API-Werten wird das Speichern abgelehnt.
- Das Update behält bei einem bestehenden Konflikt das bisher tatsächlich als Anker verwendete Datum und korrigiert den angezeigten Wochentag.
- Automatische Fortschreibung des Ankers löst keinen vollständigen Neuaufbau aus und verwirft keine gerade fälligen Jobs. Änderungen durch den Administrator berechnen die betroffene Planung neu.
- Die Standardintervalle 7 und 14 Tage bleiben unverändert. Ein anderes spontanes Intervall wird als Mindestabstand interpretiert: 8 Tage bei einem festen Wochentag ergeben beispielsweise 14 Tage.

## Spontane Newsletter

- Höchstens ein offener Job pro Konfiguration, mit PostgreSQL Partial Unique Index abgesichert. Versandhistorie ist ausgenommen. Keine leeren spontanen Termin-Platzhalter mehr.
- Neue Events werden im vorhandenen Job gesammelt, ohne create_date zu ändern. Keine neue Frist durch Vorschau, Aktivierung oder Sendeplanänderung.
- Die bestehende 5-Minuten-Versandprüfung entfernt abgelaufene Jobs, zugehörige wartende Event-Einträge und Kalendertermine auch bei ausgeschaltetem Versand. Ab 7 Tagen blockiert zusätzlich die Versandlogik selbst.
- Die manuelle Aktion pro Event bleibt ein Einzelversand; sie verwendet den vorhandenen Job statt einen zweiten offenen Newsletter anzulegen. Übrige Events bleiben für einen späteren Sammel-Newsletter vorgemerkt.
- Bei der einmaligen Migration werden alle unversendeten spontanen Jobs (auch Platzhalter, blockierte/fehlerhafte Jobs) und die wartenden bzw. diesen Jobs zugeordneten Queue-Einträge aus allen Konfigurationen gelöscht. Andere Newsletterarten, versendete Historie und Odoo-Veranstaltungen bleiben erhalten.
- Es wird nichts per API bei CleverReach gelöscht oder freigegeben. Bereits extern eingeplante Sendungen müssen ggf. in CleverReach selbst kontrolliert werden.

## Installation

Den vorhandenen Modulordner auf GitHub vollständig ersetzen; anschließend muss die Modulaktualisierung in Odoo.sh erfolgreich abgeschlossen werden (Manifest 19.0.1.5.4). Vor dem Production-Update Datenbank-Backup empfehlen. Die Sicherheitsmigration aus 1.5.3 wird erneut angewendet: Versand insgesamt und pro Art aus, Testmodus aktiv, globale Liste Julius_Test (falls eindeutig vorhanden). Zugangsdaten, Vorlagen und Sendepläne werden nicht zurückgesetzt.

Die enthaltenen Odoo-Regressionstests benötigen eine echte Odoo-19-Testdatenbank. Keine Live-CleverReach-Sendungen für diese Tests.
