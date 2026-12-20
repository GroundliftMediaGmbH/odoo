# CleverReach – Sicherheitsupdate 19.0.1.5.3

## Deployment
- Den vollständigen Ordner `gl_cleverreach_newsletter` im bestehenden GitHub-Repository ersetzen (nicht als zweites Add-on ablegen). Manifest-Version 19.0.1.5.3 löst das Odoo.sh-Modulupdate aus. Vor Production auf Staging installieren und prüfen.
- Das Update enthält Pre-/Post-Migration; Neuinstallation verwendet den Post-Init-Hook. Ein einfacher Git-Push ohne erfolgreiches Modulupdate ist nicht gleichbedeutend mit einer abgeschlossenen Migration. Die neue API-Schreibsperre fordert die zur Version passende Migrationsmarkierung.
- Vor dem Deployment den bisherigen globalen Versand ausschalten und bereits direkt in CleverReach freigegebene/geplante Mailings prüfen. Bereits beim externen Dienst angenommene Versendungen oder dort manuell gestartete Mailings kann Odoo nicht rückwirkend stoppen.

## Startzustand nach der Installation / dem Versionsupdate
- Hauptschalter AUS, alle vier Newsletter-Schalter AUS (einschließlich manuelle Konzert-Newsletter).
- Testmodus EIN; globale Empfängerliste = tatsächlich importierte, eindeutig aktive Liste `Julius_Test`. Fehlt sie, bleibt das Feld leer und der Versand gesperrt. Keine künstliche Listen-ID, kein Fallback auf eine Produktionsliste.
- Individuelle Empfängerlisten werden zurückgesetzt. Testmodus erzwingt Julius_Test auch für alte Jobs und manuelle Eingaben. Bestehende nicht versendete Remote-Mailing-Referenzen werden getrennt, Versandaufträge blockiert. Historie der versendeten Newsletter, API-Zugangsdaten, Vorlagen und eingestellte Sendepläne werden erhalten.
- Automatische Vorbereitung bei CleverReach und externe Watchdog-Abfrage AUS. Die technischen Cron-Jobs bleiben eingerichtet: lokale Vorschau, Warteschlange und Planung bleiben verfügbar. Der Versand-Cron ist durch Haupt- und Typenschalter gesperrt.
- Staging/Development/Test: auch bei aktiven Schaltern keine Mailing-Erstellung oder Freigabe über die API. Testverbindung, OAuth, Listenimport und lokale Vorschauen sind möglich.

## Bedienung
In CleverReach Newsletter > Einstellungen: Alle Freigaben, Grunddaten und Sendepläne in einem Formular. API, Event-Felder und importierte Listen sind unten in Registerkarten. In den einzelnen Newsletter-Menüs bleiben Vorschau, Warteschlange und operative Aktionen. Der Button „Zu den zentralen Einstellungen“ öffnet dasselbe Einstellungsformular.

1. Nach Upgrade kontrollieren: Hauptschalter und alle vier Typenschalter aus; Testmodus ein.
2. Falls Julius_Test fehlt: „Listen importieren“ (ggf. zuerst autorisieren). Keine Ersatzliste auswählen.
3. Für einen absichtlichen Test auf Production nur den gewünschten Typ und Hauptschalter aktivieren, Testmodus eingeschaltet lassen. Achtung: Aktivieren eines automatischen Typs kann künftig geplante Newsletter dieses Typs auslösen. Für kontrollierten Soforttest eignet sich der manuelle Konzert-Newsletter.
4. Erst nach Freigabe für echte Empfänger Testmodus bewusst ausschalten, globale bzw. typbezogene Empfänger auswählen und speichern. Die alte produktive Empfängerauswahl wird absichtlich nicht automatisch wiederhergestellt.
5. Vor späteren Deployments erneut einen Versionswechsel mit Sicherheitsmigration vorsehen; ein erneuter Push derselben Version löst keine neue Datenmigration aus.

## Technische Prüfung
- Zentraler serverseitiger Schutz vor mutierenden API-Aufrufen; bekannte Newsletter-Art, aktive kanonische Konfiguration, Versionsmarker, Einzelaktivierung und Produktionsumgebung erforderlich.
- Der Testmodus verwendet ausschließlich die dokumentierte `receivers.groups`-Struktur beim Erzeugen neuer Mailings. Vor Freigabe wird der Name der Testliste zusätzlich über die API verifiziert. Alte Remote-Entwürfe werden im Testmodus nicht für einen neuen Versand wiederverwendet.
- Odoo-Regressionstests in `tests/test_delivery_safety.py` (keine echten HTTP-Sendungen). In dieser Bearbeitungsumgebung ist keine Odoo-19-Instanz verfügbar; die tatsächliche Installation, UI-Ansicht und Live-API-Kompatibilität müssen in Odoo.sh verifiziert werden.
- Referenz: https://www.odoo.com/documentation/19.0/administration/odoo_sh/first_module.html und https://developers.cleverreach.com/docs/api/main/createmailing/.
