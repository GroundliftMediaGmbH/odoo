# GROUNDLIFT POS – Zahlungsterminals verwalten
Version 19.0.1.0.0 · Odoo 19.0 / Odoo.sh

## Bedienung
* Kasse: Menü oben rechts (☰) → **Zahlungsterminals verwalten**.
* Die Häkchen bestimmen, welche integrierten Zahlungsterminals auf diesem Kassengerät
  im Zahlungsbildschirm angezeigt werden. „Speichern“ übernimmt die Auswahl sofort;
  „Abbrechen“ verwirft Änderungen; „Alle anzeigen“ + „Speichern“ setzt sie zurück.
* Die Auswahl wird lokal im Browserprofil, getrennt nach Kasseneinrichtung,
  gespeichert und bleibt nach Neuladen und Sitzungswechsel erhalten. Andere Browser,
  Geräte und Kassen sind unabhängig. Bei verweigertem Browserspeicher gilt die
  Auswahl nur bis zum nächsten Laden; eine Warnung erscheint.
* Integrierte Terminals (Odoo-Feld `use_payment_terminal` bzw. Integration
  `terminal`) werden angezeigt. Andere Methoden, insbesondere Bargeld,
  Kundenkonto und QR-Zahlungen, bleiben unverändert.
* Es muss mindestens eine dem Kassierer erlaubte Zahlungsmethode sichtbar bleiben.
  Falls eine spätere Änderung der Konfiguration oder Benutzerrolle die Auswahl
  unbrauchbar macht, werden die Terminalbuttons wieder eingeblendet.
* Während einer elektronischen Zahlung oder wenn bereits Zahlungszeilen in der
  aktuellen Bestellung vorhanden sind, lässt sich die Auswahl nicht ändern.
  Die Bestellung bitte zuerst fertig abwickeln. Offene Kassensitzungen ohne
  aktuellen Zahlungsvorgang sind kein Hindernis.
* Bei einem ausgeblendeten, ursprünglich erstgereihten Terminal verhindert die
  Erweiterung dessen implizite Auswahl durch den Zahlenblock. In diesem Fall
  zuerst eine sichtbare Zahlungsmethode anklicken.

## Installation auf Odoo.sh
1. ZIP entpacken; den Ordner `gl_pos_terminal_visibility` unverändert in das
   Git-Repository neben die übrigen benutzerdefinierten Addons legen.
2. Auf Staging pushen und den Build abwarten. Apps-Liste aktualisieren.
3. In Apps „GROUNDLIFT POS – Zahlungsterminals verwalten“ suchen und installieren
   (gegebenenfalls den Standardfilter „Apps“ entfernen).
4. POS-Oberfläche auf dem Testgerät einmal neu laden, bei freier Kasse ohne aktive
   Zahlung und nach vollständiger Synchronisation. Die **Kassensitzung selbst
   muss hierfür nicht geschlossen** oder neu geöffnet werden.
5. Tests der Checkliste unten ausführen.
6. Erst danach in Produktion mergen und dort installieren. Odoo.sh kann beim
   Build oder der Installation kurz nicht erreichbar sein; deshalb einen ruhigen
   Moment ohne laufende Zahlungen wählen. Vor dem Reload laufende Zahlungen
   fertig abwickeln und alle nicht synchronisierten Bestellungen übertragen.
   Browserdaten nicht löschen. Bereits geladene POS-Clients erhalten die neuen
   Frontend-Assets erst beim nächsten Laden.

## Technische Abgrenzung
Eigenständiges Frontend-Addon (point_of_sale._assets_pos). Es definiert keine
Servermodelle, kein Datenbankfeld, keine Zahlungskonfiguration, keine Cronjobs,
keine RPC-Aufrufe und keine Änderungen an Mollie, Fiskaly oder dem Kassenschluss.
Die ursprüngliche Liste `payment_methods_from_config` wird niemals gefiltert oder
überschrieben. Die QWeb-Erweiterung blendet nur die einzelnen Zahlungsmethoden-
Buttons aus und bewahrt die normale Odoo-Rechteprüfung. Bestehende Zahlungszeilen
und deren Bearbeitung bleiben erhalten; bei impliziter Nummernblock-Auswahl wird
nur das versehentliche Auswählen eines ausgeblendeten Terminals verhindert.
Der Trinkgeld-Button aus gl_pos_line_touch_controls bleibt unangetastet.
Die Anzeige ist eine Komfortfunktion, keine serverseitige Deaktivierung oder
Zugriffssperre eines Zahlungsterminals.

## Test- und Rollback-Checkliste
Lokale Tests:
```
node tests/policy_test.mjs
node tests/patch_test.cjs
```
Die Tests verwenden simulierte POS-Objekte, keinen Odoo-Server.
Zusätzlich wurden die beiden XML-Vererbungen gegen die tatsächlichen Odoo-19.0-
Vorlagen geprüft; die Trinkgeld-Erweiterung aus gl_pos_line_touch_controls
19.0.1.0.3 wurde in beiden Vererbungsreihenfolgen geprüft.

Staging (vor Produktiveinsatz):
- Kassensitzung öffnen. Kasse synchronisieren. Modul installieren, Browser
  neu laden; die gleiche Sitzungs-ID muss bestehen bleiben.
- Menü öffnen; Daniels iPhone ausblenden; speichern. Button verschwindet,
  Trinkgeld, Bargeld und Terminal 2 bleiben sichtbar.
- In derselben Sitzung per Menü wieder einblenden. Prüfen, dass weder
  Änderungen an der Konfiguration noch Zahlungsbuchungen erzeugt wurden.
- Abbrechen testen; zweite Kasse / zweiten Browser öffnen: unabhängige Auswahl.
- Reload und Kassensitzungswechsel: Sichtbarkeit bleibt auf dem Testgerät.
- Zahlungen mit Bargeld und einem sichtbaren Mollie-Terminal durchführen,
  inkl. Trinkgeld, Beleg, Rückerstattung sowie anschließendem regulären
  Kassenschluss; Fiskaly/TSE-Beleg und Zahlungsabgleich prüfen.
- Während einer begonnenen Zahlung darf die Verwaltung keine Änderungen zulassen.
- Bei nur einem erlaubten Terminal muss es sichtbar bleiben.
- Falls die erste konfigurierte Methode ein ausgeblendetes Terminal ist:
  der Zahlenblock darf dieses nicht implizit auswählen.
- Mobile und Tablet-Ansicht prüfen.

Rollback: „Alle anzeigen“ und speichern (kein Server-Rollback nötig, wenn nur
die Sichtbarkeit zurückgesetzt werden soll). Bei Modulproblemen auf ruhigen
Moment warten, Modul deinstallieren und POS nach Synchronisation neu laden.
Browser-Einstellungen bleiben lokal gespeichert; bei späterer Neuinstallation
können sie wieder gelten. Zur Deinstallation ist kein Löschen von POS-
Browserdaten oder Zahlungsdatensätzen erforderlich.

**Grenze der Prüfung:** Es gab keinen Zugriff auf die laufende GROUNDLIFT-
Odoo.sh-Instanz; keine echten Zahlungen, Mollie- oder Fiskaly-End-to-End-Tests.
