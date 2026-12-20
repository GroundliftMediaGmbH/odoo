/* The Groundlift app copy editor. No HTML is constructed from replacement text. */
(function () {
    'use strict';
    const BASE='/groundlift/app/text-manager';
    const $=id=>document.getElementById(id);
    const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
    const labels=['Home','Events','Kino','Mediathek','Tickets'];
    const navIcons=['⌂','▦','▤','▷','▱'];
    const pages=[
        {id:'home',name:'Home',areas:[],blocks:[
            ['group','tile.home.hero',[['hero','BÜHNE\nKINO\nLIEBLINGSLOCATION']]],
            ['group','tile.home.banner',[['image','Aktionsbanner'],['demo','Special · Beispiel'],['action','Entdecken']]],
            ['group','tile.home.special',[['demo','Individuelle Home-Kachel · Beispiel']]],
            ['group','tile.home.highlight',[['heading','NÄCHSTE','HIGHLIGHTS'],['event']]]
        ]},
        {id:'events',name:'Events · Übersicht',areas:[],blocks:[
            ['heading','EVENTS &','TICKETS'],['search','Veranstaltung suchen'],['chips','Alle','Merkliste','Meine Events'],['group','tile.events.card',[['event']]],['group','tile.events.travel',[['demo','Anreise · Beispiel'],['action','Ich bin unterwegs'],['action','Anfahrt']]]
        ]},
        {id:'event',name:'Events · Detail',areas:[],blocks:[
            ['eventdetail'],['action','Zum Ticketshop'],['action','Anfahrt'],['action','Getränke/Snacks vorbestellen'],
            ['action','Im Kalender merken'],['action','Veranstaltung teilen'],['action','Zur Merkliste hinzufügen']
        ]},
        {id:'cinema',name:'Kino',areas:['App · Kino'],blocks:[
            ['heading','UNSER','KINOPROGRAMM'],['chips','Programm','Gutscheine'],['image','Kinofilm'],
            ['action','Bei Kinoheld öffnen'],['group','tile.cinema.highlight',[['action','Film-Highlights'],['demo','Film · Beispiel']]],['action','Kinoprogramm im Browser öffnen']
        ]},
        {id:'media',name:'Mediathek / Live',areas:['App-Seiten · Mediathek','App · Preise'],blocks:[
            ['heading','MEDIATHEK'],['group','tile.media.video',[['image','Video'],['demo','Groundlift Video · Beispiel'],['action','Jetzt ansehen'],
            ['text','{minutes} Min. gratis reinschnuppern, danach einmalig {price}']]],['text','Aktuell sind keine Videos veröffentlicht.']
        ]},
        {id:'live',name:'Mediathek · Livestream aktiv',areas:['App-Seiten · Mediathek','App · Preise'],blocks:[
            ['group','tile.media.live',[['image','Aktiver Livestream'],['demo','Groundlift live · Beispiel'],['text','Livestream aktiv'],['action','Ansehen']]],
            ['heading','MEDIATHEK'],['group','tile.media.video',[['image','Video · Mediathek'],['action','Jetzt ansehen']]]
        ]},
        {id:'tickets',name:'Tickets · Übersicht',areas:[],blocks:[
            ['heading','MEINE','TICKETS'],['tile','Meine Tickets','','▱','tile.tickets.my'],['tile','Meine Vorbestellungen','Getränke & Snacks','☕','tile.tickets.orders'],
            ['tile','Geht auf mich!','Drinks & Snacks verschenken','♧','tile.tickets.gifts'],['tile','Merkliste','Gemerkte Veranstaltungen','♡','tile.tickets.favorites'],
            ['tile','Gutscheine','Gutscheine & Eintrittskarten verschenken','♢','tile.tickets.vouchers'],['tile','Meine Crew','Freunde verbinden','♧','tile.tickets.crew'],
            ['tile','Persönliche Veranstaltungshinweise','Anreise, Vorbestellungen & Abholung','◉','tile.tickets.personal']
        ]},
        {id:'qr',name:'Meine Tickets · QR-Codes',areas:['App-Seiten · Tickets / Freigaben'],blocks:[
            ['heading','MEINE','TICKETS'],['demo','Konzert · Beispiel'],['demo','17. Januar · 20:00'],['qr'],
            ['text','Bereits eingecheckt'],['action','Anfahrt'],['action','Kundenkonto'],['action','Abmelden']
        ]},
        {id:'orders',name:'Meine Vorbestellungen / Guthaben',areas:['App-Seiten · Vorbestellungen / Guthaben'],blocks:[
            ['heading','Meine Vorbestellungen'],['heading','Dein Guthaben'],['demo','2 × Helles 0,5 l · Beispiel'],
            ['text','Deine Bestellung bleibt gültig – löse sie bei deinem nächsten Besuch ein.'],['action','Jetzt bestellen'],
            ['action','Getränke/Snacks vorbestellen'],['heading','Deine Bestellung'],['text','Abholung: {bar}'],
            ['text','Abholbereit'],['action','Bestellung öffnen']
        ]},
        {id:'gifts',name:'Geht auf mich! / Gutscheine',areas:['App-Seiten · Geschenke / Gutscheine'],blocks:[
            ['heading','Geht auf mich!'],['text','Eine Runde geht auf dich – Drinks und Snacks verschenken.'],['demo','Cocktail · Beispiel · 8,50 €'],
            ['action','Dieses Geschenk kaufen'],['heading','Meine Geschenke'],['action','Geschenk annehmen'],['action','Geschenk teilen'],
            ['action','Eintrittskarten verschenken']
        ]},
        {id:'crew',name:'Meine Crew / Kontaktabgleich',areas:['App-Seiten · Meine Crew','App-Seiten · Kontaktabgleich'],blocks:[
            ['heading','Meine Crew'],['action','Veranstaltungsbesuche mit bestätigten Freunden teilen'],['heading','Meine Freunde'],['demo','Lisa · Beispiel'],
            ['action','Freund aus Kontakten einladen'],['action','Telefonkontakte abgleichen'],['action','Freundschaft anfragen'],
            ['action','Freundschaft bestätigen & freigeben'],['action','Auffindbarkeit und Kontaktvorschläge löschen'],['action','Freundesfreigabe ausschalten']
        ]},
        {id:'parking',name:'Anreise & Parken',areas:['App · Parken','App · Anreise / Standort'],blocks:[
            ['heading','Anreise & Parken'],['text','Auf dem Gelände der Alten Brauerei Stegen dürfen Sie bei Abendveranstaltungen auch auf Firmenparkplätzen parken.'],
            ['action','Google Maps öffnen'],['heading','Alternative Parkmöglichkeiten'],['action','5 Minuten Fußweg'],
            ['action','3 Minuten Fußweg'],['action','10 Minuten Fußweg'],['action','Abbrechen']
        ]},
        {id:'settings',name:'Einstellungen & Hinweise',areas:['App · Persönliche Hinweise'],blocks:[
            ['heading','Einstellungen'],['heading','DEINE','BENACHRICHTIGUNGEN'],['switch','Veranstaltungen'],['switch','Kino'],['switch','Livestreams & TV'],['switch','Aktionen'],
            ['heading','Persönliche Veranstaltungshinweise'],['switch','Navigation zu Groundlift (3 Std. vorher)'],['switch','Getränk vorbestellen (2 Std. vorher)'],
            ['switch','Abholbereit (Bestellungen)'],['switch','Freunde sind bei einem Event'],['switch','Freunden einen Drink spendieren'],
            ['action','Meine Crew verwalten'],['action','Telefonkontakte abgleichen'],['action','Geräteverbindung aufheben'],
            ['switch','Anonyme Nutzungsstatistik'],['switch','Freiwillige Einzugsgebietsstatistik'],['action','Standortberechtigung'],
            ['action','Datenschutz'],['action','Impressum'],['tile','Kontakt','','⌖','tile.settings.contact']
        ]},
        {id:'consent',name:'Erster Start · Freigaben',areas:['App · Freigaben','App · Groundlift Moment'],blocks:[
            ['heading','Deine freiwilligen Freigaben'],['text','Du kannst Groundlift auch ohne diese Freigaben nutzen und sie jederzeit in den Einstellungen ändern.'],
            ['switch','Nutzungsstatistik'],['text','Hilf uns, die App zu optimieren'],['switch','IP-Einzugsgebiete'],
            ['text','Hilf uns, neue Einzugsgebiete zu erschließen.'],['switch','Standort für die Anreise'],
            ['text','Wir warten auf euch, wenn einige von euch im Stau stehen'],['action','Ohne Freigaben'],['action','Auswahl speichern'],['action','Alle erlauben']
        ]},
        {id:'other',name:'Weitere Dialoge und Meldungen',areas:[],blocks:[]}
    ];
    const values={price:'9,90 €',price_label:'9,90 €',minutes:'5',hours:'1',seconds:'12',quantity:'4',bar:'Sudhausbar',friend:'Lisa',caption:'Beispiel'};
    const state={rows:[],bySource:new Map(),byKey:new Map(),byId:new Map(),current:null,page:'tickets',saving:false};
    const pageFor=id=>pages.find(p=>p.id===id)||pages[0];
    const dirty=r=>r.replacement!==r.base_replacement||r.visible!==r.base_visible;
    const displayed=r=>r.replacement||r.source;
    const sample=s=>s.replace(/\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g,(m,k)=>values[k]||m);
    const tileKeys=b=>b[0]==='group'?[b[1],...b[2].flatMap(tileKeys)]:b[0]==='tile'&&b[4]?[b[4]]:[];
    const textOf=block=>block[0]==='group'?block[2].flatMap(textOf):block[0]==='event'?['Infos & Tickets']:block[0]==='eventdetail'?['Infos & Tickets']:['demo','image','qr'].includes(block[0])?[]:block[0]==='tile'?block.slice(1,3):block.slice(1);
    const explicit=new Set([...labels,'Live','Einstellungen','Aktualisieren',...pages.flatMap(p=>p.blocks.flatMap(textOf))]);
    function pageMatches(row,p){
        if(row.kind==='tile')return p.blocks.flatMap(tileKeys).includes(row.key);
        if(p.id==='other')return !explicit.has(row.source)&&!pages.some(q=>q.id!=='other'&&q.areas.includes(row.area));
        return p.blocks.some(b=>textOf(b).includes(row.source))||p.areas.includes(row.area);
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
        if(!opts.symbolOnly)n.append(el('span','',sample(displayed(row))));
        if(cls==='switch')n.append(el('span','p-switch'));
        if(opts.active)n.classList.add('active-nav');if(source==='Live'&&state.page==='live')n.classList.add('live-nav');
        n.addEventListener('click',()=>pick(row));
        return n;
    }
    function append(parent,node){if(node)parent.append(node);}
    function eventCard(detail=false){
        const c=el('div','phone-card');c.append(el('div','demo-image','Veranstaltungsbild'),el('div','demo-label','SA · 17. JANUAR · 20:00'),el('div','demo-title','Konzert im Groundlift'));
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
        if(type==='qr'){parent.append(el('div','demo-qr','QR-Code · Vorschau'));return;}
        append(parent,element(a,type==='action'?'action':type));
    }
    function renderPhone(){
        const body=$('phone-content'),oldScroll=body.scrollTop,p=pageFor(state.page);
        body.replaceChildren();$('phone-actions').replaceChildren();$('phone-nav').replaceChildren();
        append($('phone-actions'),element('Aktualisieren','icon',{symbol:'↻',symbolOnly:true}));
        append($('phone-actions'),element('Einstellungen','icon',{symbol:'⚙',symbolOnly:true}));
        const navLabels=state.page==='live'?['Home','Events','Kino','Live','Tickets']:labels;
        navLabels.forEach((s,i)=>append($('phone-nav'),element(s,'nav',{symbol:navIcons[i],active:(i===0&&p.id==='home')||(i===1&&['events','event'].includes(p.id))||(i===2&&p.id==='cinema')||(i===3&&['media','live'].includes(p.id))||(i===4&&['tickets','qr','orders','gifts','crew'].includes(p.id))})));
        p.blocks.forEach(b=>block(body,b));
        const seen=new Set(p.blocks.flatMap(textOf));
        // Every remaining catalog entry is editable in an appropriate
        // alternative state rather than invented dynamic customer content.
        const extras=state.rows.filter(r=>r.kind!=='tile'&&pageMatches(r,p)&&!seen.has(r.source)&&(r.visible||$('show-hidden').checked));
        if(state.current&&state.current.kind!=='tile'&&sourcePage(state.current)===p.id&&!seen.has(state.current.source)&&!labels.includes(state.current.source)&&!['Aktualisieren','Einstellungen','Live'].includes(state.current.source)&&!extras.includes(state.current)&&($('show-hidden').checked||state.current.visible))extras.unshift(state.current);
        if(extras.length){const section=el('div','p-section');section.append(el('p','p-section-title','Weitere Texte · alternative Zustände'));extras.forEach(r=>append(section,element(r.source,'text')));body.append(section);}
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
    for(const p of pages){const opt=el('option','',p.name);opt.value=p.id;$('screen').append(opt);}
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
