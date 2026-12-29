/* The Groundlift app copy editor. No HTML is constructed from replacement text. */
(function () {
    'use strict';
    const BASE='/groundlift/app/text-manager';
    const $=id=>document.getElementById(id);
    const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
    const labels=['Home','Events','Kino','Mediathek','Tickets'];
    const navIcons=['⌂','▦','▤','▷','▱'];
    // Synthetic states use exactly the same lookup keys as the real app.
    // Numbers, names, prices, form values and QR illustration are demo data.
    const ticketTop=[['heading','MEINE','TICKETS']];
    const ticketFooter=[['chips','Kundenkonto','Abmelden']];
    const ticketInfo=[['demo','Konzert im Groundlift'],['sample','17. Januar 2027 · 20:00 Uhr'],['sample','Max Muster']];
    const ticketCard=(...children)=>['panel',[...ticketInfo,...children],'ticket-panel'];
    const orderFooter=[['action','Meine Vorbestellungen'],['action','Meine Events']];
    const pickupInfo=[['demo','Vera Klima · Konzert'],['text','Vor der Veranstaltung'],['pickup','Abholung: {bar}'],['sample','2 × Helles 0,5 l'],['sample','1 × Breze'],['sample','11,50 €']];
    const orderPanel=(status,{number=true,back=false,returnable=false,price=true}={})=>['panel',[
        ...(number?[['number','0042']]:[]),['status',status],...(price?pickupInfo:pickupInfo.filter((_,i)=>i!==1&&i!==5)),
        ...(back?[['action','Bestellung öffnen']]:[]),...(returnable?[['action','Ins Guthaben zurücklegen']]:[])
    ],'order-panel'];
    const pickupDetail=(status,price=true)=>[['title','Deine Bestellung'],orderPanel(status,{price}),['action','Ins Guthaben zurücklegen'],['text','Bitte zeige diese Bestätigung mit deiner Abholnummer vor. Die Ausgabe bestätigt deine Abholung im Live-Display.'],...orderFooter];
    const balanceIntro=[['title','Meine Vorbestellungen'],['subheading','Dein Guthaben'],['text','Deine Bestellung bleibt gültig – löse sie bei deinem nächsten Besuch ein.']];
    const balanceForm=[['panel',[['sample','☑  Helles 0,5 l'],['text','· {quantity} verfügbar',{quantity:'3'}],['field','Menge','2 ▾']]],['panel',[['sample','☐  Breze'],['text','· {quantity} verfügbar',{quantity:'1'}],['field','Menge','1 ▾']]],['field','Veranstaltung und Abholort','Konzert · Sudhausbar ▾'],['text','Nur angehakte Produkte werden bestellt. Der Rest bleibt im Guthaben.'],['action','Jetzt bestellen']];
    const giftInfo=[['demo','Cocktail · Beispiel'],['sample','8,50 €']];
    const paidGift=(...children)=>[['title','Dein Geschenk'],['panel',[...giftInfo,...children]],['action','Zur Übersicht']];
    const returnWarning='Du löst diese Bestellung von der Veranstaltung. Alle enthaltenen Getränke und Snacks bleiben bezahlt und können bei einem nächsten Besuch aus deinem Guthaben bestellt werden. Die bisherige Abholnummer wird ungültig.';
    const readyWarning='Deine Bestellung ist bereits zubereitet. Bitte hole sie nicht mehr mit der alten Nummer ab, wenn du sie zurücklegst.';
    const pages=[
        {id:'home',name:'Home',areas:[],blocks:[
            ['group','tile.home.hero',[['hero','BÜHNE\nKINO\nLIEBLINGSLOCATION']]],
            ['group','tile.home.banner',[['image','Aktionsbanner'],['demo','Special · Beispiel'],['action','Entdecken']]],
            ['group','tile.home.special',[['demo','Individuelle Home-Kachel · Beispiel']]],
            ['group','tile.home.highlight',[['heading','NÄCHSTE','HIGHLIGHTS'],['event']]]
        ]},
        {id:'events',name:'Events · Übersicht',areas:[],blocks:[
            ['heading','EVENTS &','TICKETS'],['search','Veranstaltung suchen'],['chips','Alle','Merkliste','Meine Events'],['group','tile.events.card',[['event']]],['group','tile.events.travel',[['demo','Anreise · Beispiel'],['text','Teile Deinen ungefähren Standort für die Anreise – nur solange die App geöffnet ist.'],['action','Ich bin unterwegs'],['action','Anfahrt']]]
        ]},
        {id:'event-interested-friends',name:'Events · Interessierte Freunde',areas:[],blocks:[
            ['title','Interessierte Freunde'],['demo','Konzert im Groundlift'],['panel',[['demo','Lisa Muster'],['demo','Max Muster']]],['action','Schließen']
        ]},
        {id:'event-interested-friends-empty',name:'Events · Interessierte Freunde (leer)',areas:[],blocks:[
            ['title','Interessierte Freunde'],['demo','Konzert im Groundlift'],['text','Momentan hat kein bestätigter Freund diese Veranstaltung auf der Merkliste.'],['action','Schließen']
        ]},
        {id:'event-interested-friends-error',name:'Events · Interessierte Freunde (Fehler)',areas:[],blocks:[
            ['title','Interessierte Freunde'],['demo','Konzert im Groundlift'],['text','Freundesliste konnte nicht geladen werden. Bitte erneut versuchen.'],['action','Schließen']
        ]},
        {id:'event',name:'Events · Detail',areas:[],blocks:[
            ['eventdetail'],['action','Zum Ticketshop'],['action','Anfahrt'],['action','Getränke/Snacks vorbestellen'],
            ['action','Im Kalender merken'],['action','Veranstaltung teilen'],['action','Zur Merkliste hinzufügen']
        ]},
        {id:'cinema',name:'Kino',areas:['App · Kino'],blocks:[
            ['heading','UNSER','KINOPROGRAMM'],['chips','Programm','Gutscheine'],['image','Kinofilm'],
            ['action','Bei Kinoheld öffnen'],['group','tile.cinema.highlight',[['action','Film-Highlights'],['demo','Film · Beispiel']]],['action','Kinoprogramm im Browser öffnen']
        ]},
        {id:'media',name:'Mediathek · Übersicht',group:'Mediathek / Live',areas:['App-Seiten · Mediathek','App · Preise'],blocks:[
            ['heading','MEDIATHEK'],['group','tile.media.video',[['image','Video'],['demo','Groundlift Video · Beispiel'],['action','Jetzt ansehen'],
            ['text','{minutes} Min. gratis reinschnuppern, danach einmalig {price}']]],['text','Aktuell sind keine Videos veröffentlicht.']
        ]},
        {id:'live',name:'Livestream aktiv',group:'Mediathek / Live',areas:['App-Seiten · Mediathek','App · Preise'],blocks:[
            ['group','tile.media.live',[['image','Aktiver Livestream'],['demo','Groundlift live · Beispiel'],['text','Livestream aktiv'],['action','Ansehen']]],
            ['heading','MEDIATHEK'],['group','tile.media.video',[['image','Video · Mediathek'],['action','Jetzt ansehen']]]
        ]},
        {id:'tickets',name:'Tickets · Übersicht',areas:[],blocks:[
            ['heading','MEINE','TICKETS'],['tile','Meine Tickets','','▱','tile.tickets.my'],['tile','Meine Vorbestellungen','Getränke & Snacks','☕','tile.tickets.orders'],
            ['tile','Geht auf mich!','Drinks & Snacks verschenken','♧','tile.tickets.gifts'],['tile','Merkliste','Gemerkte Veranstaltungen','♡','tile.tickets.favorites'],
            ['tile','Gutscheine','Gutscheine & Eintrittskarten verschenken','♢','tile.tickets.vouchers'],['tile','Meine Crew','Freunde verbinden','♧','tile.tickets.crew'],
            ['tile','Tipps zu deinen Events','Anreise, Vorbestellungen & Abholung','◉','tile.tickets.personal']
        ]},
        {id:'my-events',name:'Meine Events · Gebuchte Veranstaltungen',group:'Meine Tickets',web:true,areas:[],blocks:[
            ['title','Meine Events'],['panel',[['demo','Konzert im Groundlift'],['sample','17. Januar 2027 · 20:00 Uhr'],['action','Meine Tickets'],['action','Anfahrt'],['action','Getränke/Snacks vorbestellen']]],['action','Meine Vorbestellungen']
        ]},
        {id:'my-events-empty',name:'Meine Events · Keine Buchungen',group:'Meine Tickets',web:true,areas:[],blocks:[
            ['title','Meine Events'],['text','Keine kommenden Veranstaltungen mit bestätigten Tickets in diesem Kundenkonto.'],['action','Meine Vorbestellungen']
        ]},
        {id:'qr',name:'Gekauft · QR-Code',group:'Meine Tickets',web:true,areas:['App-Seiten · Tickets / Freigaben'],blocks:[
            ...ticketTop,ticketCard(['qr','Einlass-QR-Code']),...ticketFooter
        ]},
        {id:'qr-today',name:'Gekauft · Veranstaltung heute',group:'Meine Tickets',web:true,areas:[],blocks:[
            ...ticketTop,ticketCard(['qr','Einlass-QR-Code'],['pickup','Hinweis zur Anreise & zum Parken'],['sample','Parken auf dem Gelände der Alten Brauerei Stegen'],['action','Anfahrt']),...ticketFooter
        ]},
        {id:'qr-used',name:'Bereits eingecheckt / eingelöst',group:'Meine Tickets',web:true,areas:[],blocks:[
            ...ticketTop,ticketCard(['status','Bereits eingecheckt']),...ticketFooter
        ]},
        {id:'qr-missing',name:'Ticket ohne QR-Code',group:'Meine Tickets',web:true,areas:[],blocks:[
            ...ticketTop,ticketCard(['text','Kein Barcode verfügbar. Bitte Buchungsbestätigung verwenden.']),...ticketFooter
        ]},
        {id:'qr-empty',name:'Keine Tickets im Konto',group:'Meine Tickets',web:true,areas:[],blocks:[
            ...ticketTop,['text','Keine passenden Tickets vorhanden. Gastbuchungen, externe Veranstalter und Kinoheld sind hier nicht automatisch enthalten.'],...ticketFooter
        ]},
        {id:'qr-expired',name:'Veranstaltung gerade beendet',group:'Meine Tickets',web:true,areas:[],blocks:[
            ...ticketTop,['text','Keine aktuellen Tickets vorhanden.'],...ticketFooter
        ]},
        {id:'orders',name:'Übersicht · Guthaben und offene Bestellung',group:'Vorbestellungen & Guthaben',web:true,areas:['App-Seiten · Vorbestellungen / Guthaben'],blocks:[
            ...balanceIntro,...balanceForm,['action','Getränke/Snacks vorbestellen'],orderPanel('Bezahlt',{back:true,returnable:true}),['action','Aktualisieren'],['action','Geht auf mich!'],['action','Meine Events']
        ]},
        {id:'orders-empty',name:'Übersicht · Keine offenen Bestellungen',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Meine Vorbestellungen'],['action','Getränke/Snacks vorbestellen'],['text','Keine offenen Vorbestellungen.'],['action','Aktualisieren'],['action','Geht auf mich!'],['action','Meine Events']
        ]},
        {id:'order-bar',name:'Vorbestellung · Ausgabestelle wählen',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['demo','Vera Klima · Konzert'],['sample','17. Januar 2027 · 20:00 Uhr'],['subheading','Wo möchtest du abholen?'],['panel',[['demo','Sudhausbar'],['sample','Cocktails, Kaffee, Helles'],['action','Hier abholen']]],['panel',[['demo','Theaterbar'],['sample','Helles, Breze'],['action','Hier abholen']]],['action','Meine Events']
        ]},
        {id:'order-menu',name:'Vorbestellung · Produktauswahl',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['demo','Vera Klima · Konzert'],['sample','17. Januar 2027 · 20:00 Uhr'],['subheading','Getränke & Snacks vorbestellen'],['pickup','Abholung: {bar}'],['action','Ausgabestelle ändern'],['field','Abholzeit','Vor der Veranstaltung ▾'],['sample','Helles 0,5 l · 4,50 €    [ 2 ]'],['sample','Breze · 2,50 €    [ 1 ]'],['action','Weiter zur Zahlung'],['action','Meine Events']
        ]},
        {id:'order-unavailable',name:'Vorbestellung · Nicht verfügbar',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['demo','Vera Klima · Konzert'],['text','Für diese Veranstaltung sind momentan keine neuen Bestellungen möglich.'],['action','Meine Events']
        ]},
        {id:'order-slots',name:'Vorbestellung · Abholzeit auswählen',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['demo','Vera Klima · Konzert'],['subheading','Getränke & Snacks vorbestellen'],['pickup','Abholung: {bar}'],['field','Abholzeit','▾'],['panel',[['action','Vor der Veranstaltung'],['action','Für die Pause'],['action','Jetzt / während der Veranstaltung']]],['sample','Helles 0,5 l · 4,50 €    [ 2 ]'],['action','Weiter zur Zahlung']
        ]},
        {id:'order-not-open',name:'Vorbestellung · Ab einem späteren Zeitpunkt',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['demo','Vera Klima · Konzert'],['text','Vorbestellbar ab'],['sample','15.01.2027 um 12:00 Uhr.'],['action','Meine Events']
        ]},
        {id:'order-no-events',name:'Vorbestellung · Keine buchbare Veranstaltung',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Getränke/Snacks vorbestellen'],['text','Für deine gebuchten Veranstaltungen sind momentan keine neuen Vorbestellungen möglich.'],['action','Meine Vorbestellungen']
        ]},
        {id:'order-menu-changed',name:'Bestellung · Angebot geändert',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Deine Bestellung'],orderPanel('Zahlung noch nicht bestätigt'),['text','Die Ausgabestelle oder das Angebot wurde geändert. Bitte neu bestellen.'],['action','Neu bestellen'],...orderFooter
        ]},
        {id:'order-ended',name:'Vorbestellung · Veranstaltung beendet',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['demo','Vera Klima · Konzert'],['text','Die Veranstaltung ist beendet. Neue Bestellungen sind nicht mehr möglich.'],['action','Meine Events']
        ]},
        {id:'order-unpaid',name:'Bestellung · Zahlung ausstehend',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Deine Bestellung'],orderPanel('Zahlung noch nicht bestätigt'),['action','Zahlungsstatus / Zahlung'],...orderFooter
        ]},
        {id:'order-paid',name:'Bestellung · Bezahlt / zugewiesen',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:pickupDetail('Bezahlt')},
        {id:'order-preparing',name:'Bestellung · In Vorbereitung',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:pickupDetail('In Vorbereitung')},
        {id:'order-ready',name:'Bestellung · Abholbereit',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:pickupDetail('Deine Bestellung ist abholbereit')},
        {id:'order-collected',name:'Bestellung · Bereits abgeholt',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Deine Bestellung'],['text','Diese Bestellung wurde bereits abgeholt.'],['action','Meine Vorbestellungen'],['action','Getränke/Snacks vorbestellen']
        ]},
        {id:'order-cancelled',name:'Bestellung · Storniert / Zahlung ungültig',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Deine Bestellung'],orderPanel('Storniert / keine gültige Zahlung'),...orderFooter
        ]},
        {id:'credit-balance',name:'Guthaben · Produkte einlösbar',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ...balanceIntro,...balanceForm,['action','Getränke/Snacks vorbestellen']
        ]},
        {id:'credit-no-event',name:'Guthaben · Ohne passende Veranstaltung',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ...balanceIntro,['panel',[['sample','3 × Helles 0,5 l']]],['panel',[['sample','1 × Breze']]],['text','Du kannst dein Guthaben bei einer passenden gebuchten Veranstaltung einlösen.'],['action','Getränke/Snacks vorbestellen']
        ]},
        {id:'credit-paid',name:'Guthaben · Eingelöst / zugewiesen',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:pickupDetail('Bereits bezahlt',false)},
        {id:'credit-preparing',name:'Guthaben · In Vorbereitung',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:pickupDetail('In Vorbereitung',false)},
        {id:'credit-ready',name:'Guthaben · Abholbereit',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:pickupDetail('Deine Bestellung ist abholbereit',false)},
        {id:'credit-return',name:'Guthaben · Rückübertragung bestätigen',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Bestellung ins Guthaben zurücklegen'],['text',returnWarning],orderPanel('Bezahlt'),['action','Jetzt ins Guthaben übertragen'],['action','Abbrechen']
        ]},
        {id:'credit-return-ready',name:'Guthaben · Rückübertragung abholbereiter Bestellung',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Bestellung ins Guthaben zurücklegen'],['text',returnWarning],['text',readyWarning],orderPanel('Deine Bestellung ist abholbereit'),['action','Jetzt ins Guthaben übertragen'],['action','Abbrechen']
        ]},
        {id:'credit-pickup-return',name:'Guthaben · Bereits zugewiesene Einlösung zurücklegen',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Bestellung ins Guthaben zurücklegen'],['text',returnWarning],orderPanel('Bereits bezahlt',{price:false}),['action','Jetzt ins Guthaben übertragen'],['action','Abbrechen']
        ]},
        {id:'credit-redeem-error',name:'Guthaben · Einlösen fehlgeschlagen',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Guthaben einlösen'],['text','Dein Guthaben hat sich geändert. Bitte erneut auswählen.'],['action','Erneut auswählen']
        ]},
        {id:'credit-returned',name:'Guthaben · Erfolgreich zurückübertragen',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Meine Vorbestellungen'],['text','Deine Produkte sind wieder in deinem Guthaben.'],...balanceIntro.slice(1),...balanceForm,['action','Getränke/Snacks vorbestellen']
        ]},
        {id:'credit-error',name:'Guthaben · Rückübertragung nicht möglich',group:'Vorbestellungen & Guthaben',web:true,areas:[],blocks:[
            ['title','Übertragung nicht möglich'],['text','Diese Bestellung kann nicht zurückübertragen werden.'],['action','Meine Vorbestellungen']
        ]},
        {id:'gifts',name:'Shop · Drinks & Snacks',group:'Geschenke & Gutscheine',web:true,areas:['App-Seiten · Geschenke / Gutscheine'],blocks:[
            ['title','Geht auf mich!'],['text','Eine Runde geht auf dich – Drinks und Snacks verschenken.'],['panel',[...giftInfo,['pickup','Einlösbar an: {bar}'],['action','Dieses Geschenk kaufen']]],['subheading','Geschenk erhalten?'],['field','Geschenklink oder Code',''],['action','Geschenk öffnen'],['subheading','Meine Geschenke'],['text','Noch keine Geschenke erhalten.'],['action','Meine Vorbestellungen']
        ]},
        {id:'gifts-empty',name:'Shop · Keine Angebote',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Geht auf mich!'],['text','Eine Runde geht auf dich – Drinks und Snacks verschenken.'],['text','Aktuell keine Drinks oder Snacks im Angebot.'],['subheading','Geschenk erhalten?'],['field','Geschenklink oder Code',''],['action','Geschenk öffnen'],['subheading','Meine Geschenke'],['text','Noch keine Geschenke erhalten.']
        ]},
        {id:'gifts-closed',name:'Shop · Geschlossen',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Geht auf mich!'],['text','Der Geschenkeshop ist momentan geschlossen.'],['subheading','Meine Geschenke'],['text','Noch keine Geschenke erhalten.']
        ]},
        {id:'gift-unpaid',name:'Geschenk · Zahlung ausstehend',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:paidGift(['text','Zahlung noch nicht bestätigt.'],['action','Zur Zahlung'])},
        {id:'gift-paid',name:'Geschenk · Bezahlt / bereit zum Teilen',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:paidGift(['status','Bezahlt – bereit zum Verschenken!'],['action','Geschenk teilen'],['field','Geschenklink zum Kopieren','Beispiel-Geschenklink'])},
        {id:'gift-free',name:'Eintrittsgeschenk · Gratis gebucht',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Dein Geschenk'],['panel',[['demo','Konzert im Groundlift'],['sample','0,00 €'],['status','Gebucht – bereit zum Verschenken!'],['action','Geschenk teilen'],['field','Geschenklink zum Kopieren','Beispiel-Geschenklink']]],['action','Zur Übersicht']
        ]},
        {id:'gift-received',name:'Geschenk · Erhalten / noch nicht angenommen',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Du hast ein Geschenk!'],...giftInfo,['text','Mit „Geschenk annehmen“ wird es deinem angemeldeten Kundenkonto fest gutgeschrieben.'],['action','Geschenk annehmen'],['action','Zurück']
        ]},
        {id:'gift-claimed',name:'Geschenk · Angenommen / gutgeschrieben',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:paidGift(['status','Geschenk wurde dem Empfängerkonto gutgeschrieben.'])},
        {id:'gift-credit',name:'Geschenk · Im Produktguthaben',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Geht auf mich!'],['subheading','Meine Geschenke'],['panel',[...giftInfo,['text','Deinem Produktguthaben gutgeschrieben.'],['action','Mein Guthaben']]]
        ]},
        {id:'gift-invalid',name:'Geschenk · Nicht verfügbar',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Geschenk nicht verfügbar'],['text','Das Geschenk ist nicht verfügbar, bereits angenommen oder noch nicht bezahlt.'],['action','Meine Geschenke']
        ]},
        {id:'vouchers',name:'Gutscheine · Eintritt verschenken',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Gutscheine'],['action','Geschenkgutscheine kaufen'],['action','Eintrittskarte verschenken'],['subheading','Eintrittsgeschenk erhalten?'],['field','Geschenklink oder Code',''],['action','Geschenk öffnen']
        ]},
        {id:'gift-tickets-select',name:'Eintritt verschenken · Ticketauswahl',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['demo','Konzert im Groundlift'],['panel',[['demo','Sitzplatz · Kategorie A'],['sample','29,90 € inkl. MwSt.'],['action','Dieses Ticket verschenken']]],['panel',[['demo','Stehplatz'],['sample','19,90 € inkl. MwSt.'],['action','Dieses Ticket verschenken']]]
        ]},
        {id:'gift-ticket',name:'Eintrittsgeschenk · Nutzbar',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Gutscheine'],['subheading','Meine Eintrittsgeschenke'],['panel',[['demo','Konzert im Groundlift'],['action','Mein Eintrittsticket']]]
        ]},
        {id:'gift-ticket-used',name:'Eintrittsgeschenk · Bereits genutzt',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Gutscheine'],['subheading','Meine Eintrittsgeschenke'],['panel',[['demo','Konzert im Groundlift'],['status','Eintritt bereits genutzt.']]]
        ]},
        {id:'gift-ticket-expired',name:'Eintrittsgeschenk · Beendet',group:'Geschenke & Gutscheine',web:true,areas:[],blocks:[
            ['title','Gutscheine'],['subheading','Meine Eintrittsgeschenke'],['panel',[['demo','Konzert im Groundlift'],['text','Veranstaltung beendet oder Ticket nicht mehr verfügbar.']]]
        ]},
        {id:'media-paywall',name:'Video · Paywall',group:'Mediathek / Live',web:true,areas:[],blocks:[
            ['demo','Groundlift Live · Beispiel'],['text','Einmalig {price} inkl. MwSt.'],['text','Dauerhaft ansehen, solange der Inhalt angeboten wird.'],['action','Jetzt kaufen – {price}']
        ]},
        {id:'media-preview',name:'Video · Gratis-Vorschau aktiv',group:'Mediathek / Live',web:true,areas:[],blocks:[
            ['image','Videoplayer'],['demo','Groundlift Live · Beispiel'],['text','Gratis-Vorschau · noch'],['sample','03:42'],['text','· danach {price}'],['action','Jetzt kaufen – {price}']
        ]},
        {id:'media-preview-ended',name:'Video · Vorschau beendet',group:'Mediathek / Live',web:true,areas:[],blocks:[
            ['demo','Groundlift Live · Beispiel'],['text','Einmalig {price} inkl. MwSt.'],['text','Eine Wiedergabesitzung (bis zu 6 Stunden).'],['text','Die Gratis-Vorschau ist beendet.'],['action','Jetzt kaufen – {price}']
        ]},
        {id:'media-payment-pending',name:'Video · Zahlung ausstehend',group:'Mediathek / Live',web:true,areas:[],blocks:[
            ['demo','Groundlift Live · Beispiel'],['text','Einmalig {price} inkl. MwSt.'],['text','Die Zahlung ist noch nicht bestätigt. Bitte später erneut öffnen.'],['action','Jetzt kaufen – {price}']
        ]},
        {id:'media-paid',name:'Video · Bezahlt / Player',group:'Mediathek / Live',web:true,areas:[],blocks:[
            ['image','Videoplayer · Wiedergabe']
        ]},
        {id:'crew',name:'Übersicht / Kontaktabgleich',group:'Crew & Kontakte',web:true,areas:['App-Seiten · Meine Crew','App-Seiten · Kontaktabgleich'],blocks:[
            ['heading','Meine Crew'],['heading','Meine Freunde'],['panel',[['demo','Lisa · Beispiel'],['text','Verbunden'],['text','Weitere Optionen']]],
            ['heading','Freunde automatisch finden'],['heading','Gefundene Kontakte'],['action','Kontakte aktualisieren'],
            ['heading','Freunde einladen'],['action','Freunde einladen'],['text','Einladung annehmen'],['text','Freigaben'],['text','Mehr zu deinen Kontakten']
        ]},
        {id:'crew-auto-verify',name:'Community · Nummer auswählen',group:'Crew & Kontakte',web:true,areas:['App-Seiten · Automatischer Kontaktabgleich'],blocks:[
            ['title','Freunde automatisch finden'],['text','Deine Telefonnummer'],['demo','+49 170 1234567'],['action','Telefonnummer auswählen']
        ]},
        {id:'crew-auto-matches',name:'Community · Gefundene Kontakte',group:'Crew & Kontakte',web:true,areas:['App-Seiten · Automatischer Kontaktabgleich'],blocks:[
            ['title','Gefundene Kontakte'],['panel',[['demo','Lisa Muster'],['action','Freundschaft bestätigen'],['action','Ablehnen']]],['text','Wartet auf Antwort.'],['action','Kontakte aktualisieren']
        ]},
        {id:'crew-auto-active',name:'Community · Automatisch verbunden',group:'Crew & Kontakte',web:true,areas:['App-Seiten · Automatischer Kontaktabgleich'],blocks:[
            ['title','Freunde automatisch finden'],['heading','Meine Freunde'],['demo','Lisa Muster'],['action','Freundschaft entfernen'],['action','Telefonnummer und gefundene Freundschaften löschen']
        ]},
        {id:'crew-disabled',name:'Crew · Funktion deaktiviert',group:'Crew & Kontakte',web:true,areas:[],blocks:[
            ['title','Freunde'],['text','Diese Funktion ist momentan nicht aktiviert.'],['action','Besuche nicht mehr teilen']
        ]},
        {id:'crew-request',name:'Crew · Freundschaftsanfrage',group:'Crew & Kontakte',web:true,areas:[],blocks:[
            ['title','Meine Crew'],['panel',[['demo','Lisa Muster'],['text','Möchte sich mit dir verbinden.'],['action','Freundschaft bestätigen'],['action','Ablehnen']]]
        ]},
        {id:'crew-pending',name:'Crew · Anfrage gesendet',group:'Crew & Kontakte',web:true,areas:[],blocks:[
            ['title','Meine Crew'],['panel',[['demo','Lisa Muster'],['status','Anfrage gesendet'],['action','Anfrage zurückziehen']]]
        ]},
        {id:'crew-connected',name:'Crew · Freundschaft bestätigt',group:'Crew & Kontakte',web:true,areas:[],blocks:[
            ['title','Meine Crew'],['heading','Merkliste & Tickets'],['action','Merkliste und Tickets nicht mehr teilen'],['subheading','Meine Freunde'],['panel',[['demo','Lisa Muster'],['action','Freundschaft entfernen']]],['action','Besuche nicht mehr teilen']
        ]},
        {id:'parking',name:'Anreise & Parken',areas:['App · Parken','App · Anreise / Standort'],blocks:[
            ['heading','Anreise & Parken'],['text','Auf dem Gelände der Alten Brauerei Stegen dürfen Sie bei Abendveranstaltungen auch auf Firmenparkplätzen parken.'],
            ['action','Google Maps öffnen'],['heading','Alternative Parkmöglichkeiten'],['action','5 Minuten Fußweg'],
            ['action','3 Minuten Fußweg'],['action','10 Minuten Fußweg'],['action','Abbrechen']
        ]},
        {id:'settings',name:'Einstellungen · Übersicht',areas:['App · Einstellungen'],blocks:[
            ['heading','Einstellungen'],
            ['panel',[['title','Kundenkonto'],['text','Tickets, Bestellungen und persönliche Hinweise']]],
            ['panel',[['title','Benachrichtigungen'],['text','Entscheide, welche News du bekommst']]],
            ['panel',[['title','Meine Crew'],['text','Freunde finden und verbunden bleiben']]],
            ['panel',[['title','Datenschutz & Freigaben'],['text','Standort und freiwillige Hilfe']]],
            ['panel',[['title','Kontakt & Infos'],['text','Wir sind für dich da']]]
        ]},
        {id:'settings-account',name:'Einstellungen · Kundenkonto',areas:[],blocks:[
            ['heading','Kundenkonto'],['text','Noch nicht angemeldet'],['action','Kundenkonto verbinden'],
            ['text','Du bist verbunden'],['action','Dieses Handy vom Konto trennen']
        ]},
        {id:'settings-push',name:'Einstellungen · Benachrichtigungen',areas:['App · Persönliche Hinweise'],blocks:[
            ['heading','Benachrichtigungen'],['switch','Veranstaltungen'],['switch','Kino'],['switch','Livestreams & TV'],['switch','Aktionen'],
            ['heading','Tipps zu deinen Events'],['switch','Navigation zu Groundlift (3 Std. vorher)'],['switch','Getränk vorbestellen (2 Std. vorher)'],
            ['switch','Abholbereit (Bestellungen)'],['switch','Freunde sind bei einem Event'],['switch','Freunden einen Drink spendieren'],['switch','Freunde merken sich Events'],['switch','Freunde haben ein Ticket'],
            ['heading','Groundlift Moment'],['action','Gerät verbinden'],['action','Verbindung aufheben']
        ]},
        {id:'settings-crew',name:'Einstellungen · Crew',areas:[],blocks:[
            ['heading','Meine Crew'],['switch','Freunde automatisch finden'],['text','Entdecke, welche Freunde bei Groundlift dabei sind.'],['action','Meine Crew verwalten']
        ]},
        {id:'settings-privacy',name:'Einstellungen · Datenschutz & Freigaben',areas:[],blocks:[
            ['heading','Datenschutz & Freigaben'],['switch','App verbessern helfen'],['switch','Woher kommst du ungefähr?'],['title','Standort bei der Anreise'],['text','Wenn Du „Ich bin unterwegs“ antippst, wird nur Dein ungefährer Standort (3–4 km) geteilt, solange die App geöffnet ist. Keine Namen oder Tickets. Du kannst jederzeit stoppen. Die Meldung verschwindet spätestens 10 Minuten nach der letzten Aktualisierung.'],['action','Handy-Berechtigungen ändern'],['action','Datenschutz']
        ]},
        {id:'settings-info',name:'Einstellungen · Kontakt & Infos',areas:[],blocks:[
            ['heading','Kontakt & Infos'],['tile','Kontakt','','⌖','tile.settings.contact'],['action','Impressum'],['text','Version 1.0.32']
        ]},
        {id:'consent',name:'Erster Start · Kontakte',areas:['App · Freigaben'],blocks:[
            ['heading','Gemeinsam mehr erleben'],['text','Finde Deine Freunde bei Groundlift. Vertrauen ist uns wichtig: Die Kontaktdaten selbst bleiben auf Deinem Smartphone. Zum Abgleich senden wir nur Codes aus den Telefonnummern. Nur wenn ihr beide zustimmt, teilt ihr eure Eventpläne.'],['action','Nicht jetzt'],['action','Weiter']
        ]},
        {id:'consent-account',name:'Erster Start · Kundenkonto',areas:[],blocks:[
            ['heading','Schon mal bei Groundlift?'],['text','Melde dich an und hab deine Tickets und Highlights immer dabei – ganz ohne Ausdrucke.'],['action','Später'],['action','Anmelden']
        ]},
        {id:'other',name:'Weitere Dialoge und Meldungen',areas:[],blocks:[]}
    ];
    const values={count:'2',price:'9,90 €',price_label:'9,90 €',minutes:'5',hours:'1',seconds:'12',quantity:'4',bar:'Sudhausbar',friend:'Lisa',caption:'Beispiel'};
    const state={rows:[],bySource:new Map(),byKey:new Map(),byId:new Map(),current:null,page:'tickets',saving:false};
    const pageFor=id=>pages.find(p=>p.id===id)||pages[0];
    const dirty=r=>r.replacement!==r.base_replacement||r.visible!==r.base_visible;
    const displayed=r=>r.replacement||r.source;
    const sample=(s,examples={})=>s.replace(/\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g,(m,k)=>examples[k]||values[k]||m);
    const tileKeys=b=>b[0]==='panel'?b[1].flatMap(tileKeys):b[0]==='group'?[b[1],...b[2].flatMap(tileKeys)]:b[0]==='tile'&&b[4]?[b[4]]:[];
    const textOf=block=>block[0]==='panel'?block[1].flatMap(textOf):block[0]==='group'?block[2].flatMap(textOf):block[0]==='event'?['Infos & Tickets','Zur Merkliste hinzufügen','Interessierte Freunde: {count}']:block[0]==='eventdetail'?['Infos & Tickets']:['demo','image','number','sample'].includes(block[0])?[]:block[0]==='field'||block[0]==='qr'?[block[1]]:block[0]==='tile'?block.slice(1,3):['heading','chips'].includes(block[0])?block.slice(1):[block[1]];
    const explicit=new Set([...labels,'Live','Einstellungen','Aktualisieren',...pages.flatMap(p=>p.blocks.flatMap(textOf))]);
    function pageMatches(row,p){
        if(row.kind==='tile')return p.blocks.flatMap(tileKeys).includes(row.key);
        if(p.id==='other')return !explicit.has(row.source)&&!pages.some(q=>q.id!=='other'&&q.areas.includes(row.area));
        return p.blocks.some(b=>textOf(b).includes(row.source))||(!explicit.has(row.source)&&p.areas.includes(row.area));
    }
    function sourcePage(row){
        if(row.kind==='tile')return pageMatches(row,pageFor(state.page))?state.page:(pages.find(p=>pageMatches(row,p))||pages[0]).id;
        if(row.source==='Live')return 'live';
        if(pageMatches(row,pageFor(state.page)))return state.page;
        const p=pages.find(p=>p.blocks.some(b=>textOf(b).includes(row.source)))||pages.find(p=>p.areas.includes(row.area));
        return labels.includes(row.source)||row.source==='Live'||row.source==='Einstellungen'||row.source==='Aktualisieren'?state.page:p?p.id:'other';
    }
    function notice(message,error=false){$('notice').textContent=message;$('notice').classList.toggle('error',error);}
    function updateStatus(){
        const count=state.rows.filter(dirty).length,hidden=state.rows.filter(r=>!r.visible).length;
        const tiles=state.rows.filter(r=>r.kind==='tile').length;
        $('counter').textContent=(state.rows.length-tiles)+' Texte · '+tiles+' Kacheln · '+hidden+' aus';
        $('save').disabled=!count||state.saving;
        $('save').textContent=state.saving?'Speichert …':count?'Speichern ('+count+')':'Speichern';
        $('selected-status').textContent=state.current?(dirty(state.current)?'Ungespeichert':state.current.visible?'Sichtbar':'Ausgeblendet'):'';
        for(const id of ['replacement','visible-yes','visible-no','reset','reload'])$(id).disabled=state.saving;
    }
    function pick(row,changePage=false){
        state.current=row;
        if(changePage){state.page=sourcePage(row);$('screen').value=state.page;}
        renderEditor();renderPhone();renderCatalog();updateStatus();
        if(changePage){const target=$('phone-content').querySelector('[data-id="'+row.id+'"]');if(target) target.scrollIntoView({block:'nearest'});}
    }
    function element(source,cls='text',opts={}){
        if(!source)return null;
        const row=state.bySource.get(source);
        if(!row)return null;
        if(!row.visible&&!$('show-hidden').checked)return null;
        const n=el('button','p-element '+cls+(row.visible?'':' is-hidden')+(state.current===row?' selected':''));
        n.type='button';n.dataset.id=String(row.id);n.title=row.visible?'Bearbeiten: '+source:'Ausgeblendet · '+source;
        n.setAttribute('aria-label',(row.visible?'Bearbeiten: ':'Ausgeblendet: ')+source);
        if(opts.symbol){n.append(el('span',cls==='nav'?'nav-symbol':'',opts.symbol));}
        if(!opts.symbolOnly)n.append(el('span','',sample(displayed(row),opts.examples)));
        if(cls==='switch')n.append(el('span','p-switch'));
        if(opts.active)n.classList.add('active-nav');if(source==='Live'&&state.page==='live')n.classList.add('live-nav');
        n.addEventListener('click',()=>pick(row));
        return n;
    }
    function append(parent,node){if(node)parent.append(node);}
    function eventCard(detail=false){
        const c=el('div','phone-card'),pic=el('div','demo-image','Veranstaltungsbild');
        if(!detail){
            const corner=el('div','preview-event-corner');
            const badge=element('Interessierte Freunde: {count}','preview-friend-badge',{symbol:'🔔 2',symbolOnly:true});
            append(corner,badge);
            append(corner,element('Zur Merkliste hinzufügen','preview-heart',{symbol:'♡',symbolOnly:true}));
            pic.append(corner);
        }
        c.append(pic,el('div','demo-label','SA · 17. JANUAR · 20:00'),el('div','demo-title','Konzert im Groundlift'));
        if(!detail)append(c,element('Infos & Tickets','action primary-app'));
        return c;
    }
    // The outline and its own control select the container without selecting
    // or accidentally toggling any of the independently editable children.
    function tileWrap(parent,key,build){
        const row=state.byKey.get(key);
        if(!row){build(parent);return;}
        if(!row.visible&&!$('show-hidden').checked)return;
        const wrap=el('div','p-tile-wrap'+(row.visible?'':' tile-hidden')+(state.current===row?' tile-selected':''));
        wrap.dataset.tileKey=key;
        const control=el('button','tile-select'+(row.visible?'':' is-hidden'),row.visible?'▧ Kachel':'▧ Kachel ausgeblendet');
        control.type='button';control.dataset.id=String(row.id);
        control.title='Ganze Kachel bearbeiten: '+row.source;
        control.setAttribute('aria-label',control.title);
        control.addEventListener('click',()=>pick(row));
        wrap.addEventListener('click',e=>{if(e.target===wrap)pick(row);});
        wrap.append(control);build(wrap);parent.append(wrap);
    }
    function block(parent,b,inside=false){
        const [type,a,c,icon,key]=b;let n;
        if(type==='panel'){n=el('div','phone-card '+(c||''));a.forEach(child=>block(n,child));parent.append(n);return;}
        if(type==='number'){parent.append(el('div','demo-number',a));return;}
        if(type==='sample'){parent.append(el('div','demo-sample',a));return;}
        if(type==='field'){n=el('div','preview-field');append(n,element(a,'field-label'));n.append(el('div','sample-input',c||'Beispieleingabe'));parent.append(n);return;}
        if(type==='group'){tileWrap(parent,a,wrap=>c.forEach(child=>block(wrap,child)));return;}
        if(type==='tile'&&key&&!inside){tileWrap(parent,key,wrap=>block(wrap,b,true));return;}
        if(type==='tile'){
            const title=element(a,'tile-title');
            n=el('div','phone-tile');const body=el('div','tile-body');append(body,title);append(body,element(c,'tile-sub'));
            n.append(el('div','tile-icon',icon),body,el('div','tile-arrow','›'));parent.append(n);return;
        }
        if(type==='heading'||type==='chips'){
            n=el('div',type==='heading'?'p-heading':'p-chips');for(const s of b.slice(1))append(n,element(s,type==='heading'?'heading':'chip'));if(n.childElementCount)parent.append(n);return;
        }
        if(type==='hero'){n=el('div','demo-image hero');append(n,element(a,'heading'));parent.append(n);return;}
        if(type==='image'){parent.append(el('div','demo-image',a));return;}
        if(type==='demo'){parent.append(el('div','demo-title',a));return;}
        if(type==='event'||type==='eventdetail'){parent.append(eventCard(type==='eventdetail'));return;}
        if(type==='qr'){
            n=el('div','qr-preview');n.append(el('div','demo-qr','QR · MUSTER'));append(n,element(a,'qr-caption'));parent.append(n);return;
        }
        append(parent,element(a,type==='action'?'action':type,{examples:c&&typeof c==='object'?c:undefined}));
    }
    function renderPhone(){
        const body=$('phone-content'),oldScroll=body.scrollTop,p=pageFor(state.page);
        body.replaceChildren();$('phone-actions').replaceChildren();$('phone-nav').replaceChildren();
        append($('phone-actions'),element('Aktualisieren','icon',{symbol:'↻',symbolOnly:true}));
        append($('phone-actions'),element('Einstellungen','icon',{symbol:'⚙',symbolOnly:true}));
        $('phone').classList.toggle('web-preview',!!p.web);
        $('preview-state').textContent=(p.group?p.group+' · ':'')+p.name;
        if(p.web){
            const back=el('span','preview-back','‹');$('phone-actions').replaceChildren(back);if(p.group!=='Mediathek / Live')append($('phone-actions'),element('GROUNDLIFT','web-app-title'));
        }
        const navLabels=state.page==='live'?['Home','Events','Kino','Live','Tickets']:labels;
        if(!p.web)navLabels.forEach((s,i)=>append($('phone-nav'),element(s,'nav',{symbol:navIcons[i],active:(i===0&&p.id==='home')||(i===1&&['events','event'].includes(p.id))||(i===2&&p.id==='cinema')||(i===3&&['media','live'].includes(p.id))||(i===4&&['tickets','qr','orders','gifts','crew'].includes(p.id))})));
        p.blocks.forEach(b=>block(body,b));
        const seen=new Set(p.blocks.flatMap(textOf));
        // Every remaining catalog entry is editable in an appropriate
        // alternative state rather than invented dynamic customer content.
        const extras=state.rows.filter(r=>r.kind!=='tile'&&pageMatches(r,p)&&!seen.has(r.source)&&(r.visible||$('show-hidden').checked));
        if(state.current&&state.current.kind!=='tile'&&sourcePage(state.current)===p.id&&!seen.has(state.current.source)&&!labels.includes(state.current.source)&&!['Aktualisieren','Einstellungen','Live'].includes(state.current.source)&&!extras.includes(state.current)&&($('show-hidden').checked||state.current.visible))extras.unshift(state.current);
        if(extras.length){const section=el('div','p-section');section.append(el('p','p-section-title','Weitere Texte dieser Ansicht'));extras.forEach(r=>append(section,element(r.source,'text')));body.append(section);}
        body.scrollTop=oldScroll;
    }
    function renderEditor(){
        const r=state.current;
        $('edit-card').hidden=!r;if(!r)return;
        $('selection-meta').textContent=r.area+(r.kind==='tile'?' · Ganze Kachel':' · Text / Button');
        $('original-label').textContent=r.kind==='tile'?'Kachel':'Originaltext';
        $('replacement-section').hidden=r.kind==='tile';
        $('reset').textContent=r.kind==='tile'?'Kachel wieder anzeigen':'Original wiederherstellen';
        $('original').textContent=r.source;
        $('replacement').value=r.replacement;
        $('visible-yes').checked=r.visible;$('visible-no').checked=!r.visible;
        const placeholders=r.source.match(/\{[a-zA-Z_][a-zA-Z0-9_]*\}/g)||[];
        $('placeholders').textContent=placeholders.length?'Platzhalter beibehalten: '+placeholders.join(' · '):'Leer = Originaltext';
        $('context').hidden=!r.required&&r.kind!=='tile';
        $('context').textContent=r.kind==='tile'?'Diese Einstellung blendet die komplette Kachel inklusive Inhalt aus. Die Texte und Buttons behalten ihre eigenen Einstellungen.':r.required?'Auch dieser Eintrag ist frei bearbeitbar. Bei einem konkreten Sicherheits-, Einwilligungs-, Widerrufs- oder Zahlungsvorgang kann die notwendige Originalinformation getrennt angezeigt werden.':'';
    }
    function renderCatalog(){
        const root=$('catalog'),scroll=root.scrollTop,search=$('search').value.toLocaleLowerCase('de').trim(),area=$('area').value,status=$('filter').value,kind=$('kind-filter').value;
        const rows=state.rows.filter(r=>(!kind||r.kind===kind)&&(!area||r.area===area)&&(!search||(r.source+' '+r.replacement+' '+r.area).toLocaleLowerCase('de').includes(search))&&(status==='all'||(status==='hidden'&&!r.visible)||(status==='custom'&&(r.replacement!==''||!r.visible))));
        root.replaceChildren();
        if(!rows.length)root.append(el('div','empty','Keine passenden Elemente.'));
        rows.forEach(r=>{
            const b=el('button','catalog-row'+(r===state.current?' chosen':''));b.type='button';b.dataset.id=String(r.id);
            const t=el('div','row-text');t.append(el('span','row-label',(r.kind==='tile'?'▧ ':'')+displayed(r)),el('small','',r.area));
            const stat=el('span','row-state'+(!r.visible?' off':'')+(dirty(r)?' dirty':''),dirty(r)?'Ungespeichert':r.visible?(r.replacement?'Geändert':'An'): 'Aus');
            b.append(t,stat);b.addEventListener('click',()=>pick(r,true));root.append(b);
        });
        root.scrollTop=scroll;
    }
    function edited(){
        if(!state.current||state.saving)return;
        if(state.current.kind!=='tile')state.current.replacement=$('replacement').value;
        state.current.visible=$('visible-yes').checked;
        notice('');renderPhone();renderCatalog();updateStatus();
    }
    async function load(){
        if(state.saving)return;
        if(state.rows.some(dirty)&&!window.confirm('Ungespeicherte Änderungen verwerfen?'))return;
        try{
            const res=await fetch(BASE+'/data',{credentials:'same-origin',cache:'no-store'});
            if(!res.ok)throw Error('Zugriff oder Laden fehlgeschlagen.');
            const data=await res.json();
            if(!Array.isArray(data.rows))throw Error('Die Textliste konnte nicht geladen werden.');
            state.rows=data.rows.map(r=>({...r,kind:r.kind||'text',base_replacement:r.replacement,base_visible:r.visible}));
            state.byId=new Map(state.rows.map(r=>[r.id,r]));state.bySource=new Map(state.rows.filter(r=>r.kind!=='tile').map(r=>[r.source,r]));state.byKey=new Map(state.rows.filter(r=>r.kind==='tile').map(r=>[r.key,r]));
            $('area').replaceChildren(el('option','','Alle Bereiche'));$('area').firstChild.value='';
            for(const area of new Set(state.rows.map(r=>r.area))){const o=el('option','',area);o.value=area;$('area').append(o);}
            pick(state.bySource.get('Meine Tickets')||state.rows[0]||null);notice('');
        }catch(e){notice(e.message||'Die Textliste konnte nicht geladen werden.',true);}
    }
    async function save(){
        if(state.saving)return;
        const changes=state.rows.filter(dirty).map(({id,replacement,visible,base_replacement,base_visible})=>({id,replacement,visible,base_replacement,base_visible}));
        if(!changes.length)return;
        state.saving=true;$('app').classList.add('saving');updateStatus();notice('');
        try{
            const body=new URLSearchParams({csrf_token:$('app').dataset.csrf,payload:JSON.stringify(changes)});
            const res=await fetch(BASE+'/save',{method:'POST',credentials:'same-origin',body});
            const data=await res.json();
            if(!res.ok||!data.ok)throw Error(data.error||'Speichern fehlgeschlagen.');
            for(const row of data.rows){const target=state.byId.get(row.id);if(target){Object.assign(target,row,{base_replacement:row.replacement,base_visible:row.visible});}}
            notice('Gespeichert. Die App übernimmt die Änderungen beim nächsten Aktualisieren.');
            renderEditor();renderPhone();renderCatalog();
        }catch(e){notice(e.message||'Speichern fehlgeschlagen. Bitte neu laden.',true);}
        finally{state.saving=false;$('app').classList.remove('saving');updateStatus();}
    }
    if(typeof module!=='undefined'&&module.exports){module.exports={pages,explicit,dirty,displayed,sample,textOf,pageMatches,tileKeys};return;}
    const groups=new Map();
    for(const p of pages){
        const label=p.group||'App & allgemeine Ansichten';
        if(!groups.has(label)){const group=el('optgroup');group.label=label;groups.set(label,group);$('screen').append(group);}
        const opt=el('option','',p.name);opt.value=p.id;groups.get(label).append(opt);
    }
    $('screen').value=state.page;
    $('screen').addEventListener('change',()=>{state.page=$('screen').value;$('phone-content').scrollTop=0;renderPhone();});
    $('show-hidden').addEventListener('change',renderPhone);
    $('replacement').addEventListener('input',edited);
    $('visible-yes').addEventListener('change',edited);$('visible-no').addEventListener('change',edited);
    $('reset').addEventListener('click',()=>{if(!state.current||state.saving)return;state.current.replacement='';state.current.visible=true;renderEditor();renderPhone();renderCatalog();updateStatus();});
    $('search').addEventListener('input',renderCatalog);$('area').addEventListener('change',renderCatalog);$('filter').addEventListener('change',renderCatalog);$('kind-filter').addEventListener('change',renderCatalog);
    $('save').addEventListener('click',save);$('reload').addEventListener('click',load);
    window.addEventListener('beforeunload',event=>{if(state.rows.some(dirty)){event.preventDefault();event.returnValue='';}});
    load();
})();
