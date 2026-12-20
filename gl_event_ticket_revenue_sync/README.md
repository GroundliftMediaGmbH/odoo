# Groundlift Event Ticket Revenue Sync 19.0.1.2.0

Dieses Update gehört zum Paket `gl_event_calculation`. Es schreibt keine Studio-Kalkulationsfelder mehr, sondern `gl_ticket_gross_source`, `gl_ticket_net_source`, `gl_ticket_source_known` und `gl_ticket_source_note`. Quelle: bestätigte eventbezogene SO-Zeilen und bezahlte eigenständige POS-Ticketzeilen, mit Ursprungsbezug zur Vermeidung doppelter Zählung und negativen POS-Erstattungen. Unbezahlte Gästelistenreservierungen sind kein realer Umsatz. Ohne das neue Kalkulationsmodul erfolgt keine Übertragung in die Studio-Kalkulation.
