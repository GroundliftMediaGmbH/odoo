# Sudhaus Main für Odoo.sh 19

Version 19.0.1.11.0, Update aufbauend auf der installierten 19.0.1.10.1 (Foyer-TV-Fix).

## Installation

1. ZIP an der Stelle entpacken, an der der Ordner `groundlift_graphics` bereits liegt. Ordner zusammenführen und gleichnamige Dateien überschreiben. Alle übrigen Dateien behalten.
2. Änderungen in Odoo.sh pushen. Nach dem Build die installierte App **Grafiken** aktualisieren. Die Modulaktualisierung legt das Standard-Preset „Konzert“ pro Unternehmen an, sofern es noch keines gibt.
3. Eine Veranstaltung im Grafikeditor öffnen und oben den Button **Getränkekarte** wählen. Fehlende Zuordnungen prüfen und das Preset speichern.

## Presets

Das Standard-Preset ist „Konzert“. Es enthält die sechs Kategorien, 46 Getränke, zwei Wein-Zwischenüberschriften, Mengen, Alkoholangaben und vorhandenen Fußnoten der bisherigen Vorlage. Bei der Erstanlage werden nur eindeutige Namens- bzw. bekannten Alias-Treffer bei aktiven verkaufbaren Odoo-Produkten verknüpft. Es werden keine Produkte angelegt und keine alten Menüpreise als Festpreise übernommen.

Nicht eindeutig zugeordnete, archivierte oder nicht mehr verkaufbare Produkte werden im Preset-Editor markiert und auf der Ausgabe bis zur korrekten Zuordnung weggelassen. Alte Zusatzstoff-, Mengen- und Alkoholangaben stammen aus der Vorlage. Diese beim Zuordnen und bei Lieferantenwechseln mit dem tatsächlichen Produkt abgleichen.

- **Preset auswählen** lädt ein vorhandenes Preset.
- **Neues Preset** beginnt mit einer leeren Karte.
- **Als Kopie bearbeiten** übernimmt die geladenen Inhalte für eine neue Karte, z. B. „Party“.
- **Produkt auswählen** sucht in den aktiven Verkaufsprodukten nach Produktname, Artikelnummer oder Barcode (Odoo-Produktsuche).
- Anzeigename und Zusatz sind frei editierbar. Ein leerer Anzeigename übernimmt den aktuellen Produktnamen. Der verkaufbare Artikel und seine Stammdaten bleiben unverändert.
- Kategorien und Zeilen können angelegt, verschoben, umsortiert oder entfernt werden. Beide Spalten werden separat bearbeitet. Zwischenüberschriften, zusätzliche Abstände und die Fußnote sind ebenfalls editierbar.
- **Für Veranstaltung verwenden** weist ein unverändertes bestehendes Preset der Veranstaltung zu.
- **Preset speichern & verwenden** speichert die Änderungen am Preset und weist es zu. Die Änderung wirkt für alle Veranstaltungen, die dieses Preset verwenden. Für eine einmalige Sonderkarte eine Kopie anlegen.

Die Veranstaltung speichert ihre Preset-Zuordnung unabhängig davon, welcher Grafikdatensatz ihrer Veranstaltung geöffnet wird. Gibt es keine Auswahl, gilt „Konzert“.

## Bruttopreise

Der Renderer verwendet den regulären Varianten-Verkaufspreis (`lst_price`) für ein Stück und die Verkaufssteuern der Firma. Odoo berechnet den inklusiven Preis, berücksichtigt also auch bereits enthaltene Mehrwertsteuer. Die Währung entspricht der Produktwährung. POS-Preislisten, Rabatte, kundenspezifische Konditionen und Fiskalpositionen werden für diese Karte nicht verwendet. Produkte und Preise werden durch den Grafikeditor nicht verändert.

Die fertige Getränkekarte ist eine serverseitig gerenderte PNG-Ebene in der nativen Vorlagengröße 1922 × 1080. Der Originalhintergrund, DRINKS-Schriftzug und Trennstrich bleiben pixelgenau erhalten. Die Texte werden mit Roboto in den vermessenen zwei Spalten neu gerendert. Längere Texte und umfangreichere Karten passen sich an den verfügbaren Platz an. Der Grafikeditor verwendet diese Ebene auch für den JPG-Export. Bereits heruntergeladene JPGs bleiben Momentaufnahmen; im Editor beim erneuten Speichern oder Herunterladen werden die aktuellen Preise verwendet.

## Öffentlicher Bildschirm

[https://groundlift.odoo.com/sudhausmain](https://groundlift.odoo.com/sudhausmain)

Alternativ **Grafiken → Sudhaus Main** aufrufen. Kein Login und keine zusätzlichen URL-Parameter nötig.

- Tagesauswahl, Veröffentlichungsregeln, Mitternachtswechsel und 15-Sekunden-Rotation entsprechen Foyer Eingang.
- Falls vorhanden, wird die linke Seite der neuesten gespeicherten Sudhaus-Main-Grafik verwendet. Der rechte Bereich wird bei jedem Preis- oder Presetwechsel mit der aktuell erzeugten Karte ersetzt. Auch wenn der Grafikeditor nicht geöffnet ist.
- Ohne fertige Sudhaus-Main-Grafik entsteht links eine Ersatzanzeige mit öffentlichem Veranstaltungsbild, Logo, Datum, Beginn, Titel, Kategorie, Ticketpreis und gegebenenfalls Ausverkauft-Banner. Bild und Veranstaltungsdaten werden wie bei Foyer aus der veröffentlichten Eventseite und Odoo übernommen.
- Ohne öffentliche Veranstaltung stehen links das GROUNDLIFT-Logo und „Herzlich willkommen“, rechts das Konzert-Preset. Bei Verbindungsverlust wird das zuletzt gültige Programm längstens fünf Minuten bzw. bis zum Tageswechsel beibehalten, anschließend der neutrale Bildschirm angezeigt.
- Prüfung des Programms etwa alle 60 Sekunden. Eine aktualisierte Getränkekarte wird automatisch geladen. Eine Canvas-Fläche skaliert das komplette Motiv proportional, auch auf älteren TV-Browsern.

## Prüfung

Im Verzeichnis `groundlift_graphics` können die Offline-JavaScript-Tests `node tests/sudhaus_regression.cjs`, `node tests/foyer_regression.cjs` und `node tests/editor_regression.cjs` ausgeführt werden. Die neuen Odoo-Integrationstests in `tests/test_sudhaus.py` sind für eine Odoo-19-Testdatenbank vorgesehen. Es werden keine neuen externen Python-Pakete benötigt. Die mitgelieferten Roboto-Schriften stehen unter der SIL Open Font License (siehe `static/src/sudhaus/fonts/OFL.txt`).
