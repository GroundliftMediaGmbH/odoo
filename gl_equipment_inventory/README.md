# GROUNDLIFT Inventar & DGUV V3
Odoo 19.0 / Odoo.sh · Version 19.0.1.0.2

## Update 19.0.1.0.2 – HTTP-500-Fix
- Mobile App und Dauer-Scanner verwenden dieselbe geschützte Route `/gl-inventar`. Die HTML-Hülle wird nun direkt über `request.make_response` ausgeliefert, ohne QWeb-/Website-Rendering und ohne nachträgliche Mutation der Response.
- Anmeldung, Gruppenprüfung, CSRF, Noindex und Cache-Schutz bleiben erhalten. Die bisherige QWeb-View bleibt aus Kompatibilitätsgründen im Modul, wird aber nicht mehr verwendet.
- Modulordner ersetzen, auf Staging deployen und Modul aktualisieren. Nicht deinstallieren. Anschließend `/gl-inventar` und `/gl-inventar#kiosk` testen. Falls weiter HTTP 500 auftritt, in Odoo.sh → Staging → Logs den vollständigen Python-Traceback des GET-Aufrufs kopieren. Die tatsächliche Ausnahme auf Staging wurde nicht bereitgestellt.

## Installation
1. ZIP entpacken und den gesamten Ordner `gl_equipment_inventory` in das Addons-Verzeichnis eures Odoo.sh-GitHub-Repositories kopieren (nicht das ZIP selbst). Auf Staging committen/pushen.
2. Nach erfolgreichem Build: Entwickler-Modus → Apps → App-Liste aktualisieren → „GROUNDLIFT Inventar & DGUV V3“ installieren.
3. Einstellungen → Benutzer & Unternehmen → Benutzer. Unter GROUNDLIFT Inventar Rechte vergeben. Für Backend-Benutzer zusätzlich den normalen internen Odoo-Benutzertyp verwenden. Das getrennte Recht „Elektrische Prüfungen / Prüfperson“ nur fachlich qualifizierten Personen geben. Die Rollen sind nicht automatisch an jeden Mitarbeiter vergeben.
4. Über „GL Inventar“ im Backend oder `https://EURE-ODOO-DOMAIN/gl-inventar` öffnen. Login über Odoo (E-Mail/Benutzername und Passwort bzw. konfigurierte Anmeldung). Bestehende Website-Redirects dürfen `/gl-inventar`, `/gl-inventar/api`, `/gl-inventar/image/...`, `/web/login` und `/web/static/...` nicht umleiten. Kein Eingriff in POS, Event-, Lagerbestands- oder öffentliche Website-Module.

## Rechte
- Scanner / Lesen: Nur lesender Zugriff auf Gegenstände/Standorte; kein Prüfprotokoll, keine Änderungen. Für Lager-Tablet eigenes Konto, keine Administratorrechte. Die Scanner-Oberfläche zeigt den letzten Prüfstatus, sofern vorhanden.
- Mitarbeiter / Erfassen: Gegenstände erfassen/ändern, Standorte anlegen, Prüfprotokolle lesen. Keine Änderung bestehender Standortstammdaten.
- Inventarverwaltung: Backend und zentrale Standortpflege, Mehrfachzuweisung. Prüfabschluss ist nicht automatisch enthalten.
- Prüfperson: Prüfungen erfassen und abschließen; zusätzlich Mitarbeiterrechte. Unabhängige Berechtigung für normale Benutzer, nur an fachlich geeignete Benutzer vergeben.
- Odoo-Systemadministratoren (`base.group_system`) erben automatisch Inventarverwaltung und Prüfperson und damit alle vier App-Gruppen. Dies gilt bei Installation und Modulaktualisierung für bestehende und zukünftige Administratoren. Die technische Berechtigung ersetzt keine fachliche Prüfqualifikation. Firmenregeln und unveränderliche abgeschlossene Prüfprotokolle bleiben bestehen.
- Update von 19.0.1.0.0: Bestehenden Modulordner im Repository ersetzen, Version 19.0.1.0.1 auf Staging deployen und das installierte Modul aktualisieren (nicht deinstallieren). Anschließend die Browserseite neu laden bzw. neu anmelden. Keine manuelle Rollenvergabe für Systemadministratoren erforderlich.
- Firmenbezogene Datensatzregeln auf Gegenständen, Standorten und Prüfungen. Codes sind datenbankweit eindeutig und case-sensitive, führende Nullen bleiben erhalten; Leerraum außen wird entfernt. Ein Hersteller-EAN auf mehreren gleichen Geräten eignet sich nicht als individueller Inventarcode. QR-Inhalte werden als Text behandelt, nicht als URL aufgerufen.

## Betrieb
- Mobile App: Gegenstand erfassen → eindeutigen individuellen QR/Barcode scannen oder manuell eingeben → bis zu drei Fotos → vorhandenen Standort auswählen oder Standort inkl. Foto anlegen → speichern. Fotos sind optional, um auch bestehende Inventarlisten importieren zu können. Webbilder werden lokal komprimiert und serverseitig als JPEG neu kodiert.
- Standortwechsel: Gegenstand öffnen → Bearbeiten → Lagerplatz/Fest verbaut → Standort wählen. Ein Wechsel ohne passende Standortzuordnung entfernt die alte Zuordnung. Gleichnamige Gegenstände sind ausdrücklich erlaubt. Einen einmal vergebenen Inventarcode oder Prüfcode nicht ändern oder wiederverwenden; falsche Inventareinträge archivieren und neu anlegen. Archivierte Gegenstände werden beim Scan als solche angezeigt.
- Backend: Gegenstände filtern/gruppieren, mehrere Zeilen markieren → Aktionen → Gemeinsamen Standort zuweisen → Zielstandort wählen. Der Standorttyp wird automatisch übernommen. Bestehende Standortfotos können zentral in „Standorte“ geändert werden. Firmenübergreifende Zuordnungen sind nicht erlaubt.
- Lagerplatz finden: Kamera oder Code-Eingabe. Dauer-Scanner: `https://EURE-ODOO-DOMAIN/gl-inventar#kiosk`, eigenes Konto anmelden, Kamera erlauben und bei Bedarf Kamera auswählen; der Scan läuft fortlaufend, neue Codes ersetzen das Standortbild. Wiederholte Sichtbarkeit desselben Codes wird entprellt. Vollbild und Wake Lock sind browserabhängig. Beim Sperren/Neustart bzw. abgelaufener Sitzung erneut öffnen/anmelden. Browser muss aktiv bleiben. USB/Bluetooth-HID-Scanner mit Enter-Suffix werden unterstützt. Externe Webcam muss als Browser-Kamera verfügbar sein. Keine Bilder des Kamera-Livestreams werden an den Server geschickt.
- Kamera: HTTPS erforderlich; Kamera-Berechtigung im Betriebssystem/Browser erteilen. Native BarcodeDetection, andernfalls Odoo-eigene lokale ZXing-Bibliothek unter `/web/static/lib/zxing-library/zxing-library.js`. Kein CDN oder externer Scan-Dienst. Insbesondere Android Chrome, iOS Safari und Desktop Chrome/Edge im Staging mit tatsächlicher Hardware prüfen. HEIC-Dateien ggf. über Kamerakompatibilitätsmodus JPEG verwenden.
- Datenschutz: Login, Rollen, CSRF, private/no-store, X-Robots-Tag und Robots-Meta; keine Sitemap-/Menüeinträge auf der öffentlichen Website. Geschützte URLs können theoretisch als URL ohne Inhalt in Suchmaschinen auftauchen, wenn Dritte sie verlinken; Inhalte sind nicht öffentlich abrufbar. Auf der Reverse-Proxy-/öffentlichen Website-Schicht bei Bedarf zusätzliche Noindex-Regeln für diese URLs hinterlegen. Fotos und Prüfprotokolle werden in Odoo gespeichert und gehören zur Odoo-Datensicherung.

## DGUV V3
Das Modul ist ein Dokumentationswerkzeug, kein Prüfgerät und keine automatische Normkonformitätsbescheinigung. Prüfperson legt Prüfumfang, Grenzwerte, Messverfahren, Prüfnorm samt Ausgabe, Prüffristen und Gesamtbeurteilung objektbezogen fest. Vorgeschlagene Messzeilen umfassen PE-Widerstand, Isolation, Schutzleiter-/Berührungs-/Differenzstrom und SELV/PELV-Ausgangsspannung, zusätzlich bei festen Einbauorten Vorschläge für Schleifenimpedanz, RCD etc. Der Einbauort alleine bestimmt nicht die elektrische Klassifizierung. Zeilen können mehrfach ergänzt bzw. angepasst werden, z. B. für verschiedene Messpunkte, Stromkreise oder Polaritäten. Messwerte als Text erlauben auch `>200`, `OL`, Dezimalkomma etc. Nicht anwendbare Schritte begründen. Es werden bewusst keine pauschalen Grenzwerte oder Prüffristen vorgegeben.
- Elektrischer Gegenstand → DGUV V3 / Prüfhistorie → Neue Prüfung. Prüfanlass, Norm, Schutzklasse, Messgerät, Kalibrierstatus, Prüfort, Sicht-/Funktionsprüfung, Messwerte, Grenzwerte, Verfahren, Bewertung, Maßnahmen, Prüffrist; optional eigener eindeutiger Prüfplakettencode.
- Entwurf speichern oder verbindlich abschließen. Abschluss prüft Vollständigkeit und einfache Widersprüche, nicht die fachliche Richtigkeit. Prüferkonto, Zeit und Gegenstandsdaten werden festgehalten. Abgeschlossene Prüfungen und Messzeilen sind über die App/ORM unveränderlich; keine kryptografische Signatur, keine qualifizierte elektronische Signatur, kein extern manipulationssicheres Archiv. Historie enthält auch Entwürfe. Neuen Prüfvorgang als neuen Datensatz anlegen. Browser-Druck/PDF über abgeschlossene Prüfseite möglich. Bei Nichtbestehen wird der Status angezeigt; die organisatorische Außerbetriebnahme muss separat erfolgen.
- Hinweise: DGUV Information 203-070 (ortsveränderlich), DGUV Information 203-072 (ortsfest), BetrSichV/TRBS 1201/1203; für geeignete Geräte DIN EN 50678 bzw. 50699, bei Anlagen weitere einschlägige Normen.
  - https://publikationen.dguv.de/regelwerk/dguv-informationen/246/wiederkehrende-pruefungen-ortsveraenderlicher-elektrischer-betriebsmittel-fachwissen-fuer-pruefpersonen
  - https://www.komnet.nrw.de/_sitetools/dialog/44085
  - https://www.bghm.de/arbeitsschuetzer/themen/elektrotechnik/faqs-elektrotechnik

## Abnahme auf Staging
Statische Python-/JS-Syntax und XML-Wohlgeformtheit geprüft; keine laufende Odoo-19-Instanz/Hardware in der Entwicklungsumgebung. Die mitgelieferten Odoo-TransactionCases sind nicht ausgeführt. Vor Production bitte durchführen:
1. Modul installieren, Benutzerrollen einzeln prüfen, nicht eingeloggt und ohne Rolle URL/API/Bilder aufrufen (keine Inhalte).
2. Zwei gleichnamige Gegenstände mit verschiedenen Codes erfassen, doppelten Code ablehnen; Fotos ansehen.
3. Beide im Backend gemeinsam verschieben; anschließend mit Kamera Lagerplatz finden; Einbau/Lager-Wechsel prüfen.
4. Prüfer: Entwurf, vollständiger Abschluss, zweiter Prüfvorgang, unveränderliche alte Prüfung und Prüfplakettenscan; fehlende Werte und Widersprüche ablehnen.
5. Tablet/Webcam: QR, Code 128, tatsächliche verwendete Barcodes, Kamerawahl, kontinuierliche Folge-Scans, Wiederanmeldung, WLAN-Ausfall; optional HID-Scanner.
6. Multi-Company-Test (falls eingesetzt), Rechte und Backup/Restore. Vor Einsatz Prüfprotokoll durch verantwortliche Elektrofachkraft freigeben lassen.

Odoo-Tests (separate Testdatenbank): `odoo-bin -d TESTDB -i gl_equipment_inventory --test-enable --test-tags /gl_equipment_inventory --stop-after-init`.
