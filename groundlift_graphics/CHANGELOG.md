## 19.0.1.9.1 – Hotfix: flüssige Bearbeitung und Odoo-19-Zugriffsprüfung
- Autosave sperrt den Arbeitsbereich nicht mehr. Parameter werden separat im 10-Sekunden-Takt nach kurzer Bearbeitungspause gespeichert; JPG-Ausgaben folgen in einer längeren Ruhephase. Die Oberfläche bleibt auch während des RPC aktiv.
- JPG-Export gibt zwischen Formaten und PNG-Assets Zeit an den Browser zurück, kodiert asynchron per Canvas.toBlob und gibt temporäre Canvas-Speicher frei. Beginnt eine neue Bearbeitung, wird der alte Renderdurchlauf vor dem Upload verworfen. Änderungen während einer bereits laufenden Übertragung bleiben als ungespeichert erkennbar.
- Ein Marker im bestehenden editor_state-JSON hält ausstehende JPG-Aktualisierungen über das erneute Öffnen hinweg fest. Unveränderte Quellbild-Binärdaten werden nicht erneut übertragen. Manuelles Speichern, Download und reguläres Verlassen behalten die vollständige Ausgabeaktualisierung bei; bei Fehlern bleibt der Editor geöffnet.
- Alle vier Paare aus check_access_rights/check_access_rule durch check_access ersetzt (Odoo 19), ohne Rechte zu erweitern. Asset-Versionsparameter aktualisiert.
- Regressionstests für die zweistufige Speicherung, Bearbeitung während eines RPC/Renderlaufs, Abbruch veralteter JPG-Exporte und persistente ausstehende JPG-Aktualisierung ergänzt. Keine Änderungen an Layout, Farbgebung, Preisen oder bestehenden Standards.

## 19.0.1.9.0 – Persistenz, Formatstandards, Farbkontrast und Bruttopreis
- Neue Grafiken übernehmen beim Anlegen einen vollständigen, unabhängigen Snapshot der aktuellen Odoo-Standards. Bestehende Grafiken werden nicht mehr mit später geänderten Standards zusammengeführt. Nullwerte, bewusst zurückgesetzte Einstellungen und leere Textfelder bleiben erhalten. Kein Löschen oder Überschreiben der bestehenden Odoo-Standards beim Upgrade.
- Formatstandard speichert die tatsächlich sichtbare Bildtransformation (X/Y, Zoom, Drehung). Gleiche globale Standardtransformationen bleiben verknüpft; abweichende Formatstandards werden individuell übernommen. Explizites Laden eines Standards verändert nur das ausgewählte Format. Bildbearbeitungsmodus folgt dem tatsächlich gespeicherten Zustand jedes Formats; bei Wechsel zu Global wird dieses Format wieder mit der globalen Position verbunden.
- Vollständige Normalisierung der verschachtelten Formatparameter, inklusive aller zehn Textstile und PNG-Overrides. Letzte Text-/Overlay-Auswahl wird mitgespeichert.
- Theater-Konzert: Titel und Untertitel berücksichtigen Position, Größe, Schriftschnitt und Ausrichtung. Kurzzusammenfassung berücksichtigt die Textausrichtung. Fallback für Uhrzeit nutzt die korrekten Stile auch ohne Kategorie.
- Autosave im bisherigen 10-Sekunden-Intervall rendert und speichert alle JPG-Ausgaben gemeinsam mit den Einstellungen. Solange eine neue Grafik kein Hauptbild und keine bisherige Ausgabe hat, speichert Autosave nur die Parameter (keine leeren Social-Media-Ausgaben). Manuelles Speichern rendert auch in diesem Fall auf ausdrücklichen Wunsch. Speicheraufträge werden serialisiert, laufende Dateiuploads und QR-Berechnungen abgewartet, Arbeitsbereich während der Speicherung kurz gesperrt. Fehlgeschlagene Speicherungen werden nicht als erfolgreich markiert.
- Zurück-Button und Odoo-Aktionsnavigation warten auf die erfolgreiche Speicherung. Beim Schließen/Neuladen des Browsers mit offenen Änderungen erscheint die native Browserwarnung; ein erzwungener Abbruch kann nicht garantiert gespeichert werden.
- Normale automatische Farbgebung bleibt unverändert. Globaler Farbkontrast-Button je Veranstaltungsgrafik (alle Formate mit Verlauf) schaltet wahlweise 180°-Komplementärfarben ein. Modus, Farben und Bildsignatur werden gespeichert; manuelle Farben bleiben beim Öffnen und bei identischem Bild erhalten. Bildwechsel oder bewusster Moduswechsel berechnet die Palette neu. Die drei reinen Foto-Designelemente haben keinen Verlauf.
- Ticketpreis: Odoo 19 price_incl (inkl. konfigurierter Steuern), niedrigster positiver Bruttopreis; kostenlose Tickets bleiben unberücksichtigt. Kompatibilitätsfallback berechnet Steuern über Odoo. Bestehende/manuelle Preise werden nicht still überschrieben; der Button „Bruttopreis aus Veranstaltung übernehmen“ aktualisiert sie explizit. Der aktuell berechnete Preis wird zusätzlich angezeigt.
- Beispielbild und Verlaufsreferenz sind keine sichtbaren PNG-Layer und erscheinen daher nicht mehr in der Overlay-Auswahl. Bereits gespeicherte Override-Daten bleiben erhalten; der Verlauf wird weiterhin programmgesteuert erstellt.
- Eindeutige JPG-Dateinamen pro Format auch bei individuellen Dateinamen; Versionsparameter der Editor-Assets aktualisiert.
- Regressionstests für Layout, Standardwerte, Farbmodus, Textstile, Speicherwarteschlange und Fehlerfälle (Node.js), zusätzliche Odoo-Tests für Snapshot und Bruttopreis. Keine Änderung der statischen Vorlagengrafiken oder Schriften.

## 19.0.1.8.0
- Der Button „Grafik erstellen“ öffnet jetzt die zuletzt bearbeitete aktive Grafik einer Veranstaltung erneut, statt bei jedem Klick einen neuen Datensatz anzulegen.
- „Designelement quadratisch“, „Scope“ und „Flat“ sind vollständig von der globalen Bildpositionsübernahme entkoppelt.
- Für die drei Designelemente kann jeweils ein eigenes Bild gespeichert werden; ohne individuelles Bild wird das normale Veranstaltungsbild verwendet.
- Typografie auf Rubik umgestellt: Bold für Datum/Uhrzeit/Kategorie/Titel, Regular für Untertitel, Light für Kurzzusammenfassung/Fotocredit/Ticketlink und Medium für Foyer-Einlass/Ticketpreis.
- Automatische Speicherung des Bearbeitungsstands alle 10 Sekunden; manuelles Speichern zeigt eine sichtbare Bestätigung.
- Manuell gesetzte Schriftgrößen werden nicht mehr vom Auto-Fit wieder verkleinert; dadurch entfällt das Größen-Springen beim Hochzählen.

## 19.0.1.5.1
- Standards pro Ausspielformat jetzt global in Odoo gespeichert und geladen (ir.config_parameter).
- Neue JSON-Routen zum Speichern und Laden der Template-Defaults.
- Beim Öffnen des Editors werden vorhandene Odoo-Standards automatisch als Startwerte für unbearbeitete Formate geladen.

## 19.0.1.5.0
- Grafikeditor erweitert: Externes Logo direkt im Editor hochladen/entfernen.
- PNG-Overlays können nun pro Ausspielformat im Editor ersetzt werden.
- Neue Text-Einstellungen pro Textelement und Ausspielformat: Schriftart, Position, Schriftgröße und Ausrichtung.
- Senkrechter Trennbalken pro Ausspielformat anpassbar (Position, Breite, Länge).
- QR-Code und externes Logo pro Ausspielformat in Position und Größe anpassbar.
- Browser-Standards pro Ausspielformat speicher- und ladbar.

# Changelog

## 19.0.1.4.8

- Stellt die automatische Farbpalette wieder her: Beim Laden und beim Ersetzen des Veranstaltungsbilds werden zwei dominante Farben aus dem hochgeladenen Foto extrahiert und als Verlaufsfarben gesetzt.
- Die extrahierte Palette wird über eine Bild-Signatur im Editor-State nur bei einem neuen/geänderten Bild erneut berechnet; manuelle Farbkorrekturen bleiben nach dem Speichern erhalten, solange das Bild gleich bleibt.
- Cache-Busting für Standalone-Editor und Loader auf `19.0.1.4.8` angehoben.

## 19.0.1.4.7

- Korrigiert ausschließlich das Ausspielformat `Foyer`: Der Fotocredit wird nun unabhängig von der fehleranfälligen Rahmen-Asset-Erkennung fest auf die Position direkt unterhalb der dünnen horizontalen Rahmenlinie gesetzt.
- `Foyer Eingang` bleibt davon ausdrücklich ausgenommen und nutzt weiterhin die bestehende Logik.

## 19.0.1.4.6

- Foyer-Fotocredit-Fix robuster gemacht: Die Positionierung greift jetzt nicht nur bei `foyer_eingang`, sondern bei allen Foyer-Vorlagen über Key, Name oder Output-Suffix.
- Der Fotocredit wird für Foyer direkt unterhalb der dünnen weißen Rahmenlinie positioniert; falls die Rahmenbox in der Vorlage nicht als `frame` erkannt wird, wird die bisherige Fotocredit-Box als Fallback um ca. 105 px nach oben verschoben.
- Cache-Busting für Standalone-Editor und Loader auf `19.0.1.4.6` angehoben.

## 19.0.1.4.5

- Foyer-Ansicht: Fotocredit-Fix jetzt auf den tatsächlichen Template-Key `foyer_eingang` gelegt; dadurch sitzt der Fotocredit direkt unterhalb der weißen Rahmenlinie.
- Cache-Busting für Standalone-Editor und Asset-Ladung auf `19.0.1.4.5` angehoben.

## 19.0.1.4.4

- Foyer: Fotocredit sitzt nun direkt unterhalb der unteren weißen Rahmenlinie und nicht mehr zu weit im blauen Zwischenraum.
- Cache-Busting für Standalone-Editor und Asset-Ladung auf `19.0.1.4.4` angehoben.

## 19.0.1.4.3

- Foyer: Fotocredit präziser direkt unter der weißen Rahmenlinie positioniert und leicht verkleinert, damit er nicht mehr in den Titelblock hineinragt.
- Theater Konzert: Der manuell ergänzte senkrechte Trennstrich links von Titel/Untertitel ist jetzt ca. dreimal so stark.
- Sudhaus Main: Textgruppe aus Datum, Uhrzeit, Kategorie, Titel, Untertitel und Trennstrich nach unten verschoben, damit sie nicht mehr in das Foto hineinragt.
- Cache-Busting für Standalone-Editor und Asset-Ladung auf `19.0.1.4.3` angehoben.

## 19.0.1.4.2

- Cache-Busting vollständig korrigiert: `controllers/editor.py` lädt den Standalone-Editor jetzt ebenfalls mit Version `19.0.1.4.2`.
- Patch-Paket zusätzlich als GitHub-Root-Paket mit `groundlift_graphics/...` Pfaden bereitgestellt, damit die Dateien beim Upload nicht eine Ebene zu hoch oder zu tief landen.
- Layout-Fixes aus 19.0.1.4.1 unverändert enthalten.

## 19.0.1.4.1

- Fotocredits werden in Kino, Plakat, Social Story, Foyer, Stream-Formaten und Sudhaus Main direkt unterhalb der weißen Rahmenlinie platziert.
- Plakat: externes Logo wird links neben dem QR-Code positioniert und überlappt diesen nicht mehr.
- Social Post: Bild-Anfasser werden zusammen mit dem zentrierten Content verschoben; das externe Logo bleibt sichtbar.
- Foyer: externes Logo wird oberhalb des Ticketlinks platziert.
- Theater Konzert: vertikaler weißer Trennstrich links neben Titel/Untertitel ergänzt.


## 19.0.1.3.8

- Richtet Datum und Titel nun an der Oberkante des senkrechten Trennstrichs aus und verwendet links/rechts am Trennstrich eine konsequente rechts- bzw. linksbündige Ausrichtung mit identischem Abstand.
- Richtet Kategorie und Untertitel nun an der Unterkante des Trennstrichs aus; die Uhrzeit wird im linken Block zwischen oberem Bereich und Kategorie sauber positioniert.
- Vereinheitlicht dadurch die Textplatzierung für Datum, Uhrzeit, Kategorie, Titel und Untertitel über die verschiedenen Ausspielformate hinweg.
- Erhöht die Cache-Busting-Version des Standalone-Editors, damit die neue Platzierungslogik sicher geladen wird.

## 19.0.1.3.6

- Verbessert das Text-Layout im Standalone-Grafikeditor: Titel, Untertitel, Uhrzeit-/Untertitel-Blöcke und Stream-Texte nutzen jetzt automatische Wortumbrüche und ausgewogenere Zeilenaufteilung, damit lange Inhalte deutlich näher an den Beispielgrafiken bleiben.
- Verhindert Überlagerungen zwischen Titel, Untertitel und Kategorie, indem die Textbereiche aus den Ebenen großzügiger abgeleitet und vertikal sinnvoller ausgerichtet werden (z. B. Untertitel oben statt mittig in Mehrzeilen-Zonen).
- Passt die Cache-Busting-Version des isolierten Editors an, damit Browser und Odoo.sh die neue Layout-Logik sicher laden.

## 19.0.1.3.5

- Macht den Canvas-Renderer fehlertolerant: Ein defektes/ungeladenes Veranstaltungsbild, QR-Bild oder Overlay stoppt nicht mehr alle weiteren Ebenen. Dadurch werden Logos, Rahmen, Störer, Textmasken und Getränkekarten weiterhin gezeichnet.
- Lädt Template-Assets mit URL-kodierten Dateinamen, damit Ordner/Dateien mit Leerzeichen oder Umlauten zuverlässig funktionieren.
- Ergänzt Cache-Busting für den isolierten Editor und das Standalone-JavaScript, damit Odoo.sh/Browser nicht versehentlich die alte fehlerhafte JS-Datei weiterverwenden.
- Stabilisiert den JPG-/ZIP-Export, weil `renderAllOutputs()` nicht mehr an einer einzelnen fehlerhaften Ebene scheitert.

## 19.0.1.3.4

- Behebt den Canvas-Renderabbruch nach der Verlaufsebene: Die Bildrotation verwendet nun die tatsächlich übergebene Bildtransformation statt einer nicht vorhandenen Variant-Variable.
- Feste sichtbare Ebenen für Claim, externe Logos und die Sudhaus-Getränkekarte werden wieder in der korrekten Ebenenreihenfolge gerendert.

## 19.0.1.1.0

- Multi-Format-Editor auf Basis aller gelieferten PNG-Vorlagen ergänzt (Kino, Plakat, Social, Foyer, Stream, Sudhaus Main usw.).
- Ein Bild kann jetzt für mehrere Ausspielformate verwendet und pro Format separat justiert werden.
- Automatische Vorausfüllung der Übersichtstexte erweitert, inkl. Kurzzusammenfassung und Kategorie-Label.
- Download der aktuellen Ausgabe als JPG sowie aller gespeicherten Ausgaben als ZIP ergänzt.
- Einfaches Getränkekarten-Setup mit speicherbaren Profilen und Odoo-Produkten ergänzt.

## 19.0.1.0.4

- Unter der Uhrzeit wird nun bevorzugt der Wert aus dem Event-Feld mit dem Anzeigenamen `Kategorie (Label)` verwendet (Groundlift-Website-Tab).
- Fallbacks bleiben erhalten: Wenn kein solches Feld vorhanden oder befüllt ist, verwendet die App weiterhin Eventtyp bzw. Tag.

## 19.0.1.0.3

- Korrigiert die Größe von `Kino_Logo.png`, `Kino_Rahmen.png` und `Kino_Stoerer.png`: Die sichtbaren Alpha-Bereiche werden unabhängig von einer Odoo-seitigen Skalierung der transparenten Gesamtfläche auf die Referenzkoordinaten gesetzt.
- Export auf JPG mit 96 % Qualität umgestellt.
- Automatische Dateinamen im Schema `Erstelldatum-Veranstaltungsdatum Veranstaltungsname_Ausspielformat.jpg`.
- Der Suffix des Ausspielformats ist in der Grafikvorlage konfigurierbar; Standard ist `Kino`.
- Bestehende ältere `.png`-Dateinamen werden beim nächsten Öffnen des Editors automatisch durch den neuen Vorschlag ersetzt.

## 19.0.1.0.2

- Behebt die SCSS-Kompilierung in Odoo: `width: min(100%, 1420px)` wurde durch `width: 100%` plus `max-width: 1420px` ersetzt. Ältere Sass-Compiler interpretieren CSS-`min()` als Sass-Funktion und brechen bei gemischten Einheiten `%` und `px` ab.

## 19.0.1.0.1

- Odoo-19-Kompatibilität der Suchansicht korrigiert: Das `group`-Element in Suchansichten wird nun ohne die nicht zulässigen Attribute `string` und `expand` verwendet.

## 19.0.1.0.0

- Erste Version für Odoo 19 SH
- Event-Integration und Grafikdatensatz
- Owl/Canvas-Grafikeditor
- Polygonaler Bildausschnitt mit Crop-, Dreh-, Verschiebe- und Zoomsteuerung
- Automatische Farbpalette und Kontrastmodus
- Dynamische Texte, Logo, Rahmen, Störer, QR-Code und PNG-Ausgabe
