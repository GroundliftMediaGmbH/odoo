# GROUNDLIFT – Veranstaltungskalkulation für Odoo 19.sh

## Lieferumfang

| Modul | Version | Aufgabe |
|---|---|---|
| `gl_event_calculation` | 19.0.1.0.1 | Neu: Kalkulationslogik, Felder, Quellenprüfung, Sperren, Bar-Zuordnung, Cron |
| `gl_home_assistant_control` | 19.0.1.8.2 | Update: Stromkosten aus Sonstige Kosten entkoppeln und unplausible Werte abweisen |
| `gl_service_staff_event_costs` | 19.0.1.1.0 | Update: geplante und tatsächlich gestempelte Servicekosten trennen |
| `gl_event_ticket_revenue_sync` | 19.0.1.2.0 | Update: exakte Brutto-/Nettoquellen inklusive eigenständiger POS-Tickets |

Alle vier Module gehören zusammen. Die drei Quellmodule schreiben bewusst nicht länger in die Studio-Kalkulation. Sie liefern getrennte Rohwerte; nur das neue Modul überträgt diese in die editierbaren Kalkulationsfelder. Andere vorhandene Module werden nicht ersetzt.

## Quellcodebefund

Grundlage: `odoo-main-production (5)(1).zip`, 59 Manifeste. Suche nach allen Vorkommen von `x_studio_event_kalk` in den enthaltenen Quellen und Prüfung der zugehörigen Event-, POS-, Service-, Personal-, Inventar- und Gästelistenpfade. Die direkten kalkulationsbezogenen Schreibpfade im Repository befinden sich in den drei genannten Modulen. Odoo-Studio-Felddefinitionen, automatisierte Aktionen der Datenbank, Buchungsdaten und Home-Assistant-Messdaten sind im ZIP nicht enthalten.

* `gl_home_assistant_control/models/ha_config.py`: alte Defaultziele `x_studio_event_kalk_ist_sonstige_kosten` und `x_studio_event_kalk_soll_sonstige_kosten`. `models/ha_power.py`, `calculate_day()` und `update_budget_average()` schrieben Messkosten bzw. historische Mittelwerte direkt in diese Felder. Ein unrealistischer Messwert konnte auch die Planung verzerren. Das erklärt den Schreibpfad, aber nicht die exakte numerische Entstehung der sechsstelligen Beträge ohne HA-Historie, Einheiten, Preis und Zählerkonfiguration.
* `gl_service_staff_event_costs/models/service_staff_costs.py`: `EVENT_COST_FIELD` war das IST-Feld. `_gl_line_cost_amount()` verwendete geplante Schichtstunden zugesagter Kräfte. Dadurch konnten geplante Kosten im IST erscheinen.
* `gl_event_ticket_revenue_sync/models/event_event.py`: ausschließlich bestätigte `sale.order.line.price_total`; kein separates Netto, keine eigenständigen POS-Ticketpositionen.
* `gl_pos_anonymous_event_tickets`: verwendet das Standardmodul `pos_event`; keine zusätzliche Ticketumsatzquelle. `gl_event_guestlist`: Plätze und Reservierungen sind keine Zahlungsbuchungen. `gl_inventory_overview`: mengenbezogene Lagerauswertung, keine verlässliche Event-/Kassenzuordnung. `gl_event_consumption`: separate Strichliste/Projektabrechnung, keine automatische Bar-POS-Umsatzquelle. `gl_timesheet_approval`: stellt Stundenlohn-Helfer bereit; gestempelte Arbeitszeit bildet die Grundlage der Service-IST-Kosten.

## Installation auf Odoo.sh

1. Produktionsdatenbank sichern und einen Staging-Branch mit Datenbankkopie verwenden.
2. Die vier Modulordner in die vorhandene Addon-Struktur übernehmen; vorhandene Ordner der drei Fixe vollständig ersetzen (keine doppelten Modulordner). Alle vier in einem Commit bereitstellen. Die übrigen Apps unverändert lassen.
3. Apps-Liste aktualisieren. Die drei vorhandenen Quellmodule aktualisieren, anschließend `GROUNDLIFT Veranstaltungskalkulation` (`gl_event_calculation`) installieren. Abhängigkeiten `pos_event`, `pos_sale`, `hr_attendance`, `gl_timesheet_approval` und `gl_event_guestlist` müssen verfügbar sein. Keine Deinstallation der alten Module.
4. Zunächst auf Staging eine Veranstaltung öffnen, Tab **Kalkulationsautomatik**, **Quellen jetzt aktualisieren**. Die ursprünglich vorhandenen Werte und eventuelle automatisch bereinigte Altquellen erscheinen unter **Gesicherte Altwerte**.
5. POS konfigurieren: Kassenkonfiguration → GROUNDLIFT Bar-Kalkulation. Nur echte Bar-Kassen aktivieren. Wenn Kasse mehrere Arten von Produkten führt, die tatsächlichen Bar-Produktkategorien auswählen. Gutscheine, Merchandise etc. am Produkt als `Nicht als Barumsatz zählen` kennzeichnen. POS-Tickets, Trinkgeld, Anzahlungen und bereits verknüpfte Verkaufsaufträge sind standardmäßig ausgeschlossen. Historische Sitzungen in der Veranstaltung unter **Kassensitzungen zuordnen** ggf. manuell zuweisen. Das setzt POS-Manager-Rechte voraus.
6. Home Assistant → Stromkosten: Zähler, kWh-/W-/kW-Einheiten und Strompreis (für Netto-Kalkulation netto) prüfen; Plausibilitätsgrenzen an eure Anlage anpassen. Vorgaben: 5.000 kWh je Messtag, 1.000 Geldeinheiten je Veranstaltung. Diese Grenzen sind ausdrücklich keine berechneten Grenzwerte für Groundlift. Bei überlappenden Haupt-/Unterzählern nur eine nicht doppelt zählende Auswahl verwenden. Nach Bereinigung Historie neu berechnen. Bei mehreren aktiven Stromkonfigurationen übernimmt die Kalkulation nicht automatisch IST-Werte, da die Zusammenführung ohne Zählerzuordnung nicht sicher ist.
7. Nach Abschluss der Staging-Prüfung denselben Commit in Produktion übernehmen, Module aktualisieren/installieren, Konfiguration kontrollieren.

Optional über Odoo.sh-Shell (Datenbankname und vorhandenen Odoo-Startpfad anpassen):

```sh
odoo-bin -d <datenbank> -u gl_home_assistant_control,gl_service_staff_event_costs,gl_event_ticket_revenue_sync -i gl_event_calculation --stop-after-init
```

Nicht gleichzeitig mehrere manuelle Update-Prozesse starten; die üblichen Odoo.sh-Deployment-Verfahren verwenden.

## Studio-Felder und bestehendes Layout

Die 52 technischen Feldnamen des Auftrags sind vollständig hinterlegt. Zwei separate neue Stromkostenfelder kommen hinzu. Wenn ein vorhandenes Studio-Feld als gespeichertes, nicht berechnetes, nicht related numerisches Feld definiert ist, arbeitet die Automatik direkt mit ihm. Das vorhandene Event-Formular wird bei der Darstellung angepasst, einschließlich Bearbeitbarkeit und Hilfetexten. Für berechnete/related/nicht vorhandene Felder verwendet das Modul **gespeicherte editierbare Ersatzfelder** (`gl_calc_…`), anstatt vorhandenen Studio-Code ohne Datenbankprüfung zu löschen. Die Formularansicht verwendet diese aktiven Felder. Der zusätzliche Tab Kalkulation (komplett) ist ein Fallback für fehlende Studio-Ansichtsfelder. Die Quellhinweise melden, welche Originalfelder nicht direkt verwendbar sind.

Wichtig: Andere Datenbankaktionen/Reports, die direkt auf einem nicht editierbaren Originalfeld basieren, lesen weiterhin dessen ursprünglichen Wert. Wenn die Originalfelder zwingend die einzig gültigen technischen Felder sein sollen, zuerst auf Staging ihre Studio-Berechnungen und externen Abhängigkeiten prüfen, sie kontrolliert in gewöhnliche gespeicherte numerische Felder umwandeln und die Quellen erneut aktualisieren. Das Modul erkennt die geänderte Feldzuordnung und überträgt bisherige editierbare Ersatzwerte. Nicht blind Studio-Felder löschen oder neu anlegen! Der ursprüngliche Zustand ist im ersten Altwert-Snapshot gesichert.

## Rechenlogik und Betriebsentscheidungen

| Bereich | SOLL | IST |
|---|---|---|
| Ticketbrutto | Bestehende nichtnull Planung bleibt fixiert; bei genau einer kostenpflichtigen Ticketvariante: erwartete Teilnehmer abzüglich bekannter Gratisgäste × Preis inkl. Produktsteuer. Mehrere Varianten: manuell. | Bestätigte SO-Zeilen + eigenständige bezahlte POS-Ticketzeilen. Steuerbeträge und Rabatte aus Originalpositionen. POS-Ursprungsbezug verhindert Doppelzählung. |
| Ticketnetto | Aus Planpreis/Steuerschlüssel oder effektiver Ticketquote, optional manueller Steuersatz. | Exakte Nettosumme der Originalpositionen; bei manuell geändertem Brutto effektive Nettoquote oder explizit eingestellter Steuersatz. |
| Umsatz | Ticketnetto + Sponsoring + Livemitschnitt | Identische Formel |
| Sonstige Kosten | Manuell, keine Stromkosten | Manuell, keine Stromkosten |
| Summe Eventkosten | Summe positiver Abzüge, Künstlergage, externes Personal/Technik, Hotel, Catering, Marketing, GEMA, Sicherheit, sonstige und separate Stromkosten | Identische Formel |
| Barumsatz netto | Teilnehmergewichteter historischer Netto-Barumsatz pro Kopf aus bis zu 20 früheren abgeschlossenen Events × erwartete Teilnehmer | Nettopositionen zugeordneter geschlossener POS-Sitzungen einschließlich direkt zuordenbarer Erstattungen |
| Wareneinsatz | Historische POS-Produktmengen je Kopf × aktueller Produktkostensatz × erwartete Teilnehmer | Historischer POS-Positionskostensatz `total_cost` nach Abschluss, inkl. Erstattungen |
| Servicepersonal | Verbindlich zugesagte Wunschkräfte × geplante Arbeitszeit × Stundenlohn | Nach Ende des Events und der Schicht: abgeschlossene, eindeutig zuordenbare Stempelintervalle × Stundenlohn |
| Barbetriebsergebnis | Barumsatz − Wareneinsatz − Servicepersonal | Identische Formel |
| Rohertrag | Eventumsatz − Eventkosten + Barbetriebsergebnis | Identische Formel |
| Gewinn | Rohertrag − Projektmanagement − anteilige Raummiete − interne Personalkosten | Identische Formel |
| Break-even | Aufgerundete Teilnehmerzahl: (Eventkosten + Service + interne Kosten − Sponsoring − Livemitschnitt) / [(Ticketnetto + Barumsatz − Wareneinsatz) / erwartete Teilnehmer] | — |
| Renditefaktor | — | (Eventumsatz + Barumsatz) / (Eventkosten + Wareneinsatz + Service + interne Kosten), 1 = Kostendeckung |

Manuelle Kosten positiv erfassen. Bei mehrwertsteuerfreien oder gemischt besteuerten Tickets keine pauschalen 19 % erzwingen. Unbezahlte Gästelistenreservierungen werden nicht als Umsatz behandelt. Bei unsicherer verknüpfter POS-/SO-Zuordnung wird die fragliche POS-Position nicht doppelt gezählt; die Quellnotiz weist darauf hin. SO-Umsatz folgt dem Odoo-Standard für bestätigte Aufträge; nicht gleichbedeutend mit vollständig bezahlten Rechnungen. Nicht verknüpfte Gutschriften oder externe Ticketverkäufe müssen manuell berücksichtigt werden.

**Teilnehmer:** SOLL verwendet die manuell erwartete Anzahl, andernfalls die Kapazität bei begrenzten Events oder verbindliche Registrierungen plus Gästeliste. IST-Teilnehmer stammen aus tatsächlichen regulären und verbindlichen Gästelisten-Check-ins oder manueller Eingabe. Keine historischen Prognosesamples ohne positive dokumentierte Teilnehmerzahl. Die 20 historischen Events sind eine maximale Anzahl, nicht zwingend verfügbar.

**POS-Zuordnung:** Nur ausgewählte Kassen, nur geschlossene Sitzungen, nur wenn die Zeitspanne aller bezahlten Aufträge in einem einzigen nicht konkurrierenden Event-Servicefenster liegt (Servicevorlauf, Nachlauf plus zwei Stunden). Bei parallelen Events, gemischten Sitzungen oder unklarer Zuordnung manuell zuweisen bzw. `Nicht zuordnen`. Eine Sitzung gehört höchstens einem Event; keine automatische Aufteilung gemischter Sitzungen. Automatik prüft bis zu 150 Sitzungen pro Lauf, bis 365 Tage zurück; ältere können manuell zugewiesen werden. POS-Barumsatz ist nicht identisch mit Kassenbestand, Trinkgeld oder Bankeinzahlung. Rezepturprodukte nutzen den hinterlegten Produktkostensatz; keine separate Stücklisten-Explosion. Eigenverbrauch und Strichliste werden nicht als regulärer POS-Barumsatz behandelt. Wenn ein Produkt keinen Einkaufspreis hat oder POS-Kosten nicht fertig sind, wird kein vollständiger Wareneinsatz behauptet. Bar-IST kann bei mehreren Sitzungen erst berechnet werden, wenn alle zugeordneten Sitzungen geschlossen sind.

**Service:** Stundenlohn zuerst aus `gl_timesheet_approval` (wie Stundenzettel-App), sonst vorhandene Mitarbeiter-Stundenkosten. Kein pauschaler Arbeitgebernebenkostenaufschlag. Schichtüberschneidungen desselben Mitarbeiters werden im SOLL nicht doppelt gezählt. Reservepersonal zählt nur nach verbindlicher Zuordnung. Tatsächliche Anwesenheiten werden vollständig gezählt, wenn sie eindeutig zu einer geplanten Schicht passen. Mehr als vier Stunden Abweichung vor/nach der Schicht oder konkurrierende Schichten, offene Stempelungen und fehlende Löhne gelten als klärungsbedürftig. Die Zeiterfassung besitzt keine direkte Eventreferenz; daher ist die Zuordnung eine konservative Zeit-/Personalprüfung. Geänderte Stempelzeiten lösen ein Update aus. Aktuelle Lohnsätze können bei einer rückwirkenden Neuberechnung historischer Kosten abweichen; manuelle Korrektur fixiert den Wert.

**Strom:** HA-SOLL aus plausiblen historischen Messwerten, IST aus abgeschlossenem Messtag. HA verteilt Messkosten weiterhin gleichmäßig auf Veranstaltungen desselben Tages, kein separater Raumzähler pro Event. Die getrennten Stromkosten werden in die Summe Eventkosten aufgenommen. Die Konfigurationsmigration sichert den bisherigen Mittelwert und ändert alte Ziele. Bei der ersten Kalkulationsinitialisierung werden sonstige Kosten nur dann automatisch auf null gesetzt, wenn sie centgenau einer erkennbaren alten HA-Quelle entsprechen. Dasselbe gilt für IST-Service, wenn der alte Betrag dem geplanten Servicebetrag entspricht. Originalwerte bleiben gesichert. Andere auffällige Werte müssen geprüft und bei Bedarf explizit auf null gesetzt werden; keine pauschale Löschung legitimer Kosten.

**Manuelle Änderungen:** Nach Speichern wird jedes tatsächlich geänderte Kalkulationsfeld fixiert; Folgeformeln rechnen mit genau diesem Wert. Ein manuell fixiertes Zwischenergebnis wird als Eingangsgröße für die folgenden Berechnungen genutzt. Wenn der manuelle Wert gleich dem bisherigen Wert ist, kann er ausdrücklich mit `Feld manuell fixieren` gesperrt werden. Unter Kalkulationsautomatik ein Feld auswählen → Automatik für Feld wiederherstellen. Rein manuelle Kostenfelder haben keine externe Datenquelle. Planung wird bei Veranstaltungsbeginn eingefroren; manuelle Änderungen bleiben möglich. Historische bereits abgeschlossene Planungen werden grundsätzlich nicht rückwirkend anhand heutiger Einkaufspreise verändert, außer nach ausdrücklichem Entsperren/Neuplanen. Der Cron läuft alle 15 Minuten in begrenzten Batches (25 Events), priorisiert noch nie bzw. am längsten nicht aktualisierte Veranstaltungen und behandelt ältere Events nach erstmaligem Backfill nur bei manueller Aktualisierung oder Quellereignissen. Kein starrer Zeitanspruch bei vielen Datensätzen. Wenn Daten fehlen, wird ein vorhandener Wert als vorläufig erhalten und der fehlende Beleg gemeldet; Gewinn/Ergebnis können dann ebenfalls vorläufig sein.

## Staging-Abnahme (vor Produktion)

- [ ] Installation/Upgrade aller 4 Module ohne XML-/Registry-Fehler, bestehende Studio-Ansicht öffnen, Hilfetexte und Feldzuordnung prüfen.
- [ ] JAMARAM: Altwerte sichern, sonstige Kosten gegen HA-Historie vergleichen, unplausible Werte kontrolliert auf null setzen; plausible Stromkosten separat.
- [ ] Standardticket mit 7 % bzw. 19 %, Rabatt, Gratisregistrierung und eigenständiges POS-Ticket prüfen; netto/brutto mit Verkaufs- und POS-Positionen abgleichen.
- [ ] Identischen Verkauf über SO und POS abwickeln, keine doppelte Einnahme; POS-Rückgabe gegen Originalticket prüfen.
- [ ] Eine Bar-Kasse und Produktkategorien markieren; geschlossene Sitzung mit einem Event zuordnen. Ticket, Barprodukt, Gutschein und Trinkgeld getrennt prüfen. POS-Sitzungen parallel zu zwei Events dürfen nicht automatisch zugewiesen werden.
- [ ] Barplan bei dokumentierten historischen Teilnehmerzahlen gegen manuelle Rechnung abgleichen; Wareneinsatz aus Produktmengen und Kosten.
- [ ] Zusage mit geplant 5 Stunden × Lohn, tatsächliches Ausstempeln nach anderer Dauer; SOLL und IST getrennt. Offene Anwesenheit oder konkurrierende Schicht darf nicht fälschlich als vollständiger IST-Wert erscheinen.
- [ ] Einzelne Quellen- und Summenfelder manuell ändern, speichern, Cron ausführen; Sperre muss erhalten bleiben und Folgeformeln korrekt reagieren. Automatik für das ausgewählte Feld wieder aktivieren.
- [ ] Nach Abschluss einer Veranstaltung die getrennten SOLL-/IST-Werte, fehlende Quellen und Gewinn prüfen; Odoo-Serverprotokoll und Cron kontrollieren.

## Prüfstatus

Die Pakete wurden aus den tatsächlich gelieferten Modulquellen erstellt. Python-Syntax, XML-Wohlgeformtheit, Manifestversionen, ZIP-Inhalt und 9 ausführbare Rechentests wurden geprüft. Odoo Enterprise 19, eine Groundlift-Datenbank, Studio-Metadaten, echte POS-/HA-Buchungen und ein laufender Odoo-Registry-Installationstest stehen hier nicht zur Verfügung. Die Staging-Abnahme ist daher zwingend; es wird keine Produktionsfreigabe behauptet.

### Hotfix 19.0.1.0.1

Eigene Many2many-Relation `gl_calc_pos_config_bar_category_rel` für Bar-Produktkategorien; vermeidet Konflikt mit `pos.config.iface_available_categ_ids`. Keine Änderung der Berechnungslogik.
