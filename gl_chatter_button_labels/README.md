# GROUNDLIFT – Chatter Button Labels

Odoo 19.0 / Odoo.sh. Dieses Modul ersetzt ausschließlich die sichtbaren Beschriftungen der beiden Standardbuttons im Backend-Chatter (`mail.Chatter`). Die deutschen Beschriftungen gelten unabhängig von der Benutzersprache.

- Nachricht senden → Mail an Kunden
- Notiz hinterlassen → Interne Notiz

Die Button-Attribute, Berechtigungen, Tastenkürzel, Nachrichtenarten, Empfänger und Versandlogik bleiben unverändert. Die Bezeichnung „Mail an Kunden“ beschränkt die Empfänger nicht auf Kunden und erzwingt keinen E-Mail-Versand; Odoo verwendet weiterhin seine reguläre Empfänger- und Benachrichtigungslogik.

## Installation

1. Den Modulordner `gl_chatter_button_labels` in das Odoo.sh-Git-Repository zu den eigenen Add-ons kopieren und pushen.
2. Nach erfolgreichem Build in Odoo den Entwicklermodus aktivieren und unter Apps die App-Liste aktualisieren.
3. Nach `GROUNDLIFT - Chatter Button Labels` suchen und installieren.
4. Browser mit Strg+F5 neu laden.

Bei Deinstallation werden nach Neuladen die Originalbeschriftungen wieder angezeigt, sofern keine andere Anpassung diese überschreibt.

Technik: OWL/QWeb-Template-Vererbung mit `position="replace" mode="inner"`; keine Python-Modelle, keine Datenmigrationen, keine Änderung an Odoo-Kerndateien.

Referenz: https://github.com/odoo/odoo/blob/19.0/addons/mail/static/src/chatter/web/chatter.xml
