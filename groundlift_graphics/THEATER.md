# Theater Konzert – Odoo.sh 19 · 19.0.1.12.0

## URLs

- Projektion (Vollbild, ohne Anmeldung): `https://groundlift.odoo.com/theaterkonzert`
- Steuerung (PC, Handy oder Tablet; Odoo-Anmeldung): `https://groundlift.odoo.com/theatercontrol`

Beide Seiten werden aus der App **Grafiken** über die Menüpunkte **Theater Konzert** und **Theater Steuerung** geöffnet und sind nicht im Website-Menü oder der Sitemap verlinkt. Die Anzeige und ihre API liefern `X-Robots-Tag: noindex, nofollow, noarchive`; die HTML-Seiten enthalten zusätzlich die Robots-Metaangabe. Die Steuerseite erfordert einen internen Odoo-Benutzer der Website-Firma; der POST-Befehl ist CSRF-geschützt. Beide Geräte müssen dieselbe Website/Domain verwenden.

## Bedienung

1. Auf dem Bühnenrechner die Projektions-URL öffnen und den Browser in den Vollbildmodus versetzen.
2. Auf dem Steuergerät die Steuer-URL öffnen und ggf. in Odoo anmelden.
3. **Blackout** blendet die gesamte Projektion linear über 2 Sekunden bis auf reines Schwarz ab.
4. **Grafik anzeigen** blendet sie über 2 Sekunden wieder ein.

Der Zustand wird pro Website zentral in Odoo als Systemparameter gespeichert und bleibt über Seitenneuladen, einen Odoo.sh-Workerwechsel und Tageswechsel erhalten. Ohne gesetzten Zustand ist die Grafik sichtbar. Die Projektionsseite prüft den Zustand im Normalbetrieb alle 500 ms zuzüglich Abfragezeit. Die Anzeigequittung auf der Steuerseite ist der **Sollzustand** in Odoo, keine Rückmeldung vom Projektor. Bei Netzwerkausfall hält die Projektion den zuletzt bekannten Zustand (beim ersten Laden ist sie schwarz, bis der Zustand und das Programm feststehen). Ein Befehl kann eine offline befindliche Anzeige erst nach Wiederverbindung erreichen.

## Programm

Wie bei Foyer und Sudhaus erscheint die tagesaktuelle, fertig gerenderte Grafik für jedes öffentlich freigegebene Event, hier ausschließlich mit Template-Key `theater_konzert`. Das Bild wird proportional und vollständig dargestellt. Bei mehreren Events erfolgt die Rotation alle 15 Sekunden; die automatische Aktualisierung erfolgt etwa jede Minute. Im Hintergrund läuft sie auch während des Blackouts weiter. Falls die Ausgabe fehlt oder nicht geladen werden kann, greift die bestehende Foyer-Ersatzanzeige aus öffentlichen Eventdaten; ohne Events erscheint „Herzlich willkommen“. Es gelten dieselben Veröffentlichungsregeln, Website-/Firmenzuordnungen und der Berliner Kalendertag wie bei Foyer und Sudhaus.

## Update

1. Patch-ZIP auf Ebene des GitHub-Repositorys entpacken, **Ordner zusammenführen** und die enthaltenen Dateien überschreiben. Nicht den gesamten alten Modulordner löschen.
2. Commit und Push auf den Odoo.sh-Staging-Branch.
3. Nach dem Build die installierte App **Grafiken** aktualisieren (Manifest-Version 19.0.1.12.0).
4. Anzeige und Steuerung in zwei getrennten Browsern bzw. Geräten testen; beide Buttons, das Neuladen im Blackout und das Einblenden prüfen.
5. Erst danach in Production übernehmen.

Keine zusätzlichen Module, geplanten Aktionen, Python-Pakete oder Datenbankfelder. Foyer, Sudhaus, Grafikeditor und JPG-Erstellung bleiben unverändert.

Standalone-Prüfung: `node tests/theater_regression.cjs`. Die Odoo-Integrationstests in `tests/test_theater.py` benötigen eine Odoo-19-Testdatenbank.
