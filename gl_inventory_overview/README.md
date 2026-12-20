# GROUNDLIFT Inventar – Odoo 19 SH

Version 19.0.1.1.0 | Technischer Modulname `gl_inventory_overview`

## Update von 19.0.1.0.0

Den vorhandenen Modulordner vollständig durch diese Version ersetzen, auf Staging pushen und das bereits installierte Modul in Apps **aktualisieren** (nicht deinstallieren). Bestehende Inventarpositionen, Anfangsbestände, Bewegungen und Formeln bleiben erhalten. Neue Lieferantenfelder sind zunächst leer, damit keine falschen Zuordnungen entstehen. Bei veralteten Browserassets Strg+F5 drücken.

## Installation

1. ZIP entpacken. Den vollständigen Ordner `gl_inventory_overview` in das Custom-Addons-Verzeichnis des GitHub-Repositorys kopieren (nicht doppelt verschachteln). Commit zunächst auf den Staging-Branch von Odoo.sh.
2. Nach dem Build im Backend Entwicklermodus aktivieren, Apps > App-Liste aktualisieren, nach `GROUNDLIFT Inventar` suchen und installieren. Abhängigkeiten: stock, point_of_sale, mrp, pos_mrp. Fertigung/MRP wird bei Bedarf installiert; die native POS/MRP-Verbindung verarbeitet Kit-Stücklisten.
3. Lagerverantwortliche benötigen die Odoo-Berechtigung Lager/Administrator; Mitarbeiter für Inventaransicht und Buchungen Lager/Benutzer. Für Rezepterstellung zusätzlich Fertigungsberechtigungen. Das Modul vergibt keine zusätzlichen Standardrechte an Kassierer. Multi-Company-Zugriff wird auf erlaubte Firmen begrenzt.
4. App Inventar > Produkte hinzufügen. Den tatsächlichen internen POS-Lagerort wählen. Produkte manuell auswählen oder „POS-Produkte und Rezeptzutaten laden“. Bestandsverfolgung muss bei den lagergeführten Artikeln aktiv sein. Die Übernahme bucht keine Mengen, sondern erfasst den bereits vorhandenen Bestand als Anfangsbestand. Archivierte Zeilen werden reaktiviert, vorhandene nicht dupliziert.
5. POS-Konfiguration prüfen: Vorgangstyp / Quelllagerort muss zum gewählten Lagerort passen. Bestandsaktualisierung in Echtzeit (nicht erst bei Sitzungsabschluss) wählen, soweit in der Odoo-Konfiguration verfügbar. Nicht synchronisierte Offline-Verkäufe und noch nicht bestätigte Lagerbewegungen erscheinen erst nach tatsächlicher Bestandsbuchung. Bei getrennten Bar- und Hauptlagern je Lagerort eine Zeile führen; interne Umbuchungen erfolgen über Lager.

## Oberfläche und Buchungen

- Produkt, Aktuell vorhanden, Frisch geliefert, Verkauft, Differenz, Bestand korrigieren, Einheit, Lagerort. Optionale Spalten über den Spaltenwähler. Suche nach Produkt, Lieferant, Kategorie und Lagerort; Gruppierung nach Lieferant/Kategorie/Lagerort. Aktualisieren lädt die aktuellen Werte. Die Liste liest Bestände und Bewegungen, sie führt keinen parallelen Lagerbestand.
- Aktuell vorhanden = physischer Odoo-Buchbestand (stock.quant.quantity, einschließlich reservierter Mengen), genau am gewählten Lagerort, ohne Unterlager. Keine Live-Websocket-Übertragung; nach externen Verkäufen Liste neu laden.
- Frisch geliefert = direktes Eingabefeld für die neu eingetroffene Menge, zunächst 0. Klick auf die Zahl, Menge eintippen und Enter drücken. Nach bestätigter Buchung wird die Zeile neu geladen und die Eingabe auf 0 gesetzt. Dezimalkomma oder Dezimalpunkt erlaubt, keine Tausendertrennzeichen. Nur Enter bucht; Escape verwirft die Eingabe (sofern keine Buchung offen ist). Bei unklarer Netzwerkantwort dieselbe Eingabe mit Enter erneut prüfen; der Buchungsschlüssel verhindert Doppelbuchungen für denselben Vorgang. Falls die Seite nach einem Verbindungsfehler bereits geschlossen oder neu geladen wurde, zuerst den Bewegungsverlauf prüfen und nicht blind erneut buchen.
- Geliefert gesamt (optionale Spalte) = bestätigte Lieferantenzugänge minus Lieferantenretouren seit Auswertungsbeginn. Die Variable `geliefert` in bestehenden Formeln behält exakt diese Bedeutung.
- Lieferant: Inventarposition öffnen und Hauptlieferanten aus den vorhandenen Odoo-Kontakten wählen. Alternativ mehrere Zeilen markieren und im Listenkopf „Lieferant zuweisen“ wählen (Lager/Administrator). Die Lieferantenspalte ist sortierbar; über die Suche nach Lieferant gruppieren oder „Ohne Lieferant“ filtern. Die Zuordnung gilt je Inventarposition (Produkt/Lagerort/Firma), unabhängig von den Einkaufspreislisten. Der zugeordnete Kontakt wird automatisch im Wareneingang verwendet. Fehlende Zuordnung verhindert die Buchung nicht.
- Direktbuchung erzeugt einen regulären Odoo-Wareneingang ohne Einkaufsbestellung oder Lieferantenrechnung. Der bisherige Dialog ist weiterhin in der Detailansicht verfügbar, z.B. für Lieferscheinnummern oder einen abweichenden Lieferanten. Für bereits angelegte Bestellungen, abweichende Einkaufspreise und komplexe mehrstufige Wareneingänge ausschließlich den Standard-Wareneingang nutzen, damit Bestand und Bewertung nicht doppelt gebucht werden. Standard-Odoo-Bewertung ohne PO gilt.
- Verkauft = bestätigte POS-Lagerabgänge minus bestätigte POS-Rücknahmen (netto); bei Zutaten der Verbrauch in der jeweiligen Produkteinheit, nicht die Anzahl der Cocktailgläser. Die Statistik basiert auf dem Zeitpunkt der Lagerbewegung, nicht dem Zahlungszeitpunkt. Für refundierte Getränke, die physisch nicht zurückkommen, muss der ggf. von Odoo wieder hinzugebuchte Bestand korrigiert werden.
- Bestand korrigieren: Änderung +/- (z.B. -1 Eigenverbrauch) oder gezählten absoluten Bestand eingeben. Grund erforderlich. Native Inventurbewegung mit Grund im Bewegungsverlauf. Bei offenem Inventurkonflikt, mehreren Quants, Paket-/Eigentümerbeständen oder Chargen/Seriennummern ist die Schnellbuchung gesperrt: Standard-Inventur benutzen. Keine negativen gezählten Bestände.
- Verlauf öffnet bestätigte Lagerbewegungen für das Produkt am jeweiligen Lagerort.
- Neue Auswertung setzt den Anfangsbestand für ausgewählte Positionen auf den aktuellen Bestand und beginnt einen neuen Zeitraum, ohne Historie oder Lagerbewegungen zu löschen. Abgeschlossene Perioden sind nicht als separate Snapshots archiviert; für periodische Vergleiche vorher Liste exportieren. In einer laufenden Kasse nicht während gleichzeitig stattfindender Buchungen zurücksetzen. Auswertungsbeginn gilt je Inventarposition.
- Sollbestand und Formel pro Produkt/Lagerort im Formular; bei Sammelanlegen können gemeinsame Startwerte vorgegeben werden. Die Differenz ist dynamisch berechnet und keine automatisch ausgelöste Bestellung; nicht als gespeicherte SQL-Spalte sortier-/gruppierbar. Rote Markierung bei negativem Bestand oder Formelfehler, Warnfarbe bei Bestand unter Soll. Bei einem Formelfehler wird 0 angezeigt und eine separate Fehlermeldung eingeblendet.

## Differenzformeln

Variablen: `vorhanden`, `geliefert`, `verkauft`, `anfang`, `sollbestand`, `korrektur` (Inventurbewegungen mit Vorzeichen), `sonstige` (alle übrigen Nettobewegungen, z.B. interne Umbuchungen). Erlaubt: `+ - * /`, Klammern, `min()`, `max()`, `abs()`. Keine Python-Ausführung; Dezimaltrennzeichen Punkt.

- Bestellbedarf (Standard): `max(0, sollbestand - vorhanden)`
- Fehlbestand inkl. manueller Korrekturen: `anfang + geliefert - verkauft + sonstige - vorhanden`
- Nur rechnerisch ungeklärte Abweichung: `anfang + geliefert - verkauft + korrektur + sonstige - vorhanden`
- Überschuss/Fehlbestand gegenüber Soll: `vorhanden - sollbestand`

## Beispiel Aperol Spritz

1. MRP/Fertigung > Produkte > Stücklisten. Zutaten als physische Waren mit Bestandsverfolgung anlegen. Aperol, Prosecco, Soda als Produkte z.B. in ml führen. Bei ml als Bestands-Einheit 700 ml pro 0,7-l-Flasche bzw. 750 ml pro Prosecco-Flasche einbuchen; Mengeneinheit und Rundung vor Erstbuchung korrekt einstellen. Alternativ Liter bei ausreichender Genauigkeit (0,001 l). Bestehende Produkteinheiten mit Lagerhistorie nicht unüberlegt ändern.
2. Verkaufsprodukt `Aperol Spritz` als Ware (nicht Dienstleistung), im POS verfügbar, keine separate Bestandsverfolgung für das fertige Glas. Native Stückliste Typ `Kit` für 1 Glas: beispielsweise 60 ml Aperol, 90 ml Prosecco, 30 ml Soda (Rezeptbeispiel, an tatsächliche Rezeptur anpassen). Optional weitere lagergeführte Zutaten ergänzen. Keine Fertigungsaufträge nötig; native POS/MRP-Kit-Auflösung erstellt Komponentenbewegungen. Zutaten müssen nicht im POS sichtbar sein.
3. Zutaten in die Inventarübersicht aufnehmen. Bei 10 verkauften Gläsern: 600 ml Aperol, 900 ml Prosecco und 300 ml Soda netto verbraucht, sobald die Lagerbewegungen bestätigt sind. Bestand = tatsächlicher Buchbestand. Ohne Rezept für die Vergangenheit werden frühere Kassenvorgänge nicht nachträglich in Zutaten umgerechnet.
4. Testverkauf in Staging machen und in Lager > Bewegungsverlauf prüfen, dass genau die gewünschten Zutaten in der richtigen Menge aus dem richtigen Lagerort ausgebucht werden. Keine zusätzliche Zutatenabgangs-Automation parallel einrichten.

## Abnahmetest vor Produktion

- Staging-Kopie verwenden, kein echter Kundenverkauf. Neuen Testartikel mit Bestand 0, Soll 50 in die Übersicht übernehmen.
- Lieferung +24: Bestand 24, geliefert 24, Differenz 26. POS-Verkauf 3 (Lagerbuchung bestätigt): Bestand 21, verkauft 3, Differenz 29.
- Eigenverbrauch -1: Bestand 20, verkauft weiterhin 3, Korrektur -1; Differenz 30. Absoluten Zählbestand 19 setzen: Bestand 19, Korrektur -2. Verlauf kontrollieren.
- Kit mit 60 ml Aperol, 90 ml Prosecco, 30 ml Soda einrichten, Testverkauf mit zwei Gläsern, Abgänge 120/180/60 ml kontrollieren. Bei einer Rücknahme native Rückbuchung prüfen und ggf. physisch nicht zurückgekommene Zutaten korrigieren.
- Lieferantenretoure über Standardlager prüfen, interne Umbuchung, Formelwechsel, Mehrfirmen-/Mitarbeiterrechte und Auswertungsreset testen. Bei Nutzung von Einkaufsbestellungen keine Schnellbuchung für dieselbe Lieferung durchführen.

## Prüfstatus

Python-Syntax, XML-Wohlgeformtheit, Manifestpfade und isolierte Formelberechnung wurden lokal überprüft. Odoo-Integrationstests sind enthalten, aber es steht hier keine laufende Odoo-19-SH-Instanz zur Verfügung; Installation, Views, native Buchungen und Enterprise-spezifische Anpassungen müssen auf Staging praktisch validiert werden. Kein Eingriff in die POS-JavaScript-Oberfläche oder bestehende POS-Custom-Module.
