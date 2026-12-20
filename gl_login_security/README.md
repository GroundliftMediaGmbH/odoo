# GROUNDLIFT – Login & Gerätesicherheit (Odoo 19.0 / Odoo.sh)

## Installation
1. Auf Staging den Ordner `gl_login_security` unverändert in das GitHub-Repository auf die Ebene der bestehenden Addons kopieren, committen und pushen. Der Ordner muss in einem Addons-Pfad liegen.
2. Nach erfolgreichem Build als Systemadministrator den Entwicklermodus aktivieren, Apps-Liste aktualisieren und die App „GROUNDLIFT – Login & Gerätesicherheit“ installieren. `auth_timeout` und seine Abhängigkeiten werden bei Bedarf installiert.
3. Die neue App „Login-Sicherheit“ öffnen. In Einstellungen den Modus auswählen und speichern (ggf. Passwort bestätigen). Installation allein verändert keine bestehenden Timeout-Regeln; initial gilt Odoo-Standard.
4. Bei der nächsten regulären 2FA-Anmeldung auf einem privaten Gerät das vorhandene Odoo-Kästchen „Auf diesem Gerät nicht mehr fragen“ aktivieren. Auf öffentlichen/geteilten Rechnern nicht aktivieren.

## Häufige Authentifizierungsaufforderungen
In Gruppen-Timeouts sind die nativen Odoo-Gruppenwerte sichtbar und editierbar, in Minuten (0 = keine Regel). Standardfilter: Gruppen mit Timeout. Die wirksamste, ggf. kürzere Regel aus allen Gruppen eines Benutzers zählt. Prüfen Sie insbesondere Session- und Inaktivitätswerte von wenigen Minuten. Ändern Sie nur bewusst ausgewählte Gruppen, beispielsweise 1440 Minuten Session-Timeout (24h) und eine angemessene Inaktivitätssperre ohne zusätzlichen zweiten Faktor, falls organisatorisch zulässig. Keine automatischen Änderungen durch diese App. Native Regeln können eine frühere Anmeldung oder MFA erzwingen; die App kann diese nicht umgehen. Die Einstellung `auth_totp.trusted_device_age` (in Tagen, normal 90) kann die Freigabe zusätzlich begrenzen. Die App verlängert keinen niedrigeren nativen Grenzwert. Bei 2FA aus ist kein Faktor zu erzwingen, sofern auch die übrigen Richtlinien keine MFA verlangen. Passwort-/Identitätsabfragen aus Sicherheitsaktionen bleiben erhalten.

## Kalenderregeln
Nur interne Benutzer; Portal unverändert. Täglich = bis zur nächsten Berliner Mitternacht; wöchentlich = bis zum nächsten Montag 00:00; 24h/7d = rollierend. Die native Cookie- und Datenbankgültigkeit wird begrenzt, und bei der nativen Prüfung wird die Kalendergrenze zusätzlich serverseitig kontrolliert. Kein gleitendes Verlängern durch Nutzung. Die ausgewählte Periode gilt für **erneute normale Logins**, sie erzwingt nicht um Mitternacht eine Abmeldung bereits laufender Sitzungen. Ohne Cookie (Inkognito, gelöschte Cookies, neue Domain, anderer Browser) ist erneut zu authentifizieren. Odoo.com, GitHub und das Odoo.sh-Portal sind nicht betroffen.

## Geräte / Verlust
- Angemeldete Geräte: native Odoo-Sitzungen mit Benutzer, Browser, Betriebssystem, IP, Aktivität. Sitzung sperren beendet die ausgewählte Sitzung und widerruft vorsorglich alle gespeicherten Browserfreigaben dieses Kontos; andere Sitzungen bleiben bestehen. Odoo speichert keine zuverlässige Zuordnung zwischen alter Sitzung und Browserfreigabe. Bei Verlust zusätzlich Passwort ändern und ggf. Passkeys oder API-Schlüssel separat widerrufen.
- Vertrauenswürdige Browser: einzelne gespeicherte 2FA-Freigaben inkl. effektivem Ablaufdatum. Freigabe entziehen löscht nur diese Freigabe, nicht die aktive Sitzung. Native Odoo-Sicherheitsbenachrichtigungen können versendet werden.
- Beim Moduswechsel werden alle Browserfreigaben interner Benutzer einmalig widerrufen, damit keine alten Freigaben wieder gültig werden. Aktive Sitzungen bleiben bestehen.
- Verwaltung ausschließlich für Systemadministratoren; sensible App-Aktionen verwenden den nativen Identitätscheck. API-Schlüssel werden nicht verändert.

## Staging-Abnahme (vor Produktion zwingend)
1. Installieren, Menüs öffnen, Liste der Geräte und Freigaben mit zwei Administrator-/Testkonten prüfen.
2. Gruppen-Timeouts zunächst unverändert lassen. Prüfen, ob ein kurzer Timeout die häufigen Abfragen erklärt. Ggf. Gruppenwerte bewusst anpassen.
3. Testkonto mit 2FA und privatem Browser: Modus täglich wählen, 2FA erfolgreich bestätigen und Gerätefreigabe anhaken. Abmelden und erneut mit Passwort anmelden; vor Ablauf kein erneuter Faktor, nach Ablauf erneut Faktor. Ohne Cookie muss Faktor abgefragt werden.
4. Wochenmodus testen, Ablaufdatum muss auf Montag 00:00 Europe/Berlin fallen. Odoo zeigt Datumswerte in der Zeitzone des jeweiligen Benutzers an.
5. Zweiten Browser öffnen; im ersten Browser die Sitzung des zweiten sperren. Der zweite muss beim nächsten Request abgemeldet sein und darf die alte Freigabe nicht wiederverwenden. Individuellen Freigabewiderruf separat prüfen.
6. Normale Mitarbeiter und Portalbenutzer dürfen nicht auf Admin-Aktionen oder die App zugreifen. Native Passwortabfragen, 2FA, API-Zugriff und Passkeys separat prüfen.
7. Wenn das Problem trotz angepasster Gruppenwerte besteht: Screenshot der Aufforderung, Browser-/Cookie-Verhalten und Odoo.sh-Logs prüfen. Bei externen Odoo.com-/GitHub-Abfragen ist ein Datenbank-Addon nicht wirksam.

## Rollback
Modus Odoo-Standard wählen und speichern (widerruft alte interne Freigaben), bewusst geänderte Gruppenwerte anhand der zuvor notierten Werte zurücksetzen. Danach bei Bedarf App deinstallieren. `auth_timeout` nicht ohne Prüfung entfernen, da andere Module davon abhängig sein können. Keine Datenbank- oder Kern-Dateiänderungen außer normaler Odoo-Modulinstallation und administrativ ausgelösten Einstellungen/Widerrufen.

## Prüfstatus
Quellcode anhand öffentlicher Odoo-19.0-Schnittstellen erstellt. Lokale statische Python-/XML-Prüfung und reine Kalenderlogik-Tests; kein vollständiger Odoo-Server, keine produktive Datenbank und kein Browserintegrationstest verfügbar. Die Staging-Abnahme ist daher erforderlich.
