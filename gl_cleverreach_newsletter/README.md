## Änderung 19.0.1.5.0 – Zwei-Monats-Planung, feste spontane Termine und Versand-Sicherheiten

- Die **Planungsübersicht** zeigt jetzt immer alle automatischen Versandtermine der kommenden **zwei Monate**. Auch Termine ohne aktuell passenden Inhalt werden als **Termin-Platzhalter** angelegt und können nicht versendet werden.
- **Spontane Newsletter / neue Events** haben nun einen festen, konfigurierbaren Rhythmus: Wochentag, Intervall in Tagen, Stunde, Minute und nächster Ankertermin. Standard für neue Installationen: Sonntag alle 14 Tage. Neue angekündigte Events werden dem jeweils nächsten spontanen Termin zugeordnet.
- Der Inhalt wird weiterhin laufend aktualisiert. Direkt vor dem tatsächlichen Versand werden die Eventdaten nochmals geprüft und neu gerendert; spontane Newsletter nehmen zusätzlich noch nicht zugeordnete neue Events in den fälligen Versand auf.
- Kalendertermine der Newsletter werden weiterhin synchronisiert, aber mit deaktiviertem Mail-/Tracking-Kontext. Dadurch erzeugen Terminverschiebungen der App keine Chatter-/Benachrichtigungs-Meldungen mehr.
- **Staging-/Development-/Test-Schutz:** In Odoo.sh Nicht-Produktivumgebungen und neutralisierten Datenbanken ist der tatsächliche CleverReach-Release technisch blockiert – auch bei manuellem Sofortversand. Planung und Vorschau bleiben möglich.
- **Sicheres Upgrade:** Beim Update auf 19.0.1.5.0 werden der globale CleverReach-Schalter sowie 2-wöchig, Diese Woche und Spontan einmalig deaktiviert. Erst nach bewusster Reaktivierung kann Production wieder senden.
- Alte dynamisch geplante spontane Versandjobs werden beim nächsten Planungsaufbau in den festen Rhythmus übernommen und als alte Versandtermine stillgelegt.

**Nach dem Odoo.sh-Update:** App aktualisieren, Planungsübersicht prüfen, den spontanen Rhythmus festlegen und anschließend auf **Production** den globalen Schalter sowie nur die gewünschten Newsletter-Arten wieder aktivieren. Auf Staging bleibt der Versand unabhängig davon gesperrt.

## Änderung 19.0.1.4.9 – Aktivierungsschalter zuverlässig speichern

- In **Einstellungen** und in jedem der drei Newsletter-Bereiche wird der tatsächlich gespeicherte Aktivierungszustand angezeigt. Daneben gibt es **Aktivieren** bzw. **Deaktivieren**. Der Klick schreibt den Wert direkt in die *bestehende* CleverReach-Konfiguration und öffnet anschließend denselben Datensatz erneut. Ein bloßer Wechsel des Häkchens ohne Speichern ist damit ausgeschlossen.
- Die drei Arten bleiben vollständig voneinander und vom globalen Hauptschalter unabhängig.
- Die bisherige Migration, die „Spontan“ bei jedem dafür relevanten Upgrade wieder aktivieren konnte, wurde korrigiert: Nur beim Erst-Upgrade von einer Version *vor* 19.0.1.4.8 wird der neue Schalter initial eingeschaltet. Bereits gespeichertes `False` wird bei späteren Upgrades nicht überschrieben.
- Die Vorschau-Berechnung schreibt beim bloßen Öffnen eines Formulars keine Konfigurationswerte mehr. Falls ein Kalendertermin nicht aktualisiert werden kann, bleibt die Änderung des Aktivierungsschalters gespeichert; der Sendeschutz gilt weiterhin.
- Zum Testen: jeweils alle drei Arten deaktivieren, Menü wechseln, Einstellungen erneut aufrufen; anschließend einzeln aktivieren. Die globale Aktivierung muss unverändert bleiben.

**Odoo.sh:** Modulordner im Repository ersetzen, pushen und die App **aktualisieren**; nicht deinstallieren. Nach der Aktualisierung die Oberfläche einmal neu laden.

## Änderung 19.0.1.4.8 – Newsletter-Arten unabhängig steuern

- Unter **Einstellungen** sowie in den drei jeweiligen Newsletter-Menüpunkten besitzt jede automatische Art ihren eigenen Aktivierungsschalter und eine eigene CleverReach-Empfängerliste: **2-wöchig**, **Diese Woche bei Groundlift**, **Spontan / neue Events**.
- Die globale Empfängerliste bleibt als **Fallback** erhalten, wenn bei einer Art keine eigene Liste ausgewählt wurde. Dadurch bleiben bestehende Installationen ohne Neu-Konfiguration versandfähig. Der manuelle Konzert-Newsletter behält seine freie Empfängerwahl und den globalen Fallback.
- Ein deaktivierter Typ wird nicht mehr automatisch erzeugt, vorbereitet oder versendet. Bereits geplante, noch nicht versendete Jobs dieser Art werden auf **Blockiert** gesetzt; versendete Jobs und andere Newsletter-Arten bleiben unverändert. Bei erneuter Aktivierung werden nur zukünftige, durch diese Deaktivierung blockierte Jobs wieder freigegeben. Alte, inzwischen fällige Jobs werden nicht nachträglich automatisch verschickt.
- Bei Änderung der Liste werden noch nicht versendete Jobs, die bisher die alte Standardliste dieses Typs verwenden, auf die neue Liste umgestellt. Individuell auf einem Job eingestellte andere Listen bleiben erhalten. Ein bereits in CleverReach vorbereiteter Entwurf wird bei Bedarf mit der neuen Liste neu angelegt (der alte CleverReach-Entwurf wird nicht versendet).
- Beim Modulupgrade wird **Spontan** einmalig auf aktiviert gesetzt, damit die bisher bestehende spontane Automatik nicht durch den neuen Schalter ungewollt ausgeschaltet wird. Bereits bestehende Termine, geplante Sendezeiten und die Newsletter-Historie werden nicht gelöscht.

**Update in Odoo.sh:** Ordner `gl_cleverreach_newsletter` im bestehenden Addons-Pfad ersetzen/pushen und die App **Groundlift CleverReach Event Newsletter** aktualisieren (nicht deinstallieren), damit die neuen Felder und die Migration angelegt werden. Anschließend die drei Empfängerlisten in den einzelnen Menüpunkten prüfen; leere Typ-Listen verwenden weiterhin den globalen Fallback.

# Groundlift CleverReach Event Newsletter für Odoo 19 SH

Dieses Modul erzeugt aus Odoo-Veranstaltungen automatisch HTML-Newsletter für CleverReach.

## Funktionsumfang

1. Sobald eine Veranstaltung im Odoo-Veranstaltungsmodul in die Phase **„Angekündigt“** verschoben wird, legt das Modul sie in eine Warteschlange.
2. Am nächsten Morgen ab der konfigurierten lokalen Uhrzeit, standardmäßig 06:00 Uhr, wird aus allen neuen angekündigten Veranstaltungen ein Newsletter erzeugt.
3. Die Newsletter-HTML-Vorlage ist in Odoo austauschbar. Die Standardvorlage enthält den Platzhalter `{{EVENTS_BLOCK}}`.
4. Für neue Eventnewsletter gilt ein Mindestabstand von 7 Tagen.
5. Der Watchdog verhindert innerhalb der Odoo-geplanten Newsletter mehr als einen Versandtermin pro Kalendertag.
6. CleverReach wird nicht mehr als Terminierungs-System verwendet: Odoo plant den Versand und ruft CleverReach erst zum fälligen Zeitpunkt zum Sofortversand auf.
7. Geplante Newsletter können über den Button **Sofort versenden** manuell sofort ausgelöst werden.
8. Alle 14 Tage erzeugt das Modul einen Newsletter mit den nächsten Veranstaltungen.
7. Bei mehreren Führungen wird nur die Führung mit der niedrigsten Teilnehmerzahl angezeigt; zusätzlich wird der Hinweis „Wir freuen uns auf Ihren Besuch unserer anderen Führungen!“ eingefügt.
8. CleverReach-Listen können importiert und global als Empfängerliste gewählt werden.
10. Jeder geplante Newsletter wird zusätzlich als `calendar.event` in Odoo eingetragen.



## Änderung in Version 19.0.1.4.7 – Claim unter dem Logo

- Der rote Claim direkt unter dem Groundlift-Logo lautet nun: **DIE EVENTLOCATION IN DER ALTEN BRAUEREI STEGEN AM AMMERSEE**.
- Bestehende gespeicherte Standardvorlagen werden beim Rendern auf die neue Version aktualisiert.

## Änderung in Version 19.0.1.4.6 – Newsletter-Kopf und Abmeldelink

- Die rote Beschriftung **„Newsletter“** direkt über der großen Überschrift wurde aus der Groundlift-Standardvorlage entfernt.
- Der finale Renderer entfernt diese Beschriftung zusätzlich aus älteren, bereits in Odoo gespeicherten Standardvorlagen.
- Am unteren Ende jedes gerenderten Newsletters wird ein dezenter, aber eindeutiger Link **„Newsletter abmelden“** mit der CleverReach-Abmelde-URL eingefügt, sofern die URL nicht bereits in der Vorlage vorhanden ist.

## Änderung in Version 19.0.1.4.2 – einheitliche Groundlift-Optik für automatische Newsletter

- Der 2-wöchige Newsletter, „Diese Woche bei Groundlift“ und spontane Newsletter verwenden nun dieselbe moderne Groundlift-HTML-Vorlage im Stil von `preview(2).html`.
- Die Standardvorlage liegt als `static/description/default_template.html` im Modul und bleibt über **CleverReach Newsletter → Newsletter-Vorlagen** austauschbar.
- Die Vorlage unterstützt weiterhin `{{EVENTS_BLOCK}}`, `{{NEWSLETTER_HEADING}}` und `{{PREHEADER}}`; zusätzlich kann `{{NEWSLETTER_INTRO}}` verwendet werden.
- Eventkarten werden zentral in `_render_event_block()` im neuen dunklen Kartenlayout mit fixierten Farben gerendert, damit mobile Dark-/Light-Mode-Autokorrekturen die Farben nicht umdrehen.
- Bestehende Datensätze der Vorlage **Groundlift Standardvorlage** werden beim Rendern automatisch auf die neue Standardvorlage aktualisiert, solange sie noch nicht die neue v2-Markierung enthalten. Eigene Vorlagen mit anderem Namen werden nicht überschrieben.

## Änderung in Version 19.0.1.2.3 – Sofortversand aus „Angekündigte Events"

Im Formular eines Eintrags unter **CleverReach Newsletter → Angekündigte Events** gibt es jetzt den Button **Sofort senden**. Der Button erzeugt für genau diesen Queue-Eintrag beziehungsweise dieses Event einen `new_events`-Newsletter mit der Überschrift **Jetzt neu bei Groundlift**, rendert den Newsletter, bereitet ihn bei CleverReach vor und released ihn sofort. Bei erfolgreichem Versand wird der Queue-Eintrag auf **Verwendet** gesetzt und mit dem erzeugten Newsletter-Auftrag verknüpft.


## Änderung in Version 19.0.1.2.2 – Website-Header-Bild und Newsletter-Kontrast

- Eventbilder im Newsletter bevorzugen jetzt standardmäßig `x_studio_website_header` aus `event.event`.
- Bestehende Konfigurationen mit altem Wert `image_1920` werden beim Rendering trotzdem korrekt behandelt: Wenn `x_studio_website_header` vorhanden und befüllt ist, wird dieses Feld zuerst verwendet.
- Dunkle Newsletter-Blöcke erzwingen nun weiße Schrift, damit E-Mail-Clients keine schwarze Schrift auf dunklem Hintergrund anzeigen.
- Der fehlerhafte Text `TICKETS ONLINE <br>ODER AN DER ABENDKASSE` wurde bereinigt und erscheint nun ohne sichtbares `<br>`.

## Änderung in Version 19.0.1.2.1 – CleverReach `time`-Integer-Fix

CleverReach kann bei `POST /mailings/{id}/release` den Fehler ``Invalid value specified for `time`. Expecting integer value`` zurückgeben, wenn der Release ohne gültigen Integer-Zeitwert aufgerufen wird. Diese Version sendet beim Sofortversand zuerst explizit `{"time": <aktueller Unix-Timestamp in UTC-Sekunden>}` und nutzt zusätzlich Query-Parameter-Fallbacks. Odoo bleibt weiterhin die Planungsinstanz; CleverReach wird nur zum fälligen Zeitpunkt released.


## Änderung in Version 19.0.1.2.4 – öffentliche Kategorie und sauberer Sofortversand

- Newsletter-Eventkarten verwenden für die Kategoriezeile nun bevorzugt `groundlift_public_category` aus `event.event` statt `event_type_id`.
- Der manuelle Sofortversand aus dem Reiter „Angekündigte Events“ schreibt keine interne Versandnotiz mehr in den öffentlichen Newsletter.
- Falls ältere, noch nicht versendete Newsletter-Aufträge diese interne Notiz bereits im HTML oder im Notizfeld enthalten, werden sie vor dem Sofortversand sauber neu gerendert und als neues CleverReach-Mailing vorbereitet.

## Installation in Odoo SH

### Variante A: über GitHub/Odoo SH

1. ZIP entpacken.
2. Den Ordner `gl_cleverreach_newsletter` in dein Odoo-SH-Repository unter `custom_addons/` oder direkt in den Addons-Pfad legen.
3. Committen und auf den gewünschten Branch pushen.
4. In Odoo Apps-Liste aktualisieren.
5. Nach **Groundlift CleverReach Event Newsletter** suchen und installieren.

### Variante B: manuell in einer Entwicklungsumgebung

1. ZIP entpacken.
2. Ordner in den Addons-Pfad kopieren.
3. Odoo neu starten.
4. Apps aktualisieren.
5. Modul installieren.

## CleverReach REST API für Dummies einrichten

### 1. OAuth-App in CleverReach erstellen

1. In CleverReach einloggen.
2. Zu **Account / Mein Account → Schnittstellen / Interfaces → REST API** gehen.
3. Neue OAuth-App erstellen.
4. REST API Version 3 verwenden.
5. Client ID und Client Secret kopieren.
6. Für das reine Lesen/Erstellen kann **Client Credentials** funktionieren. Für den tatsächlichen Versand/Release benötigt CleverReach je nach Account/App jedoch einen Benutzer-OAuth-Token mit passendem Scope. Dieses Modul unterstützt deshalb zusätzlich den **Authorization Code Flow** mit Refresh Token.


### 1b. Benutzer-OAuth für Versand/Release autorisieren

Der Fehler `Forbidden: invalid scope` bei `POST /mailings/{id}/release` bedeutet: CleverReach akzeptiert den aktuellen Token nicht für das Freigeben/Senden des Mailings. Das kann nicht per anderem Payload umgangen werden.

So gehst du nach dem Update vor:

1. In Odoo zu **CleverReach Newsletter → Einstellungen** gehen.
2. Die Konfiguration öffnen.
3. Im Feld **OAuth Redirect URI** die angezeigte URL kopieren. Standard ist: `https://deine-odoo-domain/gl_cleverreach/oauth/callback`.
4. In CleverReach bei der REST-API-App exakt diese Redirect/Callback URI hinterlegen.
5. In Odoo auf **CleverReach-Benutzer autorisieren** klicken.
6. Bei CleverReach einloggen und die App autorisieren.
7. Nach erfolgreichem Callback steht in Odoo ein **OAuth Refresh Token** und die gemeldeten **OAuth Scopes**.
8. Danach **Verbindung testen** klicken und anschließend den Newsletter erneut mit **Sofort versenden** auslösen.

Falls CleverReach danach weiterhin `invalid scope` meldet, fehlt der REST-API-App weiterhin die konkrete Freigabe für Mailings/Release/Senden. Dann muss CleverReach die App-Berechtigung aktivieren; das Modul zeigt dafür den vollständigen Fehler im Newsletter-Auftrag an.

### 2. Modul in Odoo konfigurieren

1. In Odoo zu **CleverReach Newsletter → Einstellungen** gehen.
2. Neue Konfiguration anlegen oder bestehende öffnen.
3. Client ID und Client Secret eintragen.
4. Absenderdaten eintragen:
   - Absendername: z. B. `Groundlift`
   - Absender-E-Mail: z. B. `info@groundlift.de`
   - Reply-To: z. B. `info@groundlift.de`
5. Auf **Verbindung testen** klicken.
6. Danach auf **Listen importieren** klicken.
7. Im Feld **Globale CleverReach-Empfängerliste** die gewünschte Liste auswählen.
8. Prüfen, ob die Phase in Odoo exakt **Angekündigt** heißt. Falls anders: Feld **announced_stage_name** anpassen.
9. Falls euer Eventbild nicht `image_1920`, sondern z. B. `x_studio_website_header` ist, im Feld **image_field_name** entsprechend ändern.
10. Konfiguration aktivieren.

## Vorlage austauschen

1. Zu **CleverReach Newsletter → Newsletter-Vorlagen** gehen.
2. Eine neue Vorlage anlegen oder die Standardvorlage öffnen.
3. HTML-Datei hochladen oder HTML direkt im Quelltextfeld einfügen.
4. Wichtig: Die Vorlage sollte den Platzhalter `{{EVENTS_BLOCK}}` enthalten.
5. Optional möglich:
   - `{{NEWSLETTER_HEADING}}`
   - `{{PREHEADER}}`
6. In den Einstellungen die gewünschte Vorlage auswählen.

Wenn eine hochgeladene CleverReach-Vorlage die Überschrift hart codiert enthält, ersetzt das Modul zusätzlich automatisch `UNSERE KOMMENDEN VERANSTALTUNGEN` durch die jeweilige Newsletter-Überschrift.

## Testablauf vor Livebetrieb

1. Konfiguration zunächst aktiv lassen, aber testweise eine interne Empfängerliste in CleverReach verwenden.
2. Ein Testevent in Odoo in die Phase **Angekündigt** verschieben.
3. Zu **CleverReach Newsletter → Angekündigte Events** gehen und prüfen, ob es in der Warteschlange steht.
4. In der Konfiguration **Neue Events jetzt prüfen** klicken.
5. In **Newsletter-Aufträge** den erzeugten Newsletter öffnen.
6. HTML prüfen.
7. Kalendereintrag prüfen.
8. In CleverReach prüfen, ob das Mailing als vorbereitet/Entwurf erscheint. Der Versandtermin bleibt in Odoo.
9. Danach erst die echte Empfängerliste auswählen.

## Wichtige Hinweise

- Die CleverReach API hat mit `setup_v2` Änderungen im neuen Editor. Das Modul versucht mehrere API-Payload-Varianten automatisch. Falls CleverReach bei eurem Account eine abweichende Payload verlangt, wird der vollständige Fehler im Newsletter-Auftrag gespeichert.
- CleverReach REST v3 verwendet für das tatsächliche Senden den Endpoint `POST /mailings/{id}/release`. Dieser Endpoint kann je nach CleverReach-App eine Sonderberechtigung beziehungsweise einen passenden Scope erfordern. Das Modul verwendet bewusst keinen `/send`-Endpoint, weil dieser für Mailings nicht dokumentiert ist.
- Das Modul nutzt CleverReach nicht mehr für geplanten Versand (`release` mit Zukunftszeitpunkt), sondern plant in Odoo. Ein Cronjob prüft alle 5 Minuten fällige Newsletter und löst dann den Sofortversand aus.
- Neu ab Version 19.0.1.2.0: Wenn Client Credentials beim Release mit `invalid scope` scheitern, kann ein CleverReach-Benutzer per Authorization Code Flow autorisieren. Odoo speichert dann einen Refresh Token und verwendet diesen für Versand/Release.
- Auf Odoo SH sollte das Python-Paket `requests` bereits verfügbar sein.
- Der Odoo-Server speichert Datumswerte in UTC. Das Modul rechnet über `timezone_name`, standardmäßig `Europe/Berlin`, in lokale Termine um.
- Der Watchdog schützt die vom Modul geplanten Newsletter. Fremde CleverReach-Mailings außerhalb von Odoo können nur dann sicher berücksichtigt werden, wenn deren geplante Versandzeiten über die CleverReach-API eindeutig geliefert werden.

## Relevante Felder für Groundlift

- Eventphase: `stage_id.name == "Angekündigt"`
- Kurzbeschreibung: bevorzugt `x_studio_event_kurzbeschreibung`, dann `subtitle`, dann `description`
- Eventbild: standardmäßig `image_1920`, ggf. auf `x_studio_website_header` ändern
- Ticketlink: versucht `x_studio_ticket_link`, `x_studio_event_ticketlink`, dann `website_url`

## Änderung in Version 19.0.1.3.0 – Dark-/Bright-Mode-Fix und manueller Einzel-Event-Newsletter

- Die HTML-Ausgabe wird beim Rendern jetzt nachträglich normalisiert: alte `bgcolor`-Attribute, weiße CleverReach-Innencontainer und bekannte Hellmodus-Hintergründe werden auf die Groundlift-Dark-Optik festgeschrieben. Dadurch bleiben die Newsletter in unterstützten Clients in Light Mode und Dark Mode visuell möglichst identisch.
- Die automatische Überschrift für neu angekündigte Events lautet jetzt **„Ganz neu in unserem Eventkalender“**.
- In den CleverReach-Einstellungen gibt es einen neuen Button **„Manueller Konzert-Newsletter“**. Dort wird genau eine Veranstaltung gewählt, daraus eine Vorschau erzeugt und über **„Abschicken“** sofort versendet.
- Für den manuellen Einzel-Event-Newsletter kann ein **ChatGPT API Key** in der Konfiguration hinterlegt werden. Die API erzeugt Betreff, Preheader, Intro, Kurztext und Stichwörter aus den Odoo-Veranstaltungsdaten. Ohne API-Key erzeugt das Modul einen sicheren Fallbacktext aus den vorhandenen Eventdaten.
- Die Kontextzeile wird automatisch aus dem Termin abgeleitet: **„Für Kurzentschlossene“** bei morgen/übermorgen, **„Diese Woche in der Groundlift Creative World“** bei Terminen in der laufenden Woche, sonst **„Ganz neu in unserem Eventkalender“**.

## Änderung in Version 19.0.1.4.0 – übersichtliche Newsletter-Planung

Diese Version strukturiert die Einstellungen neu in die Reiter:

1. **2-wöchiger Newsletter** – Standard: Montag 17:00 Uhr, Tag/Uhrzeit änderbar, mit Voransicht.
2. **Diese Woche bei Groundlift** – Standard: Mittwoch 17:00 Uhr, Tag/Uhrzeit änderbar, versendet nur, wenn in der laufenden Woche noch Veranstaltungen stattfinden. Der Zeitraum läuft bis einschließlich Sonntag.
3. **Spontane Newsletter** – Warteschlange für neu angekündigte Veranstaltungen, Überschrift „Ganz neu in unserem Eventkalender“, mit Voransicht.
4. **Planungsübersicht** – kommende Newsletter als Liste mit Button **Voransicht** und **Sofort senden**.
5. **Einstellungen** – CleverReach, ChatGPT, Event-Felder, Absender, Watchdog und Listen gebündelt.

Zusätzlich wurde ein Duplikatschutz ergänzt:

- Newsletter mit identischem Veranstaltungsinhalt werden nicht erneut erzeugt.
- Wenn in einem Zeitraum keine Veranstaltungen gefunden werden, wird kein leerer Newsletter erstellt.
- Der Diese-Woche-Newsletter wird pro Kalenderwoche und identischem Event-Set nur einmal erzeugt.
- Der 2-wöchige Newsletter wird nicht erneut gesendet, wenn sich der Veranstaltungsinhalt gegenüber einem bereits geplanten oder versendeten Newsletter nicht geändert hat.


## Änderung in Version 19.0.1.4.4 – Planungsübersicht, tägliche Vorschau und HTML-Bearbeitung

- Die Planungsübersicht zeigt nur noch Newsletter mit geplantem Versandtermin innerhalb der kommenden 3 Monate.
- Beim Öffnen der Planungsübersicht und zusätzlich täglich per Cron wird die Vorschauplanung für die kommenden Newsletter aktualisiert.
- Neue angekündigte Veranstaltungen aktualisieren die Planung sofort, sobald sie in die Warteschlange aufgenommen werden.
- Wenn ein 2-wöchiger Newsletter und „Diese Woche bei Groundlift“ in derselben Kalenderwoche geplant sind, werden die Veranstaltungen aus „Diese Woche bei Groundlift“ aus dem 2-wöchigen Newsletter entfernt.
- Jeder geplante Newsletter kann in der Planungsübersicht über „HTML editieren“ im Quelltext angepasst werden. Manuell bearbeitetes HTML wird durch die tägliche Vorschauaktualisierung nicht überschrieben.


## Änderung in Version 19.0.1.4.5 – Menüstruktur der Benutzeroberfläche

- Die bisherigen Konfigurations-Reiter für den 2-wöchigen Newsletter, „Diese Woche bei Groundlift“, spontane Newsletter und Einstellungen sind als eigene Einträge in die obere Menüleiste gewandert.
- Die technischen CleverReach-Aktionen Verbindung testen, Benutzer autorisieren, Listen importieren und Planungsübersicht öffnen liegen nun im Menüpunkt „Einstellungen“.
- Der Header-Button „Manueller Konzert-Newsletter“ wurde aus der Einstellungs-Zwischenleiste entfernt; der Wizard bleibt über die Menüleiste erreichbar.
- Die Newsletter-Funktionalität wurde nicht verändert.


### 19.0.1.4.10 – Veranstaltungsdatum beim tatsächlichen Versand

- Die Einstellungen-Vorschau des 2-wöchigen Newsletters verwendet jetzt den nächsten geplanten Sendetag statt immer das aktuelle Datum.
- Unmittelbar vor jedem Versand eines 2-wöchigen oder Diese-Woche-Newsletters werden Veranstaltungen nach der tatsächlichen lokalen Versandzeit neu ausgewählt und automatisch generiertes HTML erneut gerendert. Ein bereits vorbereitetes CleverReach-Mailing mit veraltetem HTML wird nicht freigegeben; stattdessen wird bei Bedarf ein aktuelles Mailing erzeugt.
- Wenn keine kommenden Veranstaltungen mehr vorhanden sind, wird nicht versendet. Bei manuell bearbeitetem HTML und inzwischen geänderter Eventauswahl wird der Versand zur manuellen Prüfung angehalten statt bearbeitetes HTML stillschweigend zu überschreiben.

### Schedule defaults (19.0.1.5.1)

- **Diese Woche bei Groundlift:** Tuesday, 17:00, weekly.
- **2-wöchiger Newsletter:** Thursday, 18:00, every 14 days.
- **Spontane Newsletter / neue Events:** Sunday, 17:00, every 14 days.
- The planning overview is forward-looking from the current moment through the next two months, even while sending is disabled.

## Sicherheitsupdate 19.0.1.5.3

Siehe [UPDATE_19.0.1.5.3.md](UPDATE_19.0.1.5.3.md) für den verbindlichen neuen Startzustand, die zentrale Einstellungsseite und Deployment-Hinweise. Bei Widersprüchen zu früheren Versionshinweisen gilt diese neue Dokumentation.
