# Groundlift Servicepersonal Kosten 19.0.1.1.0

Dieses Update gehört zum Paket `gl_event_calculation`. Geplante Zusagen und abgeschlossene tatsächliche Anwesenheiten sind getrennte Quellen. Stundenlohn bevorzugt aus `gl_timesheet_approval`, sonst Mitarbeiter-Stundenkosten. Reservepersonal wird nicht ohne verbindliche Zuordnung eingerechnet. Mehrdeutige oder fehlende Stempelzeiten werden gemeldet statt als 0 zu behaupten. Anwesenheitsänderungen lösen eine Quellenaktualisierung aus, Cron dient zur Nachholung. Keine direkten Schreibzugriffe auf Studio-Kalkulationsfelder.
