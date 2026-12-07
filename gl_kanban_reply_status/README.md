# Groundlift – Kanban E-Mail-Antwortstatus (Odoo 19 SH)

## Installation
1. Den Ordner `gl_kanban_reply_status` vollständig in das bestehende Addons-Verzeichnis des GitHub-Repositories kopieren (nicht die ZIP selbst).
2. In einen Staging-Branch pushen. Nach erfolgreichem Build in Odoo den Entwicklermodus aktivieren und Apps > App-Liste aktualisieren.
3. Nach `Groundlift – Kanban E-Mail-Antwortstatus` bzw. `gl_kanban_reply_status` suchen und installieren. Die Abhängigkeiten `crm`, `helpdesk`, `project`, `mail`, `web` müssen vorhanden sein.
4. Browser neu laden (ggf. Strg+F5). Kein eigenes Menü: Die Erweiterung arbeitet direkt in den Kanban-Karten.
5. Nach den Staging-Tests auf Production übernehmen. Beim Update die App aktualisieren.

## Statusregeln
- Rot: letzte relevante Nachricht ist eine eingehende individuelle externe E-Mail (einschließlich der ersten Anfrage).
- Grün: letzte relevante Nachricht ist ein interner Chatter-Beitrag vom Typ `comment` mit mindestens einer nach Odoo-Versandstatus erfolgreich versendeten E-Mail-Benachrichtigung an eine externe Adresse.
- Neutral: keine qualifizierende E-Mail. Der native Rahmen bleibt unverändert.
- Interne Notizen, Tracking/Phasenwechsel, Aktivitäten, Lesestatus, automatische Standardbestätigungen (`auto_comment`), Systemnachrichten, Abwesenheitsnachrichten (`out_of_office`), Massenmailings (`email_outgoing`) und lediglich wartende/fehlgeschlagene E-Mail-Benachrichtigungen beeinflussen die Farbe nicht.
- Eine spätere Bounce- oder Fehlerkennzeichnung kann eine vorherige grüne Einstufung zurücknehmen. Odoo-Status `sent` ist kein Beweis, dass eine Person die Mail tatsächlich empfangen oder gelesen hat.
- CRM-Leads/Chancen, Helpdesk-Tickets, Projektkarten sowie Aufgaben-Kanban: jeweils eigener Chatter. Projektkarten aggregieren nicht automatisch die Chatter ihrer Aufgaben, Angebote oder CRM-Chancen.
- Helpdesk-Teamkarte: Rot bei mindestens einem roten offenen sichtbaren Ticket; andernfalls Grün bei mindestens einem grünen offenen sichtbaren Ticket; andernfalls neutral. Geschlossene Stufen (`stage_id.fold`) und archivierte Tickets werden bei der Teamaggregation nicht gezählt. Einzelkarten folgen weiterhin ihrem E-Mail-Verlauf.

## Optionale interne und automatisierte Absender
Einstellungen > Technisch > Parameter > Systemparameter (Entwicklermodus):
- `gl_kanban_reply_status.internal_emails`: zusätzliche interne E-Mail-Adressen (z.B. gemeinsame Postfächer), kommagetrennt. Absender interner eingehender E-Mails werden übersprungen; sie gelten nicht als externe Anfragen. Interne Empfänger zählen nicht als Kundenantwort.
- `gl_kanban_reply_status.ignored_emails`: Absender/Empfänger von Systemen, die grundsätzlich nicht zählen sollen, kommagetrennt. Dies kann für Integrations- oder No-Reply-Adressen nützlich sein. Fonio nur eintragen, wenn dessen Nachrichten nicht als Handlungsbedarf zählen sollen.
Interne Odoo-Benutzer und Unternehmensadressen werden automatisch erkannt. Keine pauschale Domain-Sperre.

## Technik und Grenzen
- Ein 1px-Rahmen ohne Änderung an Kartengröße oder Standard-Kanban-XML. OWL-Patch an `KanbanRecord.getRecordClasses()`; nur fünf freigegebene Modelle. Ein zentraler Dienst bündelt die Statusabfragen der sichtbaren Karten (bis 100 pro RPC), initial und ca. alle 30 Sekunden, solange die Ansicht geöffnet und der Browser-Tab sichtbar ist.
- Rein lesende Auswertung vorhandener `mail.message`- und `mail.notification`-Daten; keine Änderungen an E-Mails, Kunden, Phasen oder bestehenden Geschäftsdaten. Kein Cron, kein Backfill. Benutzerrechte auf Datensätzen und Nachrichten werden geprüft; es werden nur Statuswerte zurückgegeben, keine Inhalte oder Adressen. Bei RPC-Fehlern wird der native Rahmen angezeigt und der Fehler in der Browserkonsole protokolliert.
- Historische E-Mails werden berücksichtigt, sofern die Nachrichten und Versandmetadaten in Odoo vorliegen. Outbound-E-Mails außerhalb des Odoo-Chatter, nicht synchronisierte E-Mails oder gelöschte Versandmetadaten können nicht sicher erkannt werden. Individuelle Vorlagen, die technisch als Massenmailing gespeichert werden, werden absichtlich nicht gewertet. Individuelle kundenspezifische Automationen, die dieselben Metadaten wie eine manuelle Nachricht erzeugen, sind ohne zusätzlichen Marker nicht zuverlässig unterscheidbar.
- Die App verändert keine Rechte und erstellt keine eigenen Datenbanktabellen. Sie funktioniert über die Standard-Kanban-Komponente. Abweichende Enterprise-/Custom-Komponenten, die diese nicht verwenden bzw. die Klassenmethode ersetzen, müssen separat integriert werden.
- Keine Laufzeitprüfung in eurer SH-Datenbank möglich. Enterprise-Helpdesk und eure Custom-Module müssen im Staging geprüft werden.

## Staging-Abnahme
1. CRM ohne Nachrichten: neutral. E-Mail von externem Kunden empfangen: rot. Interne Notiz, Phasenwechsel, Lesen: weiterhin rot.
2. Aus dem Chatter eine Nachricht an den externen Kunden senden: nach erfolgreichem Versand und Aktualisierung grün. Antwort des Kunden: rot. Bei Versandfehler weiterhin bisheriger Status.
3. Automatische Standardbestätigung und Newsletter dürfen nicht grün auslösen.
4. Helpdesk: offene rote und grüne Tickets in demselben Team → Team rot. Alle roten Tickets beantworten → Team grün. Alle Tickets schließen → neutral.
5. Projekt und Aufgabe: direkte externe E-Mail in dem jeweiligen Chatter prüfen. Projekt-Kachel bleibt unabhängig von der Aufgabe.
6. Helles/dunkles Theme, Drag-and-drop, Zugriffsrechte mit einem normalen Mitarbeiterkonto sowie bestehende Sonder-Apps prüfen.
7. Optional Odoo-Tests mit `--test-enable --test-tags /gl_kanban_reply_status` in einer geeigneten Testdatenbank ausführen.
