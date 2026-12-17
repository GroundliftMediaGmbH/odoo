# Foyer Eingang für Odoo.sh 19

Die öffentliche Anzeige öffnet sich nach dem Update unter
[https://groundlift.odoo.com/foyer](https://groundlift.odoo.com/foyer).
In Odoo führt **Grafiken → Foyer Eingang** zur selben Seite.

## Update auf 19.0.1.10.0

1. Das Update enthält die Änderungen zur Version 19.0.1.9.1. Das ZIP dort entpacken, wo der Ordner `groundlift_graphics` bereits liegt. Die Ordner zusammenführen und gleichnamige Dateien überschreiben. Alle übrigen Dateien behalten.
2. Die Änderungen auf den gewünschten Odoo.sh-Branch übertragen und nach dem Build die installierte App **Grafiken** aktualisieren.
3. Auf dem Bildschirm die feste Adresse im Vollbild öffnen. Ein Browser mit aktiviertem JavaScript genügt. Anmeldung, URL-Parameter und manuelles Neuladen entfallen.

Der bisherige Grafikeditor, die Veranstaltungssynchronisierung und die PHP-Seite bleiben unverändert. Es gibt keine zusätzlichen Python-Pakete, Systemparameter oder geplanten Aktionen einzurichten.

## Welche Grafik erscheint?

- Die Anzeige berücksichtigt den **Starttag in Europe/Berlin** von 00:00 Uhr bis Mitternacht. Auch nach Beginn bleibt das Motiv für diesen Kalendertag sichtbar.
- Es gelten die aktive Firma und Website der öffentlichen Seite. Das Event muss aktiv, veröffentlicht und öffentlich sichtbar sein. Wenn Groundlift Event Sync installiert ist, gelten zusätzlich dessen Freigabe und Phase **Angekündigt**.
- Für jedes Event hat die neueste fertige Ausgabe **Foyer Eingang** aus einem aktiven Grafikdatensatz Vorrang. Sie erscheint vollständig und unverändert. Eine neue Ausgabe ersetzt sie automatisch.
- Bei mehreren Veranstaltungen werden die Motive nach Beginn sortiert und jeweils 15 Sekunden angezeigt. Ohne öffentliches Event erscheint das GROUNDLIFT-Logo mit „Herzlich willkommen“.
- Die Seite prüft das Programm etwa einmal pro Minute. Bei kurzen Verbindungsproblemen bleibt das letzte geladene Programm bis zu fünf Minuten sichtbar, längstens bis Mitternacht. Die Seite versucht selbstständig, die Verbindung wiederherzustellen.

## Ersatzanzeige

Wenn eine fertige Ausgabe fehlt oder nicht geladen werden kann, setzt der Browser die Ersatzgrafik direkt für den Bildschirm zusammen. Sie wird nicht im Grafikeditor gespeichert.

Die Anzeige gleicht die öffentlichen Karten von [Events & Tickets](https://groundlift.de/public-events.php) anhand von Beginn und Event-ID oder eindeutigem Titel ab. Bild, Titel und Kategorie stammen aus der passenden Karte. Bei fehlender Zuordnung oder einem Ausfall der Website dienen die öffentlichen Veranstaltungsdaten aus Odoo als Ersatz. Fehlt auch das Foto, bleiben die Angaben vor dem GROUNDLIFT-Hintergrund lesbar.

- **Beginn** entspricht der Ortszeit in Stegen.
- **Tickets** zeigt den niedrigsten positiven Bruttopreis aus der Grafik-App. Bei mehreren Preisstufen steht „ab“ vor dem Betrag. Kostenlose Zusatzkarten verändern den Preis nicht. Alternativ wird ein strukturierter Europreis der Eventkarte verwendet. Bei ausschließlich kostenlosen Tickets ohne externen Ticketlink steht „Eintritt frei“, bei unbekanntem Preis „Auf Anfrage“.
- Das rote **AUSVERKAUFT**-Banner erscheint auf der Ersatzgrafik bei entsprechendem öffentlichen Hinweis oder ausgeschöpfter Kapazität. Bei einzelnen Ticketkontingenten zählen vorrangig die kostenpflichtigen Varianten. Eine unbegrenzte Variante gilt nicht allein wegen einer Restplatzanzeige von null als ausverkauft.

## Funktionsprüfung

Im privaten Browserfenster `/foyer` öffnen und mit dem Tagesprogramm vergleichen. Bei Bedarf in einer Testdatenbank eine fertige Ausgabe speichern und den automatischen Wechsel von der Ersatzgrafik beobachten. Für lokale Ablaufprüfungen im Modulordner `node tests/foyer_regression.cjs` ausführen. Die Odoo-Tests in `tests/test_foyer.py` verwenden eine Testdatenbank.
