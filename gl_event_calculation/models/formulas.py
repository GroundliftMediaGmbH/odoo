"""Pure deterministic arithmetic, also executable outside Odoo."""
import math

PREFIX = 'x_studio_event_kalk_'
# key, suffix of the supplied Studio field, label, explanation
SPEC = {}
def add(key, suffix, label, explanation):
    SPEC[key] = (PREFIX + suffix if suffix else 'gl_calc_' + key, label, explanation)
for side, name in [('soll','Planung'), ('ist','IST')]:
    for key, suffix, label, explanation in [
        ('gross','ticketumsatz_max_brutto','Ticketumsatz (brutto)', 'SOLL: vorhandene manuelle Planung oder bei genau einer kostenpflichtigen Ticketvariante erwartete zahlende Teilnehmer × Ticketpreis inkl. Produktsteuer. IST: bestätigte Verkaufspositionen + eigenständige bezahlte POS-Tickets, inkl. Erstattungen. Keine unbezahlten Reservierungen.'),
        ('net','ticketumsatz_netto','Ticketumsatz netto','Original-Netto der Ticketpositionen; bei geändertem Brutto: Brutto × Netto/Brutto der Quelle oder expliziter Steuersatz.'),
        ('sponsor','sponsoring','Sponsoring','Manuell gepflegte Netto-Einnahmen; keine eindeutige automatische Zuordnung vorhanden.'),
        ('recording','einnahmen_livemitschnitt','Einnahmen Livemitschnitt','Manuell gepflegte Netto-Einnahmen.'),
        ('revenue','summe_umsatz','UMSATZ','Ticketumsatz netto + Sponsoring + Livemitschnitt.'),
        ('deduct','eventuelle_abzuge' if side=='soll' else 'abzuge','Abzüge','Manuell erfasste positive Kosten/Abzüge; nicht doppelt als Einnahmenminderung erfassen.'),
        ('artist','kunstlergage','Künstlergage','Manuell erfasste Netto-Kosten.'),
        ('external_staff','externes_personal','Externes Personal','Manuell erfasste Netto-Kosten.'),
        ('tech','externe_technik','Externe Technik','Manuell erfasste Netto-Kosten.'),
        ('hotel','hotelkosten','Hotelkosten','Manuell erfasste Netto-Kosten.'),
        ('catering','catering','Catering','Manuell erfasste Netto-Kosten.'),
        ('marketing','marketing','Marketing','Manuell erfasste Netto-Kosten.'),
        ('gema','gema','GEMA','Manuell erfasste Netto-Kosten.'),
        ('security','sicherheitsdienst','Sicherheitsdienst','Manuell erfasste Netto-Kosten.'),
        ('other','sonstige_kosten','Sonstige Kosten','Nur sonstige manuelle Kosten; Strom wird separat erfasst. Alte Werte werden gesichert und bei Übereinstimmung mit HA-Quelle bereinigt.'),
        ('energy',None,'Stromkosten','Separat: HA-Mittelwert plausibler abgeschlossener Messtage (SOLL) bzw. abgeschlossener Messtag (IST).'),
        ('cost','summe_eventkosten','SUMME KOSTEN','Summe aller Eventkosten einschließlich separater Stromkosten; ohne Bar- und interne Kosten.'),
        ('bar','BAR_SPECIAL','Barumsatz netto','SOLL: Netto-Barumsatz je anwesende Person aus bis zu 20 früheren abgeschlossenen Events × erwartete Personen. IST: zugeordnete abgeschlossene Bar-POS-Sitzungen, ohne Tickets und ausgeschlossene Produkte.'),
        ('goods','wareneinsatz_bar','Wareneinsatz Bar','SOLL: historische Produktmengen je anwesende Person × aktuelle Einkaufskosten × erwartete Personen. IST: historische POS-Positionskosten (total_cost), nur abgeschlossene Sitzungen.'),
        ('staff','servicepersonal','Servicepersonal','SOLL: zugesagte Wunschkräfte × geplante Stunden × Stundenlohn. IST: eindeutig zuordenbare abgeschlossene Anwesenheiten × Stundenlohn.'),
        ('bar_result','summe_barbetrieb','ERGEBNIS BARBETRIEB','Barumsatz netto − Wareneinsatz − Servicepersonal.'),
        ('margin','rohertrag','Rohertrag','Netto-Eventumsatz − Eventkosten + Ergebnis Barbetrieb.'),
        ('management','projektmanagement','Projektmanagement','Manuell gepflegte interne Kosten; keine eindeutige Zuordnung vorhanden.'),
        ('rent','anteilige_raummiete','Anteilige Raummiete','Manuell gepflegte anteilige Raummiete.'),
        ('internal','interne_personalkosten','Interne Personalkosten','Manuell gepflegte interne Personalkosten ohne Servicepersonal.'),
        ('profit','gewinn','Gewinn','Rohertrag − Projektmanagement − anteilige Raummiete − interne Personalkosten.'),
    ]:
        fullsuffix = None if suffix is None else ('barumsatz_'+side+'_netto' if suffix == 'BAR_SPECIAL' else side+'_'+suffix)
        add(side+'_'+key, fullsuffix, label, name+': '+explanation)
add('soll_break_even','break_even','Break-even','Aufgerundete Teilnehmerzahl: (Eventkosten + Service + interne Kosten − Sponsoring − Livemitschnitt) / (geplanter Ticket-Nettoerlös je Teilnehmer + Bar-Deckungsbeitrag je Teilnehmer). Bei fehlendem oder nicht positivem Deckungsbeitrag nicht berechenbar.')
add('ist_factor','ist_renditefaktor','Renditefaktor','(Netto-Eventumsatz + Netto-Barumsatz) / (Eventkosten + Wareneinsatz + Service + interne Kosten). 1,0 = Kostendeckung; bei Kosten ≤ 0 nicht berechenbar.')
COST_KEYS = ('deduct','artist','external_staff','tech','hotel','catering','marketing','gema','security','other','energy')
DERIVED = {side+'_'+key for side in ('soll','ist') for key in ('net','revenue','cost','bar_result','margin','profit')} | {'soll_break_even','ist_factor'}
SOURCE_KEYS = {'ist_gross','soll_bar','ist_bar','soll_goods','ist_goods','soll_staff','ist_staff','soll_energy','ist_energy'}

def calculate(values, overrides=(), ratios=None, expected=0, round_money=lambda value: round(value,2)):
    """Returns a new dict plus notes. A locked intermediate is input to all following formulas."""
    v = dict(values); locked = set(overrides); ratios = ratios or {}; notes = []
    def get(key): return v.get(key, 0.0) or 0.0
    def setv(key, value, rounding=round_money):
        if key not in locked and value is not None and math.isfinite(value): v[key] = rounding(value)
    for side in ('soll','ist'):
        k=lambda name: side+'_'+name
        g=lambda name: get(k(name))
        ratio=ratios.get(side)
        if ratio is not None:
            setv(k('net'),g('gross')*ratio)
        elif not g('gross'):
            setv(k('net'),0.0)
        elif k('net') not in locked:
            notes.append(f'{side.upper()} Ticket-Netto: kein belastbarer Steuerschlüssel, vorhandener Wert bleibt erhalten.')
        setv(k('revenue'),g('net')+g('sponsor')+g('recording'))
        setv(k('cost'),sum(g(x) for x in COST_KEYS))
        setv(k('bar_result'),g('bar')-g('goods')-g('staff'))
        setv(k('margin'),g('revenue')-g('cost')+g('bar_result'))
        setv(k('profit'),g('margin')-g('management')-g('rent')-g('internal'))
    fixed=sum(get('soll_'+x) for x in ('cost','staff','management','rent','internal'))-get('soll_sponsor')-get('soll_recording')
    contribution=get('soll_net')+get('soll_bar')-get('soll_goods')
    if expected>0 and contribution>0:
        setv('soll_break_even',max(0,math.ceil(fixed*expected/contribution-1e-10)),lambda x:x)
    elif 'soll_break_even' not in locked:
        setv('soll_break_even',0); notes.append('Break-even nicht berechenbar (keine Teilnehmerplanung/kein positiver Deckungsbeitrag).')
    costs=sum(get('ist_'+x) for x in ('cost','goods','staff','management','rent','internal'))
    if costs>0:
        setv('ist_factor',(get('ist_revenue')+get('ist_bar'))/costs,lambda x:round(x,4))
    elif 'ist_factor' not in locked:
        setv('ist_factor',0); notes.append('Renditefaktor nicht berechenbar (keine positiven Gesamtkosten).')
    return v, notes
