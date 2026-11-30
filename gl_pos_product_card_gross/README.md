# GROUNDLIFT POS – Bruttopreise und Ticketkarten

Odoo 19.0 / Odoo.sh · Version 19.0.1.0.0

## Installation

1. ZIP entpacken und den gesamten Ordner `gl_pos_product_card_gross` (mit `__manifest__.py` direkt darin) in das GitHub-Repository im üblichen Addon-Pfad kopieren.
2. In den Staging-Branch committen und pushen. Erfolgreichen Odoo.sh-Build abwarten.
3. In Odoo den Entwicklermodus einschalten, Apps-Liste aktualisieren, nach `gl_pos_product_card_gross` suchen (ggf. Filter „Apps“ entfernen) und installieren.
4. POS neu öffnen / Browser mit Strg+F5 neu laden. Vorher ungesicherte Vorgänge synchronisieren. Bei weiteren Versionen das Modul aktualisieren.

Abhängigkeiten: `point_of_sale`, `pos_event` (Odoo-Standard). Keine zusätzlichen Python-Pakete, keine Datenbankfelder, keine externen Dienste.

## Verhalten

- Brutto-Stückpreis für Menge 1 unterhalb des Produktnamens, auch bei Nettoanzeige der Kasse. Odoo berechnet Preislisten, Steuerzuordnung und Brutto mit seinen eigenen POS-Methoden. Keine zusätzliche Nettopreisrundung durch dieses Modul. Währungsformat aus Odoo.
- Keine Änderungen an Warenkorb, Preisstammdaten, Steuerberechnung, Kassensummen, Zahlung, Rabatten, Buchungen oder Ticketregistrierung. Manuelle Rabatte, Mengenstaffeln ab mehr als einem Stück und andere spätere Konfigurationen können den tatsächlichen Kaufpreis ändern.
- Veranstaltungen: Preis aus tatsächlichen konfigurierten Ticketarten (nicht aus synthetischem Event-Produkt). Wenn mehrere unterschiedliche Brutto-Preise vorhanden sind, erscheint der kleinste mit „ab“. Alle konfigurierten Ticketarten mit Event-Produkt werden berücksichtigt; auch nicht mehr buchbare Ticketarten können den angezeigten Mindestpreis bestimmen. Die tatsächliche Verfügbarkeit und der endgültige Preis werden weiterhin im Odoo-Ticketdialog bzw. Warenkorb bestimmt. Bei einem fehlenden Preis: Gedankenstrich statt eines geschätzten Preises.
- Konfigurierbare Produkte und Kombis: „Basis“ bezeichnet den Grund-/Schätzpreis vor Auswahl der Optionen. Bei frei einzugebenden Beträgen gilt der jeweilige Produktbasispreis.
- Ticketnamen: 0,73 rem, kein Zeilenlimit. Erkennung über Event-Produkte, Event-Kacheln und POS-Kategorien (u.a. Kino, Veranstaltungen, Tickets und Unterkategorien). Restplatz-/Slotanzeige ohne Überlagerung. Lange Namen können die Kachelhöhe vergrößern. Mengenmarker bleibt vorhanden.
- Nur Haupt-Produktübersicht; andere ProductCard-Verwendungen bleiben unverändert. Kategorien, Produktbilder und Farben bleiben erhalten.

## Staging-Abnahme

- Kino/Sudhaus: Bier 3,60 €, Wasser 3,00 €, Weinschorle 4,50 €, Chupa Chups 0,70 € (wenn entsprechend im Produktstamm/aktiver Preisliste hinterlegt). Einen Artikel hinzufügen und mit Warenkorb vergleichen.
- Veranstaltung mit langem Titel, mehreren Ticketarten und Restplatzanzahl: Name vollständig sichtbar, Preis mit „ab“ bei verschiedenen Ticketpreisen, Restplatzanzeige ohne Überlagerung.
- Test mit Preislistenwechsel, Kundenwechsel/Steuerposition, 0-€-Ticket, Menge > 1, Smartphone und iPad. Bestehende kundenspezifische Preis- und Layoutmodule auf Konflikte prüfen.
- Rollback: Modul deinstallieren, POS neu laden. Keine neuen Datenbankfelder oder Migrationen.

## Lokale Prüfung

`node tests/check.mjs` prüft die Anzeigealgorithmik mit simulierten Odoo-Modellen. Manifest, Asset-Pfade, XML-Wohlgeformtheit und JS-Syntax wurden geprüft. Odoo-19.0-Quellcode (ProductScreen, ProductCard, ProductTemplateAccounting, POS Event) diente als Schnittstellenreferenz. Kein tatsächlicher Odoo.sh-Build oder Browser-Livetest in der GROUNDLIFT-Datenbank durchgeführt.
