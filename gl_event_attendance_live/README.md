# Groundlift – Live-Anwesenheitszähler
Odoo 19 SH | 19.0.1.0.0

## Installation
Den Ordner `gl_event_attendance_live` aus dem ZIP unverändert in das bestehende
Custom-Addons-Repository übernehmen, committen und nach Staging pushen.
Nach erfolgreichem Build Apps-Liste aktualisieren, nach `Live-Anwesenheitszähler`
suchen und installieren. Die bestehende App `gl_event_guestlist` muss installiert
sein (abgeglichen mit Version 19.0.1.3.0). Die Fonio-App bleibt unverändert.
Danach den Browser neu laden (bei Bedarf Strg+F5).

## Verhalten
In der Teilnehmer-Listenansicht einer bestimmten Veranstaltung erscheinen neben
der Suche zwei Zähler. Die Zahlen beziehen sich auf die gesamte Veranstaltung,
nicht auf die gefilterten oder sichtbaren Zeilen. Alle 3 Sekunden wird eine
lesende RPC-Abfrage ausgeführt; in inaktiven Browser-Tabs pausiert sie und wird
bei Rückkehr sofort angestoßen. Kein Neuladen der Liste, keine neuen Menüs,
Datenfelder, Cronjobs, externen Dienste oder Schreibzugriffe.

Anwesend: aktive event.registration mit state=done plus die Personenanzahl
(quantity_int) aktiver abgehakter Gästelisteneinträge (auch tatsächlich
abgehakte Wartelistenplätze).
Fehlend: aktive event.registration mit state=open plus Personenanzahl aktiver,
nicht abgehakter verbindlicher Gästelisteneinträge. Nicht bestätigte
Registrierungen (draft), stornierte und archivierte Einträge sowie nicht
abgehakte Wartelistenplätze werden nicht berücksichtigt. Jede echte
Registrierung zählt einmal; die technische Gästelisten-Ticket-Summenzeile
wird nicht als zusätzliche Registrierung gezählt. Fonio erzeugt separate
Gästelistenzeilen und ist dadurch enthalten. Ein Häkchen gilt für die gesamte
Personenzahl der jeweiligen Gästelistenzeile.

Die RPC-Methode nutzt die Rechte des angemeldeten Benutzers, kein sudo. Bei
Verbindungsfehler werden die letzten Zahlen mit Warnsymbol angezeigt (beim
ersten Fehler ein Gedankenstrich statt einer falschen Null).

## Abnahme auf Staging
1. Veranstaltung öffnen, Smartbutton Teilnehmer anklicken; Zähler erscheinen.
2. Registrierung von open auf done: spätestens nach dem nächsten erfolgreichen
   Poll (3 Sekunden plus Antwortzeit) +1 anwesend, -1 fehlend.
3. Auf einem zweiten Gerät eine Gästelistenzeile mit drei Personen abhaken:
   +3 anwesend und -3 fehlend. Häkchen entfernen: umgekehrt.
4. Suche/Seite ändern: Gesamtwerte bleiben gleich. Andere Veranstaltung öffnen:
   deren Werte erscheinen. Globale Teilnehmerliste ohne Veranstaltung: kein Zähler.
5. Stornieren, archivieren, Warteliste sowie Fonio-Reservierung kontrollieren.
6. Netzwerk trennen und wieder verbinden: Warnung, danach aktuelle Werte.

Python-, JS- und XML-Syntax sowie Zähllogik wurden lokal geprüft. Eine echte
Odoo-19-SH-Installation und der Asset-Build sind hier nicht ausführbar;
Staging-Abnahme erforderlich.

## 19.0.1.1.0 – Gästeliste / POS-Zuordnungen

Benötigt `gl_event_guestlist` 19.0.1.4.0. Der Live-Zähler zählt bei zugeordneten Registrierungen den Empfangs- und Ticket-Check-in als dieselbe Person. Teilweise bezahlte Gruppen werden personengenau zusammengeführt. Bei einer eingecheckten Gästelistenperson ist ein noch offenes zugeordnetes Ticket kein fehlender Besucher. Die bestehende Wartelistenlogik bleibt unverändert. Polling, UI und Platzierung sind unverändert.
