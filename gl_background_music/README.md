# Hintergrundmusik – 19.0.1.0.9

Update des bestehenden Moduls `gl_background_music`, keine Neuinstallation.

* Sudhaus-Zubereitungsdisplay `/pos_preparation_display/web?display_id=1`: grüner Musik-Button für angemeldete Benutzer mit bestehender Musikberechtigung. Auf breiten Displays oben links, bei <=1350 CSS-Pixeln unten rechts.
* Ziel `/hintergrundmusik`: touchfreundlicher Player. Rücksprung zum Sudhaus in dieser Ansicht und im regulären Odoo-Player. Navigation im selben Browser-Tab.
* Bei laufendem Fade oder einer blockierenden Player-Aktion bleibt der neue Rücksprung vorübergehend deaktiviert. Die Wiedergabe am Windows-PC ist vom Browser unabhängig.
* Die Display-ID 1 ist absichtlich auf das Sudhaus aus der gelieferten URL beschränkt. Keine weiteren Displays werden verändert. Bei anderer ID müssen die Konstanten in `models/preparation_navigation.py`, `static/src/preparation_navigation.js`, `static/src/music.js` und `static/src/tablet.js` angepasst werden.
* Keine neuen Zugriffsrechte, keine Änderungen an POS-Bestellungen, Spotify-Konfiguration oder bestehenden Datensätzen. Keine Abhängigkeit von internen Enterprise-OWL-Templates.

## Odoo.sh
Bestehenden Ordner vollständig aktualisieren, commit/push auf Staging, App **Hintergrundmusik** aktualisieren. Beide Seiten neu laden (Strg+F5). Auf Staging beide Wechsel, offene Bestellungen und laufende Musikwiedergabe prüfen. Erst dann Production.

## Prüfgrenze
Python/XML/JS und Paketstruktur wurden statisch geprüft; kein Zugriff auf eine laufende Odoo-19-Enterprise-Instanz für Integrationstest. Die Position der Schaltfläche ist anhand des gelieferten Screenshots festgelegt.
