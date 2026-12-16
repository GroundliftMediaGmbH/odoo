# GROUNDLIFT POS – Touch-Mengensteuerung

Odoo 19.0 / Odoo.sh · Version 19.0.1.0.3

## Update 19.0.1.0.3 – Direktbedienung

- Plus, Minus und Mülleimer geben bei gewöhnlichen, offenen Verkaufszeilen
  die gewählte Menge an Odoos native Mengenfunktion weiter, auch wenn die
  Zeilen-ID bereits numerisch ist oder Odoo eine gespeicherte Menge führt.
  Das numerische Eingabefenster bleibt nur bei normalen Ziffernblockaktionen
  bzw. besonderen Positionen bestehen. Keine Abschaltung der Odoo-Restriktion.
- Bereits gespeicherte Mengen werden über Odoos eigene negative
  Korrekturzeilen reduziert; der ursprüngliche Eintrag bleibt für die
  Storno-Historie erhalten. Wiederholte Plus-/Minus-Aktionen berücksichtigen
  die bestehende Korrekturzeile. Noch nicht gespeicherte Positionen lassen sich
  direkt vollständig entfernen. Bereits an Vorbereitung/Küche übermittelte
  Zeilen und Sonderpositionen behalten ihre bisherige native Behandlung.
- Direkt unter dem Ziffernblock erscheint **Stornieren**. Es handelt sich
  ausschließlich um die Stornierung der aktuell offenen Bestellung über
  `pos.onDeleteOrder`, nicht um eine Erstattung bezahlter Bons. Die native
  Rollenprüfung (kein Minimal-Kassierer), Bestätigung und Synchronisation
  bleiben bestehen. Die bisherige Menüaktion bleibt als Alternative verfügbar.
- Trinkgeld erscheint als erstes Element der Zahlungsarten im nativen
  Zahlungsbildschirm (Desktop und Mobil). Die ursprüngliche Aktion, die
  Anzeige des Trinkgeldbetrags und die Kassenkonfiguration bleiben erhalten;
  keine Änderung an Trinkgeldberechnung oder Zahlungsabwicklung.
- Deutsche Übersetzungen für die neuen Texte liegen in `i18n/de.po`.
- Keine neuen Abhängigkeiten, Felder oder Datenmigrationen.

**Lokale Tests:** `node tests/check.cjs` sowie optional
`node tests/check.cjs /pfad/zu/odoo/addons/point_of_sale/static/src/app/screens/product_screen/order_summary/order_summary.js`.
Der zweite Test prüft die Erweiterung mit der echten öffentlichen Odoo-19.0-
Mengenlogik und simulierten POS-Datensätzen. Beide Tests wurden erfolgreich
ausgeführt. XML-XPaths wurden gegen die Odoo-19.0-Vorlagen geprüft.
Auf Staging mit tatsächlicher Fiskalisierung/TSE, gespeicherten Bestellungen,
vorbereiteten Positionen und Zahlungen verifizieren; keine Live-Abnahme
oder TSE-Zertifizierungsprüfung durchgeführt.


## Update 19.0.1.0.2 – Mengen-Dialog in fiskalisierten Kassen

Bei aktivem `disallowLineQuantityChange()` ignoriert Odoo den Ziffernblockwert und öffnet einen Dialog. Für normale, noch nicht gespeicherte Verkaufspositionen (lokale ID, savedQuantity=0, keine Vorbereitung oder Stornoreferenz) liefert das Modul jetzt die bereits durch den Touch-Button gewählte Menge an `updateQuantityNumber()`, dieselbe native Methode wie nach Dialogbestätigung. Der Aufruf bleibt innerhalb von `updateSelectedOrderline()`; die Restriktion selbst wird nicht abgeschaltet. Für gespeicherte, gesendete oder spezielle Positionen bleibt der native Dialog erhalten. Es werden keine fiskalischen Daten direkt geändert. Die TSE-Zertifizierung des angepassten Systems wurde nicht geprüft.

Alle drei Buttons setzen explizit den Mengenmodus; Preis und Rabatt können nicht versehentlich über diese Buttons bearbeitet werden. Der Stylefix bleibt unverändert. Normale Ziffernblockeingaben behalten den bisherigen Dialog. Keine Änderungen an der Produktgruppierung oder Preislogik.

Zusätzlicher Abnahmetest: Mit derselben Fiskalisierung wie in Production ein frisches Getränk hinzufügen, Plus/Minus/Mülleimer testen, danach mit gespeicherter Tischbestellung und Storno wiederholen. Prüfen, dass der normale Ziffernblock bei fiskalisierten Kassen weiterhin seinen Dialog öffnet und die TSE-Aufzeichnung korrekt bleibt.

## Update 19.0.1.0.1 – Stilkompilierung

Das frühere SCSS enthielt `min(8rem, 100%)`, das je nach Sass-Compiler als Sass-Funktion mit inkompatiblen Einheiten ausgewertet werden kann. Die Gestaltung wird jetzt als eigenständige reine CSS-Datei im POS-Asset-Bundle geladen. Die alte SCSS-Datei ist absichtlich leer, damit auch beim Überschreiben des Ordners über GitHub keine alte fehlerhafte Regel übrig bleibt. JavaScript und XML sind unverändert.

Bei installiertem Modul: gesamten Ordner im bestehenden GitHub-Pfad überschreiben, inklusive der neuen CSS-Datei und des Manifests. Nach erfolgreichem Staging-Build das installierte Modul über Apps aktualisieren (nicht deinstallieren). POS neu öffnen und mit Strg+F5 neu laden. Falls alte Assets weiterhin angezeigt werden, im Entwicklermodus die Asset-Bundles neu generieren und den POS erneut öffnen. Keine ungesicherten Offline-Bestellungen durch Löschen von Browserdaten gefährden.

## Installation

1. ZIP entpacken und den gesamten Ordner `gl_pos_line_touch_controls` in das Addon-Verzeichnis des Odoo.sh-GitHub-Repositories übernehmen. Nicht nur das ZIP hochladen. Der Ordner muss direkt `__manifest__.py` enthalten.
2. Commit/Push zunächst in den Staging-Branch, Build prüfen.
3. In Odoo den Entwicklermodus aktivieren, Apps > App-Liste aktualisieren. Ggf. den Filter „Apps“ entfernen und nach `GROUNDLIFT POS` bzw. `gl_pos_line_touch_controls` suchen. Modul installieren.
4. POS neu öffnen und ggf. Browser mit Strg+F5 neu laden. Keine lokalen Browserdaten löschen, solange ungesicherte Offline-Bestellungen existieren.

## Bedienung

- Minus: Menge der angeklickten Position um 1 reduzieren. Bei 1 oder weniger wird die Position entfernt.
- Plus: Menge um 1 erhöhen.
- Roter Mülleimer: komplette Position entfernen, ohne zusätzliche Bestätigung bei normalen Positionen.
- Es ist nicht erforderlich, die Position vorher zu markieren. Die Aktion setzt den normalen Mengenmodus, nicht Preis oder Rabatt.
- Buttons sind 44 × 44 CSS-Pixel groß. Bei schmalen Kassenansichten können sie auf die nächste Zeile umbrechen.
- Die Funktionen verwenden den normalen Odoo-Ziffernblock-Einstiegspunkt `OrderSummary.updateSelectedOrderline`; die Odoo-Preisberechnung wird nicht ersetzt. Andere Module können die Bearbeitung weiterhin einschränken.
- Wenn Odoo die direkte Mengenänderung einschränkt, wird bei gewöhnlichen offenen Positionen (auch synchronisierten Entwürfen) die bereits gewählte Menge an die native Mengenfunktion geliefert. Bei vorbereiteten oder komplexen Sonderpositionen gilt weiterhin die native Behandlung. Bei Eventregistrierungen, Trinkgeld, Prämien-/Rabattzeilen, Retouren und Seriennummern sind Plus/Minus vorsorglich deaktiviert. Kombi-Unterzeilen werden über die Hauptposition bearbeitet. Löschen bleibt der nativen Odoo-Logik überlassen.
- Keine Backend-Felder, keine Änderung an Steuern, Zahlungsarten, Zahlungslogik, Kassenabrechnung oder Produktkarten; die Position des Trinkgeldbuttons ist reine UI.

## Staging-Abnahmetest

1. Zwei verschiedene Getränke in einen Direktverkauf legen. Andere Zeile auswählen und auf Plus des ersten Getränks drücken: ausschließlich das erste Getränk wird erhöht.
2. Mehrfach Plus und Minus antippen; Zeilenmenge, Preis, Steuern, Gesamtsumme und Produktkachel-Mengenzähler vergleichen.
3. Minus bei Menge 1: Position verschwindet. Mülleimer bei Menge > 1: ganze Position verschwindet. Mülleimer bei letzter Position: Warenkorb wird leer.
4. Preis-/Rabattmodus wählen, dann Plus: Menge ändert sich, nicht Rabatt oder eingegebener Preis. Mengenabhängige Preislisten bleiben aktiv.
5. Tischbestellung speichern, wieder öffnen, Mengen ändern/löschen, erneut öffnen und Synchronisation sowie etwaige Küchenstornos prüfen.
6. Mit realem Kassiererprofil, insbesondere eingeschränkten Berechtigungen, testen. Eventticket und ggf. Kombis testen. Prüfen, dass ein kurzer oder langer Druck auf einen Button nicht den Produkteditor öffnet.
7. Normale Kassenbons, Kundendisplay, Produktkacheln und Zahlung prüfen. Tablet und Mobilansicht testen.

## Technischer Stand

Die Importpfade, Asset-Bundle, Slot-Integration und native Methoden sind anhand des öffentlichen Odoo-19.0-Quelltexts abgestimmt. Eine Ausführung auf der konkreten GROUNDLIFT-Odoo.sh-Instanz ist nicht Teil dieses Pakets. Vor Produktion auf Staging testen, insbesondere vorhandene Preis- und POS-Anpassungen.
