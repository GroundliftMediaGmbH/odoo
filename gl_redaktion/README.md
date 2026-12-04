# Redaktion – Odoo 19 SH

Version 19.0.1.3.0 · Technischer Modulname `gl_redaktion`.

## Installation auf Odoo.sh

1. ZIP entpacken und den gesamten Ordner `gl_redaktion` (nicht dessen Inhalt einzeln) in das GitHub-Repository in einen von Odoo.sh erkannten Addons-Pfad legen. Neben anderen eigenen Modulordnern ist die richtige Position. Commit und Push zunächst in einen Staging-/Development-Branch.
2. Nach erfolgreichem Build im Backend als Administrator Apps öffnen, Entwicklermodus aktivieren, App-Liste aktualisieren, nach `Redaktion` suchen und installieren. Keine Enterprise-spezifischen Module nötig. Abhängigkeiten: `base`, `web`, Python `cryptography` und das von Odoo bereits benötigte Pillow (für Vorschaubilder).
3. In der App unter Homepages eine Produktion anlegen, z. B. „Redaktion Mensch Otto“. Der Portal-Link wird automatisch erstellt. Unter Redakteure Namen, E-Mail, individuelles Passwort (12–256 Zeichen) und Homepages zuweisen. Das Konto ist kein `res.users`-Datensatz.
4. Portal-Link an die Redakteure geben, Anmeldedaten separat über einen sicheren Kanal übermitteln. Allgemeiner Einstieg: `/redaktion` auf der Odoo-Domain. Auch über das Odoo-Menü „Redaktionsportal öffnen“ erreichbar. Die URL wird anhand `web.base.url` angezeigt; bei abweichender Domain den tatsächlichen Odoo-Host verwenden.
5. Vor Production die untenstehende Abnahme durchführen. Datenbank- und Filestore-Backup sichern.

## Update auf Version 1.3.0

- Folgenübersicht und Archiv zeigen das vorhandene Aufzeichnungsdatum links vom Ausstrahlungsdatum (TT.MM.JJJJ oder „Offen“).
- Alle fünf Datenspalten sind anklickbar; erneuter Klick kehrt die Sortierrichtung um. Standard bleibt Ausstrahlungsdatum aufsteigend. Leere Termine bleiben immer am Ende, Gleichstände sind stabil nach ID absteigend. Die Statusampel bleibt deaktiviert; bei gleichem Status ist die Sortierung ohne sichtbaren Effekt.
- Serverseitige ORM-Sortierung über alle Treffer vor der Paginierung; Suchbegriff, Sortierung und Archivfilter werden beim Blättern berücksichtigt. Sortierwechsel beginnt auf Seite 1. Archivwechsel und Listenaktionen behalten Suche und Sortierung bei.
- Keine neuen Datenbankfelder. Modul-Upgrade erforderlich, um das geänderte QWeb-Template zu laden. Bestehende Daten bleiben unverändert.

## Update auf Version 1.2.0

- Bestehendes Modul im GitHub-Repository ersetzen und auf Staging aktualisieren (Apps > Redaktion > Upgrade). Nicht deinstallieren. Neue optionale Felder `recording_date` und `creation_key` werden beim Modul-Upgrade angelegt; bestehende Folgen und Dateien bleiben erhalten. Die bisherigen Aufzeichnungen erhalten kein erfundenes Datum.
- Folgendetails einspaltig, nur vier Kernfelder paarweise auf breiten Bildschirmen; Notizen bleiben erhalten. Aufzeichnungsdatum auch im Backend sichtbar.
- Autosave: 1,5 s nach letzter Änderung oder spätestens beim 10-s-Intervall während des Tippens, sofern kein vorheriger Speichervorgang läuft und der Folgenname gültig ist. Bei neuen Folgen wird der Datensatz automatisch angelegt; danach werden die Dateibereiche eingeblendet. „Jetzt speichern“ bleibt möglich. Konflikte werden gemeldet, nicht überschrieben; bei Verbindungsfehler bleiben die Eingaben im geöffneten Formular und der Speichervorgang wird erneut versucht. Vor dem Verlassen bei ungespeicherten Änderungen warnt der Browser. Kein Offline-Speicher sensibler Texte.
- Upload startet direkt nach der Dateiauswahl; „+ Hochladen“ öffnet den Dateidialog für weitere Dateien. Textfelder werden bei Dateiaktionen nicht neu geladen. Während einer Dateiaktion sind weitere Dateiaktionen gesperrt. Die Dateiliste kann nach einem Übertragungsfehler aktualisiert werden, um doppelte Uploads zu vermeiden. Ersetzen bleibt bewusst eine bestätigte Aktion.
- Geschützte Pressefoto-Vorschau für JPEG, PNG, WebP, GIF, TIFF und BMP (bis 40 Megapixel, statisches JPEG-Vorschaubild; Originale bleiben unverändert). Keine Inline-Darstellung von SVG/HTML oder ungeprüften Dateibytes. Andere Formate bleiben herunterladbar.
- Staging-Abnahme: neue Folge anlegen, beide Termine speichern/erneut öffnen, Texteingabe während eines laufenden Speichervorgangs, Konflikt in zwei Browser-Tabs, Dateiauswahl mit sofortigem Upload, mehrere Uploads, Ersatz/Löschen, Foto-Vorschau, Leserechte und Zugriff mit fremder Homepage-Zuordnung.

## Update von Version 1.0.0 auf 1.1.0

- Bestehenden Ordner `gl_redaktion` im Repository durch diese Version ersetzen, committen und auf Staging pushen. In Apps > Redaktion > Upgrade/Aktualisieren ausführen (falls Odoo.sh das Upgrade bereits automatisch ausgeführt hat, nicht nötig). Nicht deinstallieren.
- Für Systemadministratoren öffnet das App-Symbol nun zuerst die native Homepages-Liste im Backend. Der Portal-Link steht als eigener Menüpunkt am Ende. Normale interne Benutzer behalten ihren bisherigen Portal-Lesezugang und landen weiterhin im Portal, da sie keine Backend-Modellrechte besitzen. Die bestehenden ACLs bleiben unverändert.
- Das komplette eigenständige Redaktionsportal (Login, Homepage-Auswahl, Folgen, Archiv, Details, Uploads, Fehlerseiten) verwendet stets ein dunkles Farbschema mit weißer Hauptschrift und hellgrauer Sekundärschrift. Odoo-Backend-Farben und andere Apps bleiben unverändert. Der CSS-Link enthält die Modulversion als Cache-Buster.
- Falls nach dem Upgrade das alte Menü angezeigt wird: Odoo-Webclient neu laden (Strg+F5), ggf. erneut anmelden. Test: App-Icon als Systemadministrator anklicken, Homepages müssen erscheinen; Portal über den letzten Menüpunkt öffnen.
- Keine Änderung an Datenmodellen, Konten, Folgen oder Dateispeicherung.

## Berechtigungen

| Rolle | Portal | Backend |
|---|---|---|
| Externer Redakteur | Nur explizit zugewiesene aktive Homepages, Folgen und Dateien lesen, anlegen, bearbeiten, archivieren, wiederherstellen und löschen | Kein Odoo-Konto / kein Backend-Zugriff durch die Redaktion |
| Interner Odoo-Benutzer | Alle aktiven Redaktionshomepages lesen, Dateien herunterladen | Portal-Menü |
| Odoo-Systemadministrator (`base.group_system`) | Alle aktiven Homepages bearbeiten | Homepages, Konten, Passwörter, Folgen und Dateien verwalten |
| Besucher / Odoo-Portalbenutzer ohne Redaktionskonto | Nur Login | Kein Zugriff auf Redaktionsmodelle |

Die Berechtigungen werden serverseitig bei jedem Aufruf geprüft, auch bei Downloads und POST-Aktionen. Externe Konten nutzen eine eigene Identität im Odoo-HTTP-Sitzungsspeicher (keine Odoo-Authentifizierung als interner Benutzer). Anmeldung gilt höchstens 12 Stunden. Passwortwechsel, E-Mail-Wechsel, Kontodeaktivierung und „Alle Sitzungen abmelden“ widerrufen bestehende Sitzungen; geänderte Homepage-Zuordnungen werden bei der nächsten Anfrage geprüft. IP-basierte Login-Drosselung: maximal 20 Versuche je 15-Minuten-Zeitfenster; je nach Proxy-Konfiguration teilen sich Nutzer ggf. eine IP. HTTPS ist Voraussetzung. Alle Mutationen sind POST mit Odoo-CSRF-Schutz.

## Passwortentscheidung / Datenschutz

Auf ausdrücklichen Wunsch sind die Passwörter im Administrator-Formular lesbar. Die Authentifizierung erfolgt über einen gesalzenen PBKDF2-SHA256-Hash; für die Anzeige wird eine separate Fernet-verschlüsselte Kopie gespeichert. Standardmäßig liegt der Schlüssel in `ir.config_parameter` (`gl_redaktion.fernet_key`) derselben Datenbank. Das schützt nicht vor einem Angreifer mit Zugriff auf Datenbank **und** Schlüssel bzw. vor Administratoren. Optional kann ein stabiler externer Schlüssel als Umgebungsvariable `GL_REDAKTION_FERNET_KEY` vor dem ersten Konto gesetzt werden, sofern die Hosting-Umgebung dies unterstützt. Nicht ohne Migration zwischen Schlüsselquellen wechseln. Schlüssel und Backups sicher verwahren; Verlust verhindert die Wiederanzeige bestehender Passwörter. Nicht Odoo- oder andere Passwörter wiederverwenden. Für höhere Sicherheit wäre ein Reset- statt Klartext-Anzeige-Workflow vorzuziehen.

Die Seiten sind keine öffentlichen Website-Pages, werden nicht in die Sitemap aufgenommen, liefern `X-Robots-Tag: noindex, nofollow, noarchive, nosnippet` und gleichlautende Meta-Angaben sowie `Cache-Control: private, no-store`. Suchmaschinen können den generischen Login oder eine extern veröffentlichte URL entdecken; die geschützten Inhalte sind ohne Berechtigung nicht erreichbar. Keine absolute Garantie gegen Indexierung einer URL durch Dritte. Keine Links öffentlich publizieren. Auch Odoo-Admins bzw. Benutzer mit entsprechend weitreichenden technischen Berechtigungen können Daten sehen.

Kontaktdaten und insbesondere Unverträglichkeiten können personenbezogene bzw. Gesundheitsdaten sein. Die gewünschte Leseberechtigung aller internen Odoo-Benutzer ist bewusst weitreichend. Vor Production datenschutzrechtlich prüfen, ob dieser Kreis nötig ist. Archivieren ist keine Löschung. Keine automatische Aufbewahrungsfrist und kein Virenscanner enthalten. Hochgeladene Dateien werden als Download erzwungen; vertrauenswürdige Dateien verwenden. Es werden keine Daten an Drittanbieter gesendet.

## Bedienung

- Jede Homepage hat eine eigenständige Folgenliste, Suche nach Folge/Gast, umschaltbare Sortierung nach allen Datenspalten (standardmäßig Ausstrahlungsdatum, offene Termine am Ende) und Archiv. Je 50 Einträge pro Seite.
- Neue Folge anlegen (automatisch nach gültigem Namen oder manuell speichern), anschließend Verträge und Pressefotos hochladen. Mehrfachupload, Download, Ersatz einzelner Datei und Löschen. Maximal 25 MiB pro Datei, 75 MiB bzw. 20 Dateien pro Upload. Keine Beschränkung auf einzelne Dateiendungen. Hosting-/Proxy-Limits können niedriger sein.
- Alle angefragten Textfelder sind in vier Themenkarten gruppiert; persönliche und Agenturkontakte getrennt, Hotelname/-adresse/-telefon getrennt.
- Archiv-Piktogramm verschiebt Folgen; Wiederherstellen-Piktogramm holt sie zurück. Archivierte Folgen bleiben bearbeitbar. Endgültiges Löschen entfernt die Folge und ihre Dateien nach Bestätigungsdialog; keine Wiederherstellung aus dem Portal.
- Ampel bleibt ausgegraut. Auswahlfeld `status` ist vorbereitet (`pending`, `red`, `yellow`, `green`), ohne Geschäftslogik oder automatische Statusänderung.
- Optimistischer Konfliktschutz bei Bearbeitung der Textfelder; bei konkurrierender Änderung erscheint ein Hinweis statt stillen Überschreibens. Dateiaktionen sind getrennte Transaktionen. Keine vollständige Änderungshistorie.

## Abnahme auf Staging (Odoo-Laufzeit erforderlich)

1. Installieren, Homepage A und B anlegen. Externe Konten A, B und A+B anlegen und getrennt in privaten Browserfenstern testen. Groß-/Kleinschreibung der E-Mail prüfen.
2. Ohne Login: Portal öffnet Anmeldung. Nach Login A darf weder B noch eine fremde Folgen-ID/Datei-ID abrufen oder verändern (404). Falsches Passwort prüfen. Kontrollieren, dass die Benutzerzahl in `res.users` unverändert bleibt.
3. Folge erstellen, alle Felder ändern, speichern, erneut öffnen. Mehrfachupload für Verträge und Fotos, Download bytegleich, Datei ersetzen/löschen, Archivieren/Wiederherstellen, endgültig löschen testen. Große Datei über 25 MiB ablehnen.
4. Homepage-Zuordnung entfernen und Seite neu laden: Zugriff sofort entzogen. Passwort ändern und alte Sitzung prüfen. Account deaktivieren und Zugriff prüfen.
5. Interner Nichtadministrator: alle aktiven Homepages lesen, kein Änderungsbutton und POST-Aktion verweigert; Admin kann bearbeiten. Nicht angemeldete externe Gäste erhalten keinen öffentlichen Dateidownload; auch `/web/content` darf die Datei nicht für Public freigeben. POST ohne CSRF muss abgelehnt werden.
6. Zwei Browser öffnen dieselbe Folge, im ersten speichern, dann im zweiten speichern: Konflikthinweis erwarten. Prüfen, dass Originaländerung erhalten bleibt.
7. DevTools/Netzwerk: noindex und no-store Header prüfen, mobile Darstellung und direkte Links auf Produktionsdomain verifizieren. Odoo-Website-Sitemap auf Abwesenheit der Redaktion prüfen.
8. Odoo-Modelltests optional per `odoo-bin -d <testdb> -i gl_redaktion --test-enable --test-tags /gl_redaktion --stop-after-init` in einer separaten Testdatenbank ausführen. Die mitgelieferten Tests wurden in dieser Erstellungsumgebung nicht gegen eine laufende Odoo-Instanz ausgeführt.

## Erweiterungspunkte

Statuslogik in `gl.redaction.episode.status`; gemeinsame Felddefinition `SECTIONS` / `EDIT_FIELDS` in `models/editorial.py`; QWeb-Oberfläche `views/portal.xml`; Styles `static/src/portal.css`. Keine Änderungen an Odoo-Kern oder anderen GROUNDLIFT-Modulen.

## Version 1.4.0 – Gast-Vorschläge

Update über das bestehende Modul `gl_redaktion` (nicht deinstallieren). Neue Modelle und Felder erfordern ein Modul-Upgrade.

Unter **Redaktion → Homepages → jeweilige Show → Gast-Vorschläge und Voting**:

- Freigegebene Redakteure: bestehende Folgenrechte bleiben erhalten; diese aktiven Konten sind automatisch stimmberechtigt.
- Zusätzliche Gast-Voting-Konten: externe Redaktionskonten (E-Mail/Passwort), ausschließlich für Vorschläge und Voting, solange sie nicht zusätzlich als freigegebene Redakteure eingetragen sind. Für DF1 und Moderation jeweils ein eigenes Konto anlegen. Keinen normalen Homepage-Zugang vergeben.
- Interne stimmberechtigte Odoo-Benutzer: ausdrücklich auswählen, auch den Administrator, falls er eine Stimme abgeben soll. Unzugeordnete interne Benutzer haben weiterhin den bisherigen Folgen-Lesezugriff; Admins können Vorschläge verwalten, aber nur mit Eintrag abstimmen. Interne Nutzer sind deshalb nicht für reine Voting-Konten geeignet.
- Der separate Link öffnet `/redaktion/<slug>/gast-vorschlaege`. Externe Konten sehen nach Login nur die freigegebenen Bereiche. Für Tests externer Logins einen separaten/privaten Browser verwenden (eine vorhandene interne Odoo-Sitzung hat wie bisher Vorrang).

Alle Stimmberechtigten dürfen Vorschläge erstellen, abstimmen und ihre eigene Stimme ändern. Kein automatisches Ja für den Ersteller. Pro Konto und Vorschlag genau eine aktuelle Stimme. Grüne Umrandung: alle aktiven Stimmberechtigten Ja; Orange: noch nicht alle abgestimmt und kein Nein (auch bei null Stimmberechtigten); Rot: mindestens ein Nein. Die Zahlen werden ohne personenbezogene Stimmauflistung angezeigt. Der Kreis der aktiven Stimmberechtigten gilt dynamisch pro Show: neue Konten müssen ebenfalls zustimmen, ausgeschiedene zählen nicht mehr; bei Wiederfreigabe eines Kontos zählt dessen frühere Stimme wieder. Archivieren und Wiederherstellen nur für Redakteure mit Folgen-Bearbeitungsrechten bzw. Admins; archivierte Vorschläge sind nicht bewertbar. Einstimmig angenommene aktive Vorschläge können nur von diesen Personen in eine Folge umgewandelt werden. Gastname wird als Folgenname und Gastname übernommen, Beschreibung in Notizen; Termine bleiben offen. Übernommene Vorschläge werden dauerhaft archiviert, mit eingefrorenem Annahmestand, auch wenn die Folge später gelöscht wird. Keine doppelte Übernahme.

### Staging-Abnahme
1. Zwei externe Redakteure und ein Voting-only-Konto anlegen; optional internen Benutzer ausdrücklich freigeben. Direkte Links zur Folgenübersicht, Folgendetails, Dateien, Vorschau und POST-Aktionen als Voting-only-Konto testen: Zugriff verweigert.
2. Als Voting-only-Konto Vorschlag anlegen, Ja/Nein wechseln. Als Redakteur restliche Stimmen abgeben und Ränder prüfen. Nicht zugewiesene Show muss gesperrt bleiben.
3. Archivieren, Wiederherstellen, Umwandlung mit fehlenden Stimmen und Nein ablehnen, vollständiges Ja umwandeln. Doppelklick oder gleichzeitige Übernahme darf keine zweite Folge erzeugen.
4. Login über direkten Vorschlagslink, mobile Darstellung und Noindex-Header prüfen. Die Seite verwendet den vorhandenen CSRF- und Sitzungsschutz; keine öffentliche Sitemap-Route.
5. Bestehende Folgen, Sortierung, Autosave und Uploads prüfen. Modelltests in `tests/test_redaktion.py` werden in einer Odoo-Testumgebung ausgeführt; nicht in der statischen Build-Umgebung.
