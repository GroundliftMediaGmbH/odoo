# GROUNDLIFT – Digitale Personalfragebögen

**Version:** 19.0.1.0.0 · Odoo 19 / Odoo.sh  
**Technischer Modulname:** `groundlift_hr_questionnaire`

## Installation auf Odoo.sh

1. ZIP entpacken; den vollständigen Ordner `groundlift_hr_questionnaire` (nicht nur seinen Inhalt) in den Addons-Pfad eures GitHub-Repositories kopieren.
2. Auf Staging pushen, Build abwarten, im Entwicklermodus die App-Liste aktualisieren. Unter Apps den Filter „Apps“ entfernen und nach `groundlift_hr_questionnaire` suchen. Installieren.
3. Unter Mitarbeiter → Konfiguration → Personalfragebogen-Vorlagen die Vorlage „Checkliste – Minijob“ öffnen und prüfen. Vorlage kann kopiert oder komplett neu angelegt werden.
4. Mitarbeiter nur mit Namen anlegen und speichern. Personalabrechnung → Digitale Personalfragebögen → Personalfragebogen erstellen. Vorlage wählen, optional Empfänger-E-Mail eingeben, speichern, „Link und Passwort erstellen“ wählen. Link und Passwort kopieren oder Link über Odoo-Mail versenden; Passwort separat übermitteln.
5. Vor Produktivinstallation den unten aufgeführten Staging-Test vollständig durchführen. Keine realen Personal-/Bankdaten in Staging verwenden. Staging-URL ausdrücklich prüfen, insbesondere bei einer Produktionsdatenbank-Kopie (`web.base.url`).

## Funktionen

- Eigenständige, responsive, nicht in der Website-Navigation verlinkte HTTP-Seite auf derselben Odoo-Domain. Kein Mitarbeiter-/Portal-Benutzerkonto erforderlich.
- Zufallsgenerierter URL-Token (256 Bit) und separat generiertes, einsehbares Passwort (120 Bit). Zugang bleibt bis zum Absenden oder manuellen Widerruf aktiv. Neue Zugangsdaten ersetzen die alten. Nach Absenden werden Token und Passwort gelöscht. Der Name wird entsprechend der Anforderung bereits auf der Passwortmaske angezeigt; die Antworten erst nach Passwortprüfung.
- Serverseitige Zwischenspeicherung geänderter Antworten alle fünf Sekunden bei geöffneter Seite; manuelles Speichern ebenfalls möglich. Bei Fehlern oder konkurrierenden Browserfenstern erfolgt eine Warnung. Keine Speicherung im Browser-LocalStorage. Eine gezeichnete Unterschrift bzw. Datei wird erst beim endgültigen Absenden gespeichert und muss nach erneutem Öffnen gegebenenfalls neu hinzugefügt werden.
- Browser-Druckansicht A4 (Drucken / als PDF speichern über Browser), gezeichnete Unterschrift per Pointer Events (Maus, Touch, Stift), alternativ Upload des vollständig unterschriebenen Fragebogens als PDF, JPG oder PNG (max. 8 MB). Bei RV-Befreiung ist zusätzlich eine eigene Signatur im digitalen Modus erforderlich. Im Uploadmodus bestätigt der Mitarbeiter die Übereinstimmung des Scans mit den Formulardaten; HR muss Inhalt und Unterschrift des Scans prüfen.
- Pflichtfelder, Vorgabewerte, Vorbelegung aus vorhandenen Stammdaten, Reihenfolge, Druckseite, Abschnitte, Text/E-Mail/Datum/Textarea/Auswahl/Checkbox/Hinweis, bedingte Felder und erlaubte Odoo-Zielfelder konfigurierbar. Bedingung muss auf ein vorheriges, unbedingtes Feld verweisen; Vergleich mit dessen technischem Wert. Für Checkfelder `yes`, für nicht gesetzte Felder leer. Auswahloptionen: pro Zeile `wert|Anzeige`.
- Vorlagenänderungen betreffen neue Einladungen; beim Aktivieren wird ein Snapshot der Vorlage erzeugt. Korrekturversionen übernehmen die vorherige Vorlage und Antworten, benötigen eine neue Unterschrift und behalten die ursprüngliche Abgabe als separaten Datensatz. Bei einer grundlegend geänderten Vorlage stattdessen einen neuen Fragebogen erstellen.
- Nach Absenden automatische Übernahme nicht leerer, sichtbarer und zugeordneter Stammdaten. Vorhandene Werte werden in diesen Zielfeldern aktualisiert; leere Antworten löschen keine Stammdaten (Ausnahme: Krankenkassenangaben bei Wechsel zu privat und RV-Antragsdatum bei keiner Befreiung). Andere Angaben bleiben im Fragebogenarchiv.
- Die Steuer-ID und der Geburtsname werden bewusst in eigenen HR-Feldern geführt, nicht als Ausweisnummer. Versicherungsstatus, Krankenkasse, Versicherungsart, Beschäftigungsstatus, weitere Beschäftigungen und RV-Antragsangabe stehen ebenfalls in eigenen HR-Feldern. Sie setzen **keine** Lohn-/DEÜV-Abrechnungseinstellungen. Eine RV-Befreiung ist erst nach Prüfung/Meldung durch HR wirksam.
- Neue IBAN wird bei noch nicht vorhandenem Mitarbeiterkonto als Bankkonto zugeordnet; nicht zur Auszahlung freigegeben. Abweichende IBAN bei bestehendem Konto wird protokolliert, aber nicht automatisch überschrieben. Bankname wird im Fragebogen dokumentiert; falls ein eindeutiger Bankstammdatensatz existiert, wird er beim neuen Konto zugeordnet. Prüfzifferprüfung für IBAN, Länge der Steuer-ID, Datum und E-Mail. Keine Prüfung der Kontoinhaberschaft oder Steuer-ID-Zuteilung.
- HR-interne Arbeitgebervermerke (Betriebsnummer, Antragseingang, Wirksamkeit, Notiz), PDF-/Druckansicht des gespeicherten Fragebogens, Scan-Download, Zeitstempel und SHA-256 über Formularsnapshot, Antworten und Signaturdateien. Kein qualifizierter elektronischer Signaturdienst und kein externer Zeitstempel; kein manipulationssicheres Archiv gegenüber Datenbankadministratoren.

## Inhalt / Rechtsstand

Die mitgelieferte Vorlage wurde aus den sechs fotografierten Seiten (Stand 17.12.2025) nachgebildet. Sie enthält 61 konfigurierbare Felder/Hinweise, einschließlich persönlicher Angaben, Status, Krankenversicherung, weitere Beschäftigungen, RV-Befreiungsantrag, Merkblatt und Erläuterungen. Es ist eine responsive Nachbildung mit A4-Druckabschnitten, **kein pixelidentischer amtlicher Vordruck**. Die auf den Fotos nicht enthaltene separate Checklisten-Abschlussseite wurde durch einen gekennzeichneten ergänzenden Abschnitt zu kurzfristiger Beschäftigung und eine Abschlusserklärung ersetzt. Die fotografierten Originale und darin enthaltenen persönlichen Daten sind nicht im Modul enthalten. Die Erläuterungen sind gekürzt bzw. sinngemäß nachgebildet. Der aktuelle Rechtsstand zur einmaligen Aufhebung der RV-Befreiung ab 01.07.2026 ist eingearbeitet. Die 603-EUR-Grenze ist ausdrücklich als 2026-Wert bezeichnet; Vorlage für spätere Jahre durch HR aktualisieren. Kein automatischer Rechts-/Payroll-Entscheidungsmechanismus. Vor Verwendung aktuelle BDA-/Minijob-Zentrale-Originale und notwendige Nachweise mit Lohnbuchhaltung/Steuerberatung abgleichen.

Referenzen: https://www.minijob-zentrale.de/DE/die-minijobs/befreiung_rentenversicherungspflicht ; https://www.odoo.com/documentation/19.0/applications/hr/employees/new_employee.html ; Odoo 19 Standardcode `addons/hr/views/hr_employee_views.xml`, `addons/hr/models/hr_employee.py`, `addons/hr/models/hr_version.py`.

## Sicherheit und Datenschutz

- Kein öffentliches Odoo-Modellrecht. Zugriff über eng begrenzte Controller mit Token, Passwortsession, serverseitiger Validierung und CSRF. Nach acht Fehlversuchen 15 Minuten Sperre pro Zugang. Keine öffentlich zugänglichen Anlagen. HR-Manager-Rechte und Gesellschaftsregeln für interne Modelle; Odoo-Systemadministratoren/DB-Administratoren haben prinzipiell weitergehende Zugriffe.
- `noindex, nofollow, noarchive, nosnippet` als HTTP-Header und Meta-Tag, keine Sitemap-Registrierung, `no-store`, `no-referrer`, CSP, keine Drittanbieter-Assets. Suchmaschinen-Sperre ist kein Zugriffsschutz; der Name auf der Passwortseite ist bei Kenntnis des Links sichtbar. Links niemals öffentlich teilen.
- Passwörter werden ausdrücklich gemäß Anforderung lesbar gespeichert und bei Einreichung/Widerruf entfernt. Token und Passwörter können in Datenbank-Backups bzw. Links in Mail-/Proxy-Logs verbleiben. Ausschließlich HTTPS einsetzen. Zugriff auf Backups und Logs einschränken, keine vertraulichen URLs in externen Analytics; separate Zustellung von Link und Passwort. Beim Browserwechsel Passwort erneut eingeben. Auf gemeinsam genutzten Geräten Browser schließen/Session beenden.
- Uploads werden nach Dateityp und Größe geprüft; kein Virenscanner integriert. PDF-Inhalte werden nicht ausgeführt oder öffentlich angezeigt. HR sollte Scans mit sicheren PDF-/Bildprogrammen öffnen; bei Bedarf vorgeschaltete Malwareprüfung einrichten.
- Einwilligungs-/Datenschutzhinweis, rechtliche Grundlage, Aufbewahrung, Löschprozesse, Backups, Betriebsprüfungsanforderungen und Zugriffskreis müssen betrieblich festgelegt werden. Abgeschlossene Fragebögen sind im normalen Backend nicht löschbar (Entwürfe schon). Für DSGVO-konforme Löschung nach Frist ist eine administrativ kontrollierte Löschprozedur erforderlich, auch für Backups; keine automatische Löschung.

## Staging-Abnahme

- Name-only Mitarbeiter anlegen, Reiter und Menü prüfen, Minijob-Vorlage öffnen und duplizieren; ein eigenes Pflichtfeld und Vorbelegung hinzufügen.
- Aktivieren, URL/Passwort kopieren; Inkognito: ohne Passwort keine Antworten; falsches Passwort, Sperre und manuelle Rotation prüfen; alter Link nach Rotation ungültig. Auch mobil testen.
- Felder ändern, fünf Sekunden warten, Seite schließen und über Link/Passwort wieder öffnen. Pflichtfeld leer lassen, ungültige IBAN eingeben, Auswahlbedingungen und Druckansicht kontrollieren.
- Signatur per Maus und Touch, zweites RV-Signaturfeld, Scan-Upload separat testen. Antworten nach Signatur ändern: Signatur muss gelöscht und erneut gezeichnet werden. Mit Uploadmodul die Übereinstimmung von Scan und Antworten prüfen.
- Absenden: abgeschlossene Ansicht, SHA-256 und Signatur im Backend, Feldübernahme in Privatreiter und zusätzliche Felder in Personalabrechnung kontrollieren. Alter Link muss ungültig sein. Bankkonto und Zahlungsfreigabe kontrollieren. Korrekturversion öffnen, Antworten übernehmen, erneut signieren und absenden; alte Abgabe muss unverändert bleiben.
- Zwei Browserfenster: konkurrierende Änderungen müssen einen Konflikt melden. Nicht-HR-Benutzer sowie zweite Gesellschaft dürfen Fragebögen nicht lesen. Öffentliche direkte RPC-/Anlagenzugriffe dürfen nicht möglich sein. Mailversand mit Testempfänger prüfen. Druckvorschau A4 in Chrome und auf Mobilgerät prüfen.
- Testdaten entfernen bzw. Testdatenbank zurücksetzen. Erst danach Produktions-Push.

## Teststatus

Die Paketdateien wurden statisch geprüft (Python-Syntax, XML, Manifest, JavaScript, Daten- und Feldreferenzen, ausgewählte reine Python-Hilfsfunktionen). `tests/test_questionnaire.py` enthält zusätzliche Odoo-TransactionCase-Tests. Diese sind erst auf einer laufenden Odoo-19-Testinstanz ausführbar. Keine echte Odoo.sh-/Enterprise-Registry, keine installierte kundenspezifische Studio-/Payroll-Ansicht und kein Live-Mailserver waren beim Erstellen verfügbar. Keine erfolgreiche Installation oder End-to-End-Abnahme behauptet.
