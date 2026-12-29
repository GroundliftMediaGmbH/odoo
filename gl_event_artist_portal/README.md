# GROUNDLIFT Künstler- und Agenturportal – Odoo 19 SH

## Installation

1. Das Verzeichnis `gl_event_artist_portal` vollständig ins Odoo.sh-Addons-Repository legen und nach GitHub pushen.
2. Benötigt die bereits vorhandenen Module `gl_event_guestlist` und `groundlift_graphics` sowie `website` und `mail`.
3. In Odoo Apps aktualisieren, **Groundlift Künstler- & Agenturportal** aktualisieren.
4. Vor der produktiven Verwendung auf Odoo.sh **Staging** testen. Eine E-Mail wird **nicht** beim GitHub-Push aus diesem ZIP heraus verschickt; erst Odoo verarbeitet die Mail nach Installation und Phasenwechsel oder nach Klick auf den Testbutton.

## Ablauf

**Wichtig ab 19.0.2.0.2:** Der nachstehend beschriebene erweiterte Ablauf gilt ausschließlich für Veranstaltungen, die **nach der Installation dieses Updates** neu angelegt werden. Bereits bestehende Veranstaltungen behalten ausschließlich ihr bisheriges Portal für Ticketübersicht, Gästeliste und Abendkasse in der Phase „Angekündigt“. Siehe „Bestandsschutz / Stichtag Modulupdate“ am Ende dieser Datei.


- Veranstaltung wird erstmals nach **Gebucht** verschoben: genau eine Einladung pro Veranstaltung wird in die Odoo-E-Mail-Warteschlange gestellt. Die Einführung ist im Reiter **Info für Band/Agentur** individuell editierbar. Platzhalter: `{event}` und `{portal_url}`. Das Odoo-CRM-Kontaktfeld **Vertrag: Künstler / Agentur** erscheint in diesem Reiter und zusätzlich (sofern per Studio vorhanden) im Reiter **Vertragsdaten**.
- **Staging, Dev und unbekannte Umgebungen**: Versand nur an `julius@groundlift.de` (`[STAGING TEST]` im Betreff); Produktion: an `artist_portal_contract_contact_id.email`. Ein gezielter Testbutton sendet immer nur an Julius. Ohne SMTP-Konfiguration oder bei neutralisiertem Odoo.sh-Staging kann die Warteschlange den Versand nicht ausführen.
- Optional Systemparameter `gl_event_artist_portal.test_mode=1` erzwingt Testmodus; `gl_event_artist_portal.delivery_mode=production` erlaubt Produktivversand, falls `ODOO_STAGE` in eurem Production-Branch fehlt. Hat `ODOO_STAGE` den Wert `staging` oder `dev`, bleibt Testmodus unabhängig von `delivery_mode` erzwungen. Produktionsadresse nur aktivieren, nachdem ihr den Test geprüft habt.
- Button **Einladung erneut senden** für nachträglich hinterlegte Kontakte, ohne den automatischen Einmalversand zu verändern.
- Portal ist in **Gebucht** und **Angekündigt** erreichbar; Gästeliste/Abendkasse bleiben wie bislang ausschließlich in **Angekündigt** verfügbar. Ab Abrechnung/Beendet werden Gästeliste und Uploads gesperrt; stattdessen erscheint der GEMA-Link, sofern hinterlegt.
- Tech-/Hospitality-Rider schreiben direkt in `event.event.x_studio_tech_rider` bzw. `event.event.x_studio_hospitality_rider` (PDF/DOC/DOCX, je max. 20 MB).
- Pro Veranstaltung mehrere Fotos in **1:1**, **Querformat**, **Hochformat** (max. 20 je Format, je 12 MB). Das erste quadratische Foto wird unmittelbar ins Eventbild (`image_1920`, daraus abgeleitet `image_1024`) übernommen.
- Kurzer Pressetext → `x_studio_event_kurzbeschreibung`, langer Pressetext → `description` (Eventbeschreibung). HTML wird escaped, sodass eingesandte Texte keine HTML/Script-Injektion erlauben.
- Sobald eine dieser Textangaben intern in Odoo verändert wird, sperrt das Portal **das jeweilige Textfeld**, nicht zwingend das andere. Sobald das Eventbild intern oder die Grafik bearbeitet wurde, werden **alle Fotos** gesperrt. Die Sperren stehen im Backend und können durch Groundlift bewusst wieder aufgehoben werden.
- Wenn mindestens ein Foto **und beide Pressetexte** vorhanden sind, legt das Portal einen zugeordneten Datensatz `gl.graphics.poster` an und überträgt Bilddaten und Kurzbeschreibung in den Grafikeditor (Quadrat/Querformat auf passende Bildelemente). Hochformate bleiben als eigenständige Bilder in der Pressegalerie.

## Wichtige Grenze: erstes Rendering

**Der vorhandene Grafikeditor rendert ausschließlich im Browser via Canvas.** Dieses Add-on kann deshalb ohne zusätzlichen serverseitigen Renderer **noch kein fertiges Bild/alle Ausspielformate im Hintergrund berechnen**. Die Grafik ist automatisch vorbereitet, der tatsächliche erste Render erfolgt erst beim Öffnen und Speichern im Grafikeditor. Die App verspricht keine bereits gerenderten PNG/JPG-Dateien und überschreibt keine bestehenden, bereits bearbeiteten Grafiken. Für ein vollständig unbeaufsichtigtes erstes Rendering wäre eine gesonderte headless Browser-/serverseitige Renderlösung erforderlich.

## Datenschutz/Sicherheit

- Token-URL pro Veranstaltung; sämtliche Upload-/Lösch-/Bildrouten prüfen Token, Phase und Event-Zugehörigkeit erneut. Kein Zugriff über abweichende Event-/Foto-IDs.
- POST-Formulare nutzen Odoo-CSRF. Uploads werden per Byte-Signatur/Pillow validiert und größenbegrenzt. Nur interne Benutzer besitzen ACLs auf Pressebilder; öffentlich werden Fotos ausschließlich über den Eventtoken ausgeliefert.
- Bestehende Gästelistenregeln/Überbuchungsschutz bleiben erhalten.

## Feldnamen aus den gelieferten Screenshots

`x_studio_tech_rider` · `x_studio_hospitality_rider` · `x_studio_event_kurzbeschreibung` · `image_1024` / Basisbild `image_1920` · `description`. Sollten diese Studio-Felder auf einem anderen Branch anders heißen, bitte vor Installation/Abnahme die tatsächlichen technischen Feldnamen prüfen.


## Update 19.0.2.0.1
- Das quadratische Pressebild (1:1) wird nun als primäres Standardbild in die Grafik-App übernommen. Querformat und Hochformat bleiben zusätzlich formatbezogen verfügbar.


## Update 19.0.2.0.2 – Bestandsschutz / Stichtag Modulupdate

- **Bestehende Odoo-Veranstaltungen** (auch zukünftige Termine und bisherige Portal-Links)
  bleiben im **bisherigen Gästelistenportal**: nur bei `Angekündigt`, mit
  Ticketübersicht, Gästeliste und Abendkasse. Es gibt keine neuen Uploads,
  Pressetexte, Bild-/Grafikübergaben oder automatischen Einladungsmails.
- **Erst nach dem Update neu angelegte Veranstaltungen** (unabhängig vom
  Aufführungsdatum, auch beim Duplizieren) erhalten automatisch den erweiterten
  Portalmodus: bereits ab `Gebucht` mit Uploads / Einladung, ab
  `Angekündigt` zusätzlich Gästeliste und Ticketübersicht.
- Technisch: persistentes `artist_portal_extended_enabled` ist **default=False**
  für sämtliche vorhandenen Datensätze; nur `event.event.create()` setzt es bei
  neu angelegten Events auf True. Keine Datumsvergleiche, rückwirkenden
  Massenschreibungen oder Änderungen an bestehenden Eventdaten.
- Die bestehenden Links, Zugriffstokens und Gästelisteneinträge werden nicht
  gelöscht. Bereits von einer früheren Version importierte Pressebilder und
  Texte werden nicht gelöscht, aber im Bestandsportal nicht mehr angeboten.
- Die Backend-Registerkarte `Info für Band/Agentur` zeigt bei bestehenden
  Events nur den bisherigen Link/QR-Code und Portalstatus. Die zusätzlichen
  Bereiche sind nur bei neu angelegten Events sichtbar.
- **Prüfung nach Modulupdate in Staging:** ein bestehendes `Angekündigt`-Event
  und seinen alten Link öffnen (nur Gästeliste); bestehendes Event von
  `Neu` auf `Gebucht` bewegen (keine Mail); danach ein neues Event anlegen
  und auf `Gebucht` bewegen (Einladung nur an Julius im Testmodus, Medienbereich
  sichtbar); anschließend `Angekündigt` testen (beide Funktionsbereiche).


## Update 19.0.2.0.3 – Pressetext & Odoo-Benachrichtigungen

- Das Portal verwendet für **Pressetext lang** ausschließlich das neue interne Feld
  `artist_portal_press_long` (standardmäßig leer). Die Odoo-Vorlagenbeschreibung
  `description` wird **nicht** mehr in das Formular vorbefüllt.
- Erst wenn ein Künstler einen Langtext eingibt, geht er nach `description`;
  wenn nur der Kurztext gespeichert wird, bleibt die vorhandene Odoo-Beschreibung
  unverändert. Ein bereits eingereichter Langtext kann vom Künstler gelöscht
  werden, solange Groundlift ihn nicht bearbeitet/gesperrt hat.
- Der Automatikstart der Grafik-App verlangt nun ausdrücklich einen vom Künstler
  eingereichten Langtext, ein Bild und eine Kurzbeschreibung; Odoo-Vorlagentext
  alleine zählt nicht als Presseabgabe.
- Nach neu hochgeladenen Pressefotos **oder** eingereichten/geänderten Pressetexten:
  To-do-Aktivität und Live-Benachrichtigung für `event.event.user_id`.
- Techrider: an interne Odoo-Benutzer aus `x_studio_techn_leitung`;
  Hospitality Rider: aus `x_studio_organisation_service`.
  Unterstützt Studio-Felder, die interne `res.users`, deren `res.partner` oder
  `hr.employee` mit `user_id` referenzieren. Nicht zugeordnete Kontakte erhalten
  aus Datenschutzgründen **keine** externe E-Mail; im Serverlog steht ein Hinweis.
- Der Schalter **Odoo-Benachrichtigungen für Portal-Uploads** steht im Backend,
  Reiter „Info für Band/Agentur“. Standardmäßig für neue Events aktiv.
- **Push-Grenze:** Odoo-Toast live bei geöffneter Sitzung und dauerhaftes Odoo-To-do;
  keine Betriebssystem-/Mobil-Pushmeldung bei geschlossenem Browser.
- Bestehende Veranstaltungen behalten den Bestandsschutz aus 19.0.2.0.2.
- Bereits vor 19.0.2.0.3 über das Portal eingereichte Langtexte werden nicht
  automatisch von event.description nach artist_portal_press_long übernommen,
  da sich Vorlagentexte und Künstlerabgaben historisch nicht sicher unterscheiden lassen.


## Update 19.0.2.0.4 – Globale Standardwerte

Unter **Einstellungen → Allgemeine Einstellungen → GROUNDLIFT Künstlerportal** können
Administratoren nun folgende Werte zentral speichern:

- **Standard-E-Mail-Text** der Portal-Einladung inklusive `{event}` und `{portal_url}`.
- **Standard – Technische Leitung** (interner Odoo-Benutzer).
- **Standard – Organisation Service** (interner Odoo-Benutzer).

Die Defaults erscheinen bereits im **Neu anlegen**-Formular und werden **nur beim
erstmaligen Anlegen** einer Veranstaltung in deren individuelle Felder kopiert. Bestehende Veranstaltungen, ihre individuellen
Einladungstexte und Personenzuordnungen werden **nicht rückwirkend** geändert.
Bereits ausdrücklich im Erstellungsformular/über API übermittelte Werte, auch
eine bewusste Leerauswahl, werden nicht durch Standardwerte überschrieben.
Der Einladungstext bleibt im Reiter **Info für Band/Agentur** pro neuem Event
bearbeitbar. Die Platzhalter werden erst beim Versand ersetzt. Ohne `{portal_url}`
wird der persönliche Link weiterhin am Ende der E-Mail angefügt.

Die Standardpersonen werden in die vorhandenen Studio-Felder
`x_studio_techn_leitung` und `x_studio_organisation_service` geschrieben.
Unterstützt werden Many2one-/Many2many-Verknüpfungen zu `res.users`,
`res.partner` oder `hr.employee` (mit zugeordnetem Odoo-Benutzer).
Bei abweichenden Feldtypen / nicht zugeordneten Mitarbeitern wird nichts
Unpassendes eingetragen und der Serverlog nennt den Grund.

**Staging-Prüfung:** Im Einstellungsmenü Text und zwei Mitarbeiter setzen,
neues Event anlegen, im Reiter *Info für Band/Agentur* den Text prüfen,
Techn. Leitung und Organisation Service im Event prüfen, einen individuellen
Text/Mitarbeiter ändern und kontrollieren, dass eine nachfolgende Änderung
an den globalen Standards dieses Event nicht beeinflusst. Ein vor dem Update
angelegtes Event unverändert lassen. Testmail aus Odoo nur an Julius.


## Update 19.0.2.0.5 – Einstellungen unter Odoo 19 repariert

Das mehrzeilige Textfeld `gl_artist_default_introduction` wird nun ausdrücklich
über `get_values()` / `set_values()` in `ir.config_parameter` gespeichert. Odoo
19 erlaubt `config_parameter=` nicht direkt für `fields.Text`; dadurch hatte
das Öffnen der Einstellungen einen RPC_ERROR verursacht. Die beiden auswählbaren
Standardmitarbeiter bleiben als native Many2one-Konfigurationsfelder erhalten.
Das Update greift nicht in bestehende Veranstaltungsdaten ein.


## Update 19.0.2.0.6 – GEMA / selektive Alt-Events / Discuss-Benachrichtigungen

- Im Reiter **Info für Band/Agentur** das neue Feld **GEMA-Link für Künstler/Agentur** befüllen (vollständiges http(s)-URL). In **Abrechnung** und **Beendet** zeigt der bestehende Token-Link ausschließlich den GEMA-Abschnitt. Ohne URL erscheint der Hinweis, dass der Link noch fehlt. Gästeliste und Uploads sind ab Abrechnung gesperrt. Auch bisherige Veranstaltungen können den GEMA-Abschnitt nutzen.
- Jedes Event hat vier separate Freigaben (Bilder, Pressetext, Technical Rider, Hospitality Rider). **Standard** bewahrt das bisherige Verhalten: alte Events aus, neue Events an. **Anzeigen/Ausblenden** überschreibt die Freigabe nur für dieses Event. Alt-Events erhalten keine rückwirkenden Einladungsmails. Freigaben gelten auch serverseitig für alle POST- und Bildrouten. Uploads für Alt-Events bleiben in der gewohnten Phase **Angekündigt**.
- Upload-Benachrichtigungen werden jetzt als **Odoo-Discuss-Posteingangsbenachrichtigungen** mit `mail.message` / `mail.notification` an die jeweils verantwortlichen internen Nutzer gesendet, auch wenn der Nutzer als allgemeine Zustellpräferenz E-Mail hinterlegt hat; es werden für diesen Benachrichtigungstyp **keine SMTP-Mails** und **keine simple_notification-Popups** erzeugt. Die bestehende To-do-Aktivität je Event bleibt erhalten.
- Die zuerst hochgeladene quadratische Presseaufnahme bleibt das Standardbild für die Grafik-App; ansonsten wurde der Grafikeditor nicht verändert.
- **Staging-Prüfung:** Altes Event in Angekündigt: Bereiche einzeln auf Anzeigen stellen, alle nicht aktivierten Bereiche fehlen; im Backend GEMA-Link setzen und auf Abrechnung wechseln: nur GEMA. Beim neu angelegten Event weiterhin alle Medien in Gebucht/Angekündigt, danach ausschließlich GEMA. Upload von Foto/Text/Ridern -> Odoo-Nachrichtenmenü „Benachrichtigungen“ des passenden Mitarbeiters prüfen; kein Popup.


## Update 19.0.2.0.7 – Setliste und Rider-Bestätigungen

- Im bestehenden GEMA-Abschnitt des Künstlerportals (Phasen **Abrechnung**/**Beendet**, auch für Altveranstaltungen) gibt es „Setliste wurde eingereicht“ als erforderliches Häkchen und eine Bestätigungsschaltfläche. Das Setzen ist einmalig; eine wiederholte POST-Anfrage erzeugt **keine zweite Benachrichtigung**. Der Veranstaltungsverantwortliche (`user_id`) erhält dieselbe dauerhafte Odoo-Discuss-Benachrichtigung und To-do-Aktivität wie bei Presse-Uploads (sofern Event-Benachrichtigungen aktiviert sind). Der Status samt Datum ist im Backend sichtbar.
- Backend **Info für Band/Agentur → Rider-Bestätigungen**: getrennte Häkchen für Technical Rider und Hospitality Rider. Sobald Groundlift den jeweiligen **vorliegenden** Rider bestätigt, wird auf dem Künstlerportal „durch Groundlift bestätigt“ angezeigt und eine E-Mail aus der Odoo-Warteschlange an den Vertragskontakt vorbereitet. Ohne entsprechenden Upload oder (in Produktion) ohne E-Mail beim Vertragskontakt wird die Bestätigung mit einer hilfreichen Fehlermeldung zurückgewiesen. Ein ersetzter Rider setzt seine vorherige Bestätigung zurück; erst erneute Bestätigung verschickt wieder eine Mail.
- Unter **Einstellungen → Allgemeine Einstellungen → GROUNDLIFT Künstlerportal** stehen zwei unabhängig bearbeitbare mehrzeilige **globale Bestätigungsmail-Texte**. Platzhalter: `{event}`, `{rider}`, `{portal_url}`. Ist der Portal-Link-Platzhalter nicht vorhanden, hängt das System den Link an. Im Staging gehen E-Mails ausschließlich an `julius@groundlift.de`, nicht an Künstler/Agenturen; eine neutralisierte Odoo-Staging-Datenbank kann den tatsächlichen Versand unterbinden. Die Checkbox-/Benachrichtigungsfunktion bleibt davon unabhängig.
- Die bestehenden Portal-Abschnittsfreigaben für Altveranstaltungen bleiben unverändert. Die Rider-Bestätigung wird während der Upload-Phasen am jeweiligen Rider angezeigt; in „Abrechnung“/„Beendet“ erscheinen bestehende Bestätigungen zusätzlich schreibgeschützt im GEMA-/Setlisten-Abschnitt (keine Rider-Uploads). Bei einer Altveranstaltung mit einzeln freigeschaltetem Rider ist der Vertragskontakt im Backend editierbar, damit die Bestätigungsmail einen Empfänger hat.

**Staging-Test:** bestehende Veranstaltung in Abrechnung öffnen, Setlisten-Häkchen bestätigen und Odoo-Benachrichtigungen bei `Verantwortlich` prüfen; Häkchen erneut POSTen, keine Duplikate. Event mit Tech-/Hospitality-Rider öffnen, im Backend nacheinander bestätigen, Künstlerportalstatus und Mail-Warteschlange an Julius prüfen; Rider erneut hochladen und Status erneut prüfen. Neue globale Mail-Presets speichern und Odoo-Einstellungen erneut öffnen.


## Update 19.0.2.0.8 – klare Phasen und Video-Angebot

- **Gebucht:** Medien/Rider (bei Alt-Veranstaltungen nur je freigeschaltetem Bereich); nicht mehr in Angekündigt. Upload-POSTs sind nach Verlassen von Gebucht serverseitig gesperrt.
- **Angekündigt:** nur vier globale Vimeo-Videos, Anfrage zur Eventaufzeichnung, Live-Ticketstand und Gästeliste/Abendkasse.
- **Abrechnung/Beendet:** nur GEMA-Link und Setlistenbestätigung; Riderbestätigungen sind dort ausgeblendet.
- Die vier Vimeo-URLs und ihre Titel sind global unter Einstellungen → GROUNDLIFT Künstlerportal änderbar. Nur HTTPS-Vimeo-Links, kein ungefiltertes Embed-HTML.
- Der Kontaktformular-Text erscheint als Chatter-Kommentar direkt am jeweiligen `event.event` (nicht als versandte E-Mail). Token, CSRF, 3.000-Zeichenlimit, Honeypot und 30-Sekunden-Sperre schützen die öffentliche Route.
- Staging-Test: Installation/Modul-Upgrade in eurer konkreten Odoo-19-SH-Datenbank und Sichtprüfung der Vimeo-Einbettung sind noch erforderlich.


## Update 19.0.2.0.9 – Video-Angebot bereits in Angebot und Gebucht

- **Angebot**: vier Videos und Kontaktformular im Künstlerportal; kein Upload, kein Ticketstand und keine Gästeliste. Ein vorhandener Portal-Zugriffstoken macht den Link schon in dieser Phase nutzbar; die automatische Einladungsmail bleibt erst bei „Gebucht“.
- **Gebucht**: Video-Angebot/Kontaktformular zusätzlich zu den ggf. freigeschalteten Medien-Uploads.
- **Angekündigt**: Video-Angebot/Kontaktformular plus Live-Ticketstand, Gästeliste und Abendkasse.
- **Abrechnung/Beendet**: nur GEMA-Link und Setlistenbestätigung; weder Videos noch Kontaktformular. Die Video-Kontaktroute prüft dieselben Phasen serverseitig.
- Die Video-URLs und -Titel bleiben unverändert global konfigurierbar.


## Update 19.0.2.0.10 – Backend-Layout im Tab „Info für Band/Agentur“

- Der Einladungstext liegt nicht mehr in einer zusätzlich verschachtelten Odoo-Gruppe, die die ohnehin halbbreite Spalte erneut in zwei Spalten geteilt und den mehrzeiligen Text extrem schmal gerendert hat.
- Die Textarea belegt die volle Breite der rechten Sektion; die beiden Mail-Buttons bekommen gemeinsam eine umbruchfähige Zeile. Hinweise unter den übrigen Sektionen belegen jeweils die ganze Sektionsbreite.
- Keine Änderungen an Datenfeldern, Zugangsberechtigungen, Phasen, E-Mails oder öffentlichen Portalfunktionen.


## Update 19.0.2.0.11 – Globale Videotexte und einklappbare Portalabschnitte

- Unter **Einstellungen → GROUNDLIFT Künstlerportal → Videos im Künstlerportal**
  sind **Videoangebot – Slogan** und **Videoangebot – Rubrik** jetzt global änderbar.
  Die bisherigen Texte bleiben Standard. Sie werden bei jedem Portalaufruf aus
  `ir.config_parameter` gelesen, also nicht in die Veranstaltung kopiert.
- Die acht Hauptabschnitte GEMA, Rider, Pressetexte, Pressebilder, Videoangebot,
  Live-Ticketstand, Gästelisten-Eintragung und bestehende Einträge sind mit
  nativen HTML-`details`-Elementen einzeln einklappbar. Standardmäßig bleibt
  nur die anklickbare Überschrift mit Pfeil sichtbar. Die Live-Statistiken
  liegen jetzt innerhalb des Ticketstand-Abschnitts.
- Inaktive Portalhinweise und die Nachricht zur noch nicht freigeschalteten
  Gästeliste bleiben sichtbar, statt irrtümlich hinter einer Klappe zu
  verschwinden. Die Kontakt- und Gästelistenformulare sowie der Vimeo-Player
  funktionieren innerhalb der aufgeklappten Bereiche unverändert.


## 19.0.2.0.12
- Alle acht aufklappbaren Hauptabschnitte im Künstlerportal sind beim Laden standardmäßig geöffnet; die Überschriften bleiben anklickbar zum Einklappen.


## 19.0.2.0.13 – GEMA und Live bei Groundlift je Event steuern

Im Tab **Info für Band/Agentur → Portalbereiche je Veranstaltung** gibt es
jetzt zwei zusätzliche Auswahlen **Live bei Groundlift** und **GEMA**, jeweils
**Standard / Anzeigen / Ausblenden**.

- **Standard**: Für beide Bereiche bleiben die bisherigen Regeln unverändert,
  auch bei Bestandsveranstaltungen. Videoangebot und Kontaktformular in
  Angebot/Gebucht/Angekündigt; GEMA-Link und Setliste in Abrechnung/Beendet.
- **Anzeigen**: Bereich in den dafür vorgesehenen Phasen aktivieren.
- **Ausblenden**: Den Bereich bei genau dieser Veranstaltung deaktivieren.
  Die POST-Routen für Video-Anfrage und Setlistenbestätigung prüfen dieselbe
  Freigabe, nicht nur die visuelle Darstellung.
- Live-Ticketstand/Gästeliste und die vier alten Medien-Auswahlen bleiben
  unverändert. Eine bisherige Veranstaltung wird nicht nachträglich erweitert.

**Test in Staging**: Ein neues sowie ein altes Event jeweils in Angebot,
Gebucht, Angekündigt, Abrechnung und Beendet prüfen; Video auf Ausblenden
setzen und Video-Anfrage-POST ablehnen; GEMA auf Ausblenden setzen und
Setlisten-POST ablehnen; anschließend Standard wiederherstellen.


## 19.0.2.0.14 – Vertragskontakt bei Bestandsveranstaltungen

Das Feld `artist_portal_contract_contact_id` ist bei **allen** Veranstaltungen im Reiter „Info für Band/Agentur“ sichtbar und – sofern die Studio-Seite gefunden wird – zusätzlich in „Vertragsdaten“. Für bestehende Veranstaltungen bleiben Einladungstext, erneuter Mailversand und Medienportal unverändert deaktiviert, sofern sie nicht anderweitig freigeschaltet wurden. Allein das Ausfüllen des Kontakts verschickt keine E-Mail.

## Update 19.0.2.0.16 – Separate Ticket-Summenlinks (z. B. Gastronomie)

Der bestehende öffentliche Künstler-/Agenturportal-Link und alle bisherigen
Portalbereiche, Einladungen, Gästelisten, Phasenregeln und Token bleiben
unverändert. Neue Summenlinks können bei Bestandsveranstaltungen ebenso wie
bei neu angelegten Veranstaltungen und unabhängig von der Eventphase
eingerichtet werden.

### Einrichtung

1. Im Backend eine Veranstaltung öffnen → Reiter **Info für Band/Agentur** →
   **Ticket-Summenlinks (z. B. Gastronomie)** → Eintrag hinzufügen.
2. Eine öffentliche Bezeichnung vergeben, z. B. „Essen am 18.12.“.
3. Je Zeile zuerst die Veranstaltung, danach die gewünschte Ticketkategorie
   auswählen. Es können mehrere Ticketarten einer Veranstaltung sowie
   Ticketarten weiterer Veranstaltungen (derselben Firma) kombiniert werden.
   Die zugehörige Veranstaltung ist dabei nur der Ablageort des Links.
   Dieselbe Ticketkategorie lässt sich pro Link nur einmal auswählen.
4. Den Eintrag und die Veranstaltung speichern. Der **Freigabelink** erscheint
   in der Liste, wenn der Link aktiv ist und gültige Ticketkategorien
   ausgewählt wurden. Den Link kopieren und an die Gastronomie weitergeben.
   Je Veranstaltung können mehrere unabhängige Summenlinks angelegt werden.
5. Die Empfänger sehen ohne Odoo-Anmeldung nur Bezeichnung und Gesamtzahl.
   Beim Öffnen und anschließend jede Minute wird die Seite neu geladen.
   Es gibt keine Ticketdetails, Preise, Teilnehmernamen oder Gästelisten.
6. **Link aktiv** deaktivieren, um einen Link zu sperren. Über **Link neu
   erzeugen** lässt sich der bisherige Link dauerhaft ungültig machen.
   Die Freigabe ist von den Künstlerportal-Phasen und -Tokens getrennt.

### Zählweise

Die Summe verwendet für jede ausgewählte reguläre Ticketkategorie genau den
Odoo-Wert `seats_taken`, den das vorhandene Artist Portal in seiner Spalte
„Verkauft“ anzeigt. Es handelt sich nicht um eine zusätzliche Prüfung des
Zahlungsstatus anhand von Rechnungen oder Zahlungen. Nicht verkaufte
Gästelisten-/Abendkassenreservierungen und interne Gästelisten-Sammeltickets
werden nicht zusätzlich gezählt; stornierte Registrierungen werden gemäß dem
bestehenden Odoo-Zähler berücksichtigt bzw. nicht gezählt. Ein verkaufter
Teilnehmerplatz zählt einmal, unabhängig vom Ticketpreis. Es werden nur die
explizit ausgewählten Ticketdatensätze summiert, keine anderen Tickets einer
ausgewählten Veranstaltung und keine künstlichen Sammeltickets.

### Abnahme in Odoo.sh Staging

- Zwei Veranstaltungen mit unterschiedlichen Ticketarten verwenden; z. B.
  25 und 35 Tickets mit Essen, außerdem weitere normale Tickets.
  Erwartete Anzeige für den Summenlink mit beiden Essens-Ticketarten: 60.
- Verkauf einer weiteren ausgewählten Ticketkategorie simulieren und den
  Summenlink neu laden: 61; einen Teilnehmer dieser Kategorie stornieren: 60
  (der Wert muss stets der Summe der bisherigen „Verkauft“-Spalten entsprechen).
- Einen zweiten Link mit anderer Ticketauswahl erstellen und separat prüfen.
- Link im privaten Browserfenster öffnen; ungültigen oder vertauschten Token,
  deaktivierten Link, regenerierten alten Token und gelöschten Link testen.
- Alte Künstlerportal-URL, Gästeliste, GEMA und Medienbereiche stichprobenartig
  vor/nach dem Update prüfen. Das Update verändert keine bestehenden
  Portal-Datensätze oder Tokens und versendet aus der Erweiterung keine Mails.
- Berechtigungen prüfen: interne Veranstaltungsbenutzer können Summenlinks ihrer
  erlaubten Firmen verwalten; externe Empfänger haben nur über einen gültigen,
  aktiven Token Zugriff auf die Summe.

## Update 19.0.2.0.17 – Hotfix HTTP 500 bei Ticket-Summenlinks

In Odoo 19 liefert das unmittelbare QWeb-Rendering (lazy=False) HTML/Markup
statt eines HTTP-Response-Objekts. Der neue Summenlink nutzt nun
request.make_response mit den bisherigen Sicherheits- und Cache-Headern.
Bereits angelegte Summenlinks und Tokens bleiben gültig;
Modelle, Ticketauswahl, Berechnung und bisheriges Artist Portal bleiben unverändert.
