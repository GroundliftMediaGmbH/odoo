# Groundlift Event Sync für Odoo SH 19

Dieses Modul tut drei Dinge:

1. Sobald eine Veranstaltung in die Odoo-Stufe **Announced / Angekündigt** geschoben wird, wird die externe Groundlift-Eventliste neu exportiert.
2. Sobald eine angekündigte Veranstaltung abgelaufen ist, verschwindet sie **am Folgetag ab 06:00 Uhr** aus dem Export.
3. Gleichzeitig wird sie automatisch in die Odoo-Stufe **Abrechnung** verschoben. Wenn diese Stufe noch nicht existiert, legt das Modul sie selbst an.

## Was exportiert wird

Das Modul exportiert zwei Dateien per SFTP auf Hetzner:

- `events-public-snippet.html` → SEO-freundlicher HTML-Snippet mit echten Event-Karten
- `events-cache.json` → JSON-Fallback / Debug-Datei

## Wichtiger Hinweis zu Odoo.sh

Odoo dokumentiert selbst, dass `ir.cron` auf Odoo.sh **nicht sekundengenau** läuft und generell nur auf **Best-Effort-Basis** ausgeführt wird. Erwartet also bitte nicht exakt 06:00:00, sondern eher **ca. 06:00 bis 06:05**. Deshalb läuft der Cron alle 5 Minuten. Das ist auf Odoo.sh der sinnvolle Weg.

## Manuell anzulegende Systemparameter

Die folgenden Werte bitte in **Einstellungen → Technisch → Parameter → Systemparameter** anlegen:

- `groundlift_event_sync.enabled` = `True`
- `groundlift_event_sync.timezone` = `Europe/Berlin`
- `groundlift_event_sync.expire_hour` = `6`
- `groundlift_event_sync.sftp_host` = `BEISPIELSERVER`
- `groundlift_event_sync.sftp_port` = `BEISPIELPORT`
- `groundlift_event_sync.sftp_username` = `BEISPIELBENUTZERNAME`
- `groundlift_event_sync.sftp_password` = `BEISPIELPASSWORT`
- `groundlift_event_sync.remote_snippet_path` = `/public_html/includes/events-public-snippet.html`
- `groundlift_event_sync.remote_json_path` = `/public_html/events-cache.json`
- `groundlift_event_sync.booked_stage_aliases` = `Booked|Gebucht`
- `groundlift_event_sync.announced_stage_aliases` = `Announced|Angekündigt`
- `groundlift_event_sync.billing_stage_aliases` = `Abrechnung|Billing`


## Schutz vor Überschreiben durch Staging/Development

Ab Version `19.0.1.0.3` wird der SFTP-Export auf Odoo.sh standardmäßig nur ausgeführt,
wenn die Umgebungsvariable `ODOO_STAGE` den Wert `production` hat. Dadurch können
Staging- oder Development-Datenbanken, die als Kopie der Production dieselben
Systemparameter und SFTP-Zielpfade enthalten, die Live-Dateien auf Hetzner nicht mehr
überschreiben.

Nur für bewusst getrennte Testziele kann optional gesetzt werden:

- `groundlift_event_sync.allow_non_production` = `True`

Dabei müssen zwingend andere `remote_snippet_path`- und `remote_json_path`-Werte verwendet werden.

## Python-Abhängigkeit

Im Root eures Custom-Repositories braucht ihr zusätzlich eine `requirements.txt` mit:

```txt
paramiko>=3.4,<4
```

## Felder auf der Veranstaltung

Das Modul ergänzt jede Veranstaltung um einen Tab **Groundlift Website** mit:

- Auf Groundlift-Website anzeigen
- Externes Eventbild
- Externe Ticket-URL
- Kategorie
- Filterkategorie
- Venue-Text
- Export-Reihenfolge
- Nutzung des bestehenden Studio-Felds `x_studio_event_kurzbeschreibung` als Kurzbeschreibung auf der Event-Kachel (zwischen Beginn und Überschrift)

## SEO-Empfehlung

Nicht mehr per JavaScript im Browser nachladen, sondern auf Hetzner **serverseitig** den exportierten HTML-Snippet in die Seite einbinden. Dafür gibt es in diesem Paket eine vorbereitete `public-events.php`.



## Version 19.0.1.0.4 – feste Exportsprache

Odoo 19 speichert den Veranstaltungstitel `event.event.name` als übersetzbares Feld.
Der manuelle Button läuft in der Sprache des angemeldeten Benutzers, ein Cronjob kann
hingegen in einer anderen Benutzersprache laufen. Dadurch konnte der manuelle Export
den neuen deutschen Titel schreiben und der Fünf-Minuten-Cron anschließend eine alte
Übersetzung wiederherstellen.

Alle manuellen und automatischen Exporte verwenden nun konsequent `de_DE`.
Optional kann die Sprache über den Systemparameter
`groundlift_event_sync.export_lang` geändert werden.

## Version 19.0.1.0.5 – öffentlicher Veranstaltungskalender (ICS)

Der bestehende Export schreibt zusätzlich `events.ics` per SFTP. Website-HTML,
JSON und ICS verwenden denselben Recordset aus `_groundlift_collect_public_events()`.
Keine zusätzliche Abhängigkeit, kein neuer Cron und keine PHP-Datei notwendig.

Bei unverändertem Standardziel `/public_html/events-cache.json` lautet das neue
Ziel `/public_html/events.ics`, öffentlich erreichbar unter
`https://groundlift.de/events.ics`, sobald der Export erfolgreich war und der
Webserver die Datei ausliefert. Bei einem abweichenden JSON-Dateinamen wird dessen
Basisname mit `.ics` verwendet. Ist kein JSON-Ziel eingerichtet, wird die ICS
im übergeordneten Verzeichnis des Snippet-Verzeichnisses abgelegt.

Optionale Systemparameter:

- `groundlift_event_sync.remote_ics_path`: expliziter SFTP-Zielpfad, z. B.
  `/public_html/events.ics`. Darf nicht auf eine vorhandene HTML-/JSON-Exportdatei zeigen.
- `groundlift_event_sync.calendar_default_address`: öffentliche Ersatzadresse für
  Events ohne vollständigen eigenen Veranstaltungsort. Standard: Alte Brauerei
  Stegen, Landsberger Straße 57, 82266 Inning am Ammersee, Deutschland.

Staging/Development-Builds mit gesetztem `ODOO_STAGE` erzeugen keinen ICS-Upload,
auch wenn `allow_non_production=True` gesetzt ist. Die bisherige Website-Exportlogik
bleibt davon unberührt. Außerhalb Odoo.sh greift wie bisher `enabled`.

Exportiert werden Titel, Beginn, Ende, Kurzbeschreibung, Ticketlink, öffentlicher
Veranstaltungsort und Status `CONFIRMED` (Angekündigt). Vollständige explizite
Odoo-Eventadressen werden verwendet, außer der Firmen-Standardadresse; sonst
wird der Venue-Text mit der öffentlichen Ersatzadresse kombiniert. Bitte bei
externen Veranstaltungen die öffentliche Eventadresse im Odoo-Event pflegen.
Der Kalender enthält außerdem einen Google-Maps-Suchlink. Zeiten sind gemäß
RFC 5545 in UTC kodiert, Kalender-Zeitzonenhinweis ist `Europe/Berlin` (München).
Sommer-/Winterzeit und mehrtägige Termine werden damit korrekt abgebildet.
Die Darstellung erfolgt in der Zeitzone des jeweiligen Kalenderclients.
Jeder Termin hat eine stabile UID auf Basis der Odoo-Event-ID. Die Datei enthält
nur aktuell öffentliche Veranstaltungen; zurückgezogene oder abgelaufene
Veranstaltungen werden entfernt, nicht als separate abgesagte Einträge geführt.
Ein Ausverkauft-Hinweis im Eventtitel wird übernommen; keine automatische
Ticketbestandsauswertung. Abonnentenaktualisierung und Entfernung alter Einträge
hängen vom Kalenderanbieter ab. Ein einmaliger Dateiimport aktualisiert sich nicht.

Nach GitHub-Push Modul `groundlift_event_sync` auf Version 19.0.1.0.5 aktualisieren
und in einem Event unter Groundlift Website auf „Jetzt exportieren“ klicken oder
bestehenden Cron abwarten. Die URL danach in einem privaten Browserfenster prüfen.
Hetzner sollte `.ics` als `text/calendar` ausliefern; falls nötig bei Apache in
`/public_html/.htaccess` ergänzen: `AddType text/calendar .ics`.
Bei aggressivem CDN-/Webserver-Caching den Feed davon ausnehmen bzw. kurz cachen.

Google Kalender (Web): Weitere Kalender → Per URL → HTTPS-Feed eintragen.
Apple Kalender: Neues Kalenderabonnement → HTTPS-Feed oder `webcal://groundlift.de/events.ics`.
Outlook (Web): Kalender hinzufügen → Aus dem Internet abonnieren → HTTPS-Feed.


## Version 19.0.1.0.6 – öffentlicher Kalender ohne Status

Die ICS-Datei enthält weder die Eigenschaft `STATUS` noch den zusätzlichen
Beschreibungstext „Status: Angekündigt“. Die Auswahl der öffentlichen Events
und die Statuslogik in Odoo bleiben unverändert. Die bisherige UID bleibt
erhalten. Nach dem Update den Website-Export erneut ausführen.

## Version 19.0.1.0.7 – manuelle Endphase schützen

- Nur öffentlich freigegebene, aktive, abgelaufene Veranstaltungen in
  `Angekündigt` wechseln wie bisher am Folgetag (Standard: 06:00 Uhr) automatisch
  nach `Abrechnung`. `Beendet` und `Abrechnung` haben Vorrang vor Ankündigungs-Aliasen.
- Manuelle Phasenwechsel bleiben erlaubt, auch `Abrechnung` → `Beendet` und die
  manuelle Wiedereröffnung. Bereits beendete Veranstaltungen sind ebenfalls geschützt.
  Wird eine abgelaufene Veranstaltung erneut nach `Angekündigt` verschoben, greift
  beim nächsten Lauf wieder die reguläre Abrechnungsautomatik.
- Odoo 19 hat zusätzlich die Standard-Autovacuum-Methode `_gc_mark_events_done`.
  Sie verschiebt abgelaufene Veranstaltungen aus Nicht-Endphasen in die erste
  Phase mit `pipe_end=True`. Sie wird hier für das Veranstaltungsmodell bewusst
  deaktiviert, damit ausschließlich der Groundlift-Cron den automatischen
  Phasenwechsel steuert. Das gilt auch für nicht öffentlich freigegebene Events:
  Diese werden nicht automatisch durch Odoo abgeschlossen. Die manuelle
  Standardaktion `action_set_done` und alle übrigen Autovacuum-Aufgaben bleiben
  unberührt. Die globale Autovacuum-Aktion nicht deaktivieren!
- Phasenerkennung berücksichtigt den Quellnamen und alle installierten
  Sprachversionen. Optional `groundlift_event_sync.finished_stage_aliases`
  (durch `|` getrennt) für weitere Abschlussnamen ergänzen. Standardnamen wie
  `Beendet`, `Finished`, `Ended`, `Completed`, `Done`, `Geschlossen`, `Closed`,
  `Abgeschlossen` bleiben immer geschützt, auch bei falsch gesetzten Aliasen.
- Der Cron sperrt nur für den Wechsel infrage kommende Datensätze, überspringt
  bereits gesperrte Datensätze und prüft die Voraussetzungen nach Sperrerwerb
  erneut. Manuelle Phasenänderungen werden nicht durch veraltete Cron-Daten
  überschrieben.
- Website-HTML, JSON, ICS, SFTP und das bestehende Fünf-Minuten-Intervall bleiben
  unverändert. Keine neuen Pflichtparameter oder Datenbankfelder. Keine
  automatische Korrektur von bereits zurückgeschobenen Veranstaltungen.

Installation: bestehenden Modulordner im Odoo.sh-Repository ersetzen, Build
abwarten, Apps im Entwicklermodus öffnen und `Groundlift Event Sync` aktualisieren.
Zuerst in Staging testen: vergangenes Event in `Abrechnung` nach `Beendet`
ziehen, Groundlift-Cron mehrfach ausführen und die Odoo-Autovacuum-Methode prüfen.
Ein abgelaufenes angekündigtes Event muss weiterhin nach `Abrechnung` wechseln.
Nicht öffentlich freigegebene Events bleiben in ihrer manuell gesetzten Phase.
Bei einem erneuten Rücksprung zusätzlich Datenbank-/Studio-Automatisierungen prüfen.
