(() => {
    'use strict';
    const root = document.getElementById('labels');
    const endpoint = '/gl-inventar/barcodes/api';
    const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const $ = id => document.getElementById(id);
    const groups = [
        ['Bogen & Raster', [
            ['cols','Spalten',1,25,1], ['rows','Zeilen',1,50,1],
            ['left','Linker Rand (mm)',0,210], ['top','Oberer Rand (mm)',0,297],
            ['pitch_x','Raster horizontal (mm)',1,210], ['pitch_y','Standardraster vertikal (mm)',1,297],
            ['label_w','Etikettenbreite (mm)',1,210], ['label_h','Etikettenhöhe (mm)',1,297],
        ]],
        ['Bedruckbares Schriftfeld', [
            ['field_x','Abstand von Etikett links (mm)',0,210], ['field_y','Abstand von Etikett oben (mm)',0,297],
            ['field_w','Druckfeldbreite (mm)',1,210], ['field_h','Druckfeldhöhe (mm)',1,297],
            ['inset','Innenabstand (mm)',0.2,20], ['bar_h','Balkenhöhe (mm)',3,100],
            ['font_h','Zifferngröße (mm)',1.5,12],
        ]],
        ['Feinjustierung des gesamten Druckbildes', [
            ['offset_x','Horizontal + rechts (mm)',-30,30], ['offset_y','Vertikal + unten (mm)',-30,30],
        ]],
    ];
    const keys = groups.flatMap(g => g[1].map(f => f[0]));
    let renderedGapCount=-1;
    let preview, builtins, presets, name, timer, tail = Promise.resolve(), revision = 0, pending = false, busy = false, older = null, lastUrl = null;
    async function api(action, data = {}) {
        const response = await fetch(endpoint, {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/x-www-form-urlencoded'}, body:new URLSearchParams({csrf_token:root.dataset.csrf,action,payload:JSON.stringify(data)})});
        let body;
        try { body = await response.json(); } catch (_) { throw new Error('Die Sitzung oder Serververbindung ist nicht verfügbar. Bitte Seite neu laden.'); }
        if (!response.ok || !body.ok) throw new Error(body.error || 'Serverfehler.');
        return body.data;
    }
    function notice(message, error=false) {
        $('notice').textContent=message;
        $('notice').className=error?'error':'success';
    }
    function writeState(message, error=false) {
        $('saved').textContent=message; $('saved').className=error?'error':'muted';
    }
    // Empty values inherit the common pitch, while an entered 0 is an intentional zero gap.
    function syncRowGapInputs(savedLayout=null) {
        const rowField=$('f_rows'), rows=Number(rowField.value);
        if(!rowField.value||!Number.isInteger(rows)||rows<1||rows>50)return;
        const count=rows-1,container=$('row-gap-fields');
        if(savedLayout!==null||renderedGapCount!==count){
            const existing=savedLayout!==null
                ? (savedLayout.row_gaps||[])
                : Array.from(container.querySelectorAll('input'),input=>input.value);
            container.innerHTML=Array.from({length:count},(_,i)=>
                `<label class="field dim-field" data-dim="row_gap_${i}">Zeile ${i+1} → ${i+2} (mm)<input type="number" step="0.01" min="0" max="297" id="f_row_gap_${i}" value="${esc(existing[i]??'')}" inputmode="decimal" aria-describedby="row-gap-standard"></label>`
            ).join('');
            renderedGapCount=count;
        }
        $('row-gap-section').hidden=count===0;
        const pitch=$('f_pitch_y').value, height=$('f_label_h').value;
        const gap=pitch!==''&&height!==''?Number(pitch)-Number(height):NaN;
        const pretty=Number.isFinite(gap)?gap.toLocaleString('de-DE',{maximumFractionDigits:2}):'–';
        $('row-gap-standard').textContent='Standardabstand: '+pretty+' mm (Raster vertikal minus Etikettenhöhe). Leere Felder folgen diesem Wert.';
        for(const input of container.querySelectorAll('input')){
            input.placeholder=pretty;
        }
    }
    function readLayout() {
        const d={};
        for (const key of keys) {
            const field=$('f_'+key);
            if (field.value.trim()==='' || !Number.isFinite(Number(field.value)) || Number(field.value)<Number(field.min) || Number(field.value)>Number(field.max)) throw new Error('Bitte gültige Layoutwerte eingeben.');
            d[key]=Number(field.value);
            if((key==='cols'||key==='rows')&&!Number.isInteger(d[key])) throw new Error('Spalten und Zeilen müssen ganzzahlig sein.');
        }
        d.row_gaps=Array.from({length:d.rows-1},(_,i)=>{
            const field=$('f_row_gap_'+i);
            if(!field||field.validity.badInput)throw new Error('Bitte gültige Zeilenabstände eingeben.');
            const raw=field.value.trim();
            if(raw==='')return null;
            const n=Number(raw);
            if(!Number.isFinite(n)||n<0||n>297)throw new Error('Abstand Zeile '+(i+1)+'–'+(i+2)+': 0–297 mm eingeben.');
            return n;
        });
        return d;
    }
    function snapshot() { return {layout:readLayout(), name}; }
    function fillLayout(d, newName) {
        name=newName || 'Individuelles Layout';
        for(const key of keys) $('f_'+key).value=d[key];
        $('layoutname').textContent=name;
        syncRowGapInputs(d); draw(); scheduleSave();
    }
    function scheduleSave() {
        pending=true;
        const rev=++revision;
        clearTimeout(timer);
        writeState('Speichere Änderungen …');
        timer=setTimeout(()=>{
            let data;
            try { data=snapshot(); } catch (e) { writeState(e.message,true); return; }
            tail=tail.catch(()=>{}).then(async()=>{
                try { await api('save',data); if(revision===rev) {pending=false;writeState('Layout automatisch gespeichert.');} }
                catch(e) {if(revision===rev) writeState('Nicht gespeichert: '+e.message,true);}
            });
        },350);
    }
    function draw() {
        let d;
        try { d=readLayout(); } catch (_) { preview.render(null); $('capacity').textContent='–'; $('range').textContent='–'; return; }
        const total=d.rows*d.cols;
        preview.render(d);
        $('capacity').textContent=total<=200?total+' Etiketten / Bogen':'Max. 200 Etiketten';
        const s=$('start').value,n=Number($('count').value);
        const ok=/^[0-9]{1,6}$/.test(s)&&Number.isInteger(n)&&n>=1&&n<=1000&&Number(s)+n-1<=999999&&total>0&&total<=200;
        $('range').textContent=ok?String(Number(s)).padStart(6,'0')+' – '+String(Number(s)+n-1).padStart(6,'0')+' · '+Math.ceil(n/total)+' A4-Bogen':'Bitte Nummernbereich prüfen';
    }
    function presetOptions() {
        $('preset').innerHTML='<option value="">Layout laden …</option>'+Object.entries(builtins).map(([k,p])=>'<option value="b:'+esc(k)+'">'+esc(p.name)+'</option>').join('')+presets.map(p=>'<option value="p:'+p.id+'">★ '+esc(p.name)+'</option>').join('');
    }
    function formatDate(s) { if(!s)return '–'; const date=new Date(s); return isNaN(date)?'–':date.toLocaleString('de-DE',{dateStyle:'short',timeStyle:'short'}); }
    function renderHistory(data, append=false) {
        const body=$('historyrows');
        if(!append) body.innerHTML='';
        if(!data.jobs.length&&!append) body.innerHTML='<tr><td colspan="5" class="muted">Noch keine Druckaufträge.</td></tr>';
        body.insertAdjacentHTML('beforeend',data.jobs.map(j=>`<tr><td><strong class="mono">${esc(j.start)} – ${esc(j.end)}</strong><small>${j.count} Etiketten · ${j.pages} Bogen</small></td><td>${esc(j.name)}</td><td>${esc(formatDate(j.date))}<small>${esc(j.user)}</small></td><td>${j.reprints}×${j.last_reprint?`<small>${esc(formatDate(j.last_reprint))} · ${esc(j.last_reprint_user)}</small>`:''}</td><td><button class="reprint" data-job="${j.id}">Wieder drucken</button></td></tr>`).join(''));
        older=data.more; $('older').hidden=!older;
    }
    function showPDF(data, popup) {
        const bytes=Uint8Array.from(atob(data.pdf), c=>c.charCodeAt(0));
        const url=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'}));
        if(lastUrl) {const previous=lastUrl;setTimeout(()=>URL.revokeObjectURL(previous),60000);}
        lastUrl=url;
        const a=$('pdf'); a.href=url; a.textContent='PDF öffnen'; a.hidden=false;
        $('download').href=url; $('download').download=data.filename; $('download').hidden=false;
        if(popup&&!popup.closed) { try { popup.location.replace(url); } catch (_) { popup.close(); } }
    }
    async function exclusive(action, fn, pdf=false) {
        if(busy)return;
        busy=true;
        let win=null;
        if(pdf) { win=window.open('about:blank','_blank'); if(win) {try {win.opener=null; win.document.title='PDF wird erstellt …'; win.document.body.textContent='PDF wird erstellt …';} catch(_){} } }
        for(const el of root.querySelectorAll('button, input, select')) el.disabled=true;
        notice(action+' …');
        try {
            clearTimeout(timer);
            await tail.catch(()=>{});
            const data=await fn();
            if(pdf) showPDF(data, win);
            notice(pdf?'PDF bereit. Im PDF-Druckdialog A4, Hochformat und „Tatsächliche Größe / 100 %“ wählen.':action+' abgeschlossen.');
        } catch(e) {
            if(win&&!win.closed) win.close();
            notice(e.message,true);
        } finally {
            busy=false; for(const el of root.querySelectorAll('button, input, select')) el.disabled=false;
            if(pending) scheduleSave();
        }
    }
    function mount(data) {
        builtins=data.builtins; presets=data.presets; name=data.name||'Individuelles Layout';
        const gapSection=`<fieldset id="row-gap-section"><legend>Individuelle Zeilenabstände</legend>
          <p class="muted row-gap-explanation">Abstand von der Unterkante einer Zeile zur Oberkante der nächsten. Jeden Zwischenraum einzeln in Millimetern einstellen.</p>
          <small id="row-gap-standard"></small><div class="fields" id="row-gap-fields"></div>
          <button type="button" class="row-gap-reset" id="row-gap-reset">Alle auf Standard zurücksetzen</button></fieldset>`;
        root.innerHTML=`
        <div class="pagehead"><div><h1>Barcode-Druck</h1><p class="muted">${esc(data.company)} · A4 · Code 128 · sechs Ziffern</p></div><a href="/gl-inventar">Inventar</a></div>
        <div class="columns"><div class="leftcol">
          <section><h2>1. Etikettenbogen einstellen</h2>
          <label for="preset">Vorlage / gespeichertes Preset</label><select id="preset"></select>
          <div class="layoutstatus"><strong id="layoutname">${esc(name)}</strong><small id="saved">Persönliches Layout geladen.</small></div>
          ${groups.map(([title,fields])=>`<fieldset><legend>${title}</legend><div class="fields">${fields.map(([key,label,min,max,step])=>`<label class="field dim-field" data-dim="${key}">${label}<input type="number" id="f_${key}" value="${esc(data.layout[key])}" min="${min}" max="${max}" step="${step||0.01}" required inputmode="decimal"></label>`).join('')}</div></fieldset>${title==='Bogen & Raster'?gapSection:''}`).join('')}
          <p class="muted">Rasterabstand = Abstand zwischen zwei Etikettenanfängen. Alle Maße in mm. Positive Korrektur verschiebt nur den Druck nach rechts bzw. unten.</p>
          <div class="actionrow"><button id="test">Testdruck mit Rahmen</button></div>
          <p class="muted">Test immer auf Normalpapier drucken und mit dem Etikettenbogen vergleichen. Startmaße bei Bedarf korrigieren. Testdruck verbraucht keine Nummern.</p>
          <div class="presetrow"><label for="presetname">Kalibrierung als Preset speichern<input id="presetname" maxlength="120" placeholder="z. B. Lager · Laserdrucker 1"></label><button id="savepreset">Preset speichern</button></div>
          </section>
          <section><h2>2. Nummern und Druck</h2>
            <div class="fields two"><label class="field">Startnummer<input id="start" type="text" inputmode="numeric" maxlength="6" pattern="[0-9]{1,6}" value="${esc(data.next)}"></label><label class="field">Anzahl Etiketten<input id="count" type="number" min="1" max="1000" step="1" value="${data.layout.cols*data.layout.rows}"></label></div>
            <div class="actionrow"><button id="full">Ganzer Bogen</button><button id="next">Nächste Seriennummer vorschlagen</button></div>
            <p id="range" class="range"></p>
            <button id="print" class="primary">Druck-PDF erzeugen</button>
            <p class="muted">Neue Nummern werden als Druckauftrag gespeichert. Für dieselben Nummern bitte „Wieder drucken“ verwenden. Es werden dabei keine Inventarobjekte angelegt.</p>
          </section>
        </div><aside>
          <section class="preview"><div class="preview-head"><h2>Bogenvorschau</h2><small id="capacity"></small></div>
          <div class="dim-status"><p id="dim-hint"></p><button id="dim-clear" type="button" hidden aria-label="Auswahl aufheben">×</button></div>
          <svg id="sheet" viewBox="-16 -16 232 319" role="img" aria-label="A4 Etikettenraster mit anwählbaren Maßlinien"></svg>
          <div id="sheet-dimensions" class="dim-chips" aria-label="Maße des Bogens"></div>
          <div id="row-gap-dimensions" class="dim-chips row-gap-chips" aria-label="Individuelle Zeilenabstände" hidden></div>
          <h3 class="detail-title">Detail · erstes Etikett</h3>
          <svg id="sheet-detail" viewBox="0 0 330 195" role="img" aria-label="Vergrößertes Druckfeld mit Maßlinien"></svg>
          <div id="detail-dimensions" class="dim-chips" aria-label="Maße des Druckfelds"></div>
          <div class="legend"><span><i></i> Etikett</span><span><i class="green"></i> Druckfeld</span><span><i class="dashed"></i> Sollposition</span></div>
          <small>Schematische Vorschau; maßhaltiges PDF im Testdruck. Maßschaltflächen sind auch bei überlappenden Kanten und 0 mm eindeutig anwählbar.</small></section>
          <section><h2>PDF-Ausgabe</h2><p>Im Druckdialog:</p><ul><li>A4, Hochformat</li><li>100 % / tatsächliche Größe</li><li>Keine Anpassung an Seitenränder</li></ul><p class="muted">Der Browser meldet nicht, ob der Drucker tatsächlich gedruckt hat. Die Historie dokumentiert erzeugte PDFs.</p><div class="actionrow"><a id="pdf" class="button" target="_blank" rel="noopener" hidden>PDF öffnen</a><a id="download" class="button" hidden>PDF herunterladen</a></div><div id="notice" role="status" aria-live="polite"></div></section>
        </aside></div>
        <section><div class="historyhead"><h2>3. Druckhistorie</h2><button id="refresh">Aktualisieren</button></div><p class="muted">Druckaufträge dieser Firma. Wiederholungen verwenden das gespeicherte Original-PDF – unabhängig von der aktuellen Kalibrierung.</p><div class="tablewrap"><table><thead><tr><th>Nummern</th><th>Layout</th><th>Erzeugt am</th><th>Wiederholungen</th><th></th></tr></thead><tbody id="historyrows"></tbody></table></div><button id="older" hidden>Weitere Aufträge anzeigen</button></section>`;
        preview=window.GLLabelPreview.mount(root);
        syncRowGapInputs(data.layout);
        presetOptions(); draw(); renderHistory(data.history);
        for(const key of keys) $('f_'+key).addEventListener('input',()=>{
            if(['rows','pitch_y','label_h'].includes(key))syncRowGapInputs();
            draw();scheduleSave();
        });
        $('row-gap-fields').addEventListener('input',()=>{draw();scheduleSave();});
        $('row-gap-reset').addEventListener('click',()=>{
            for(const input of $('row-gap-fields').querySelectorAll('input'))input.value='';
            draw();scheduleSave();
        });
        $('preset').addEventListener('change',()=>{
            const [type,id]=$('preset').value.split(':'); const p=type==='b'?builtins[id]:presets.find(p=>String(p.id)===id);
            if(p) {fillLayout(p.layout,p.name);$('count').value=p.layout.cols*p.layout.rows;draw();} $('preset').value='';
        });
        $('start').addEventListener('input',draw); $('start').addEventListener('blur',()=>{if(/^[0-9]{1,6}$/.test($('start').value)) $('start').value=$('start').value.padStart(6,'0'); draw();});
        $('count').addEventListener('input',draw);
        $('full').onclick=()=>{try{const d=readLayout();$('count').value=d.rows*d.cols;draw();}catch(e){notice(e.message,true);}};
        $('next').onclick=()=>exclusive('Nummer laden',async()=>{const d=await api('init');$('start').value=d.next;draw();});
        $('savepreset').onclick=()=>exclusive('Preset speichern',async()=>{
            const nextName=$('presetname').value.trim();if(!nextName)throw new Error('Bitte Preset-Namen eingeben.');
            if(presets.some(p=>p.name===nextName)&&!confirm('Dieses Preset überschreiben?'))throw new Error('Speichern abgebrochen.');
            const p=await api('preset',{...snapshot(),preset:nextName});
            presets=presets.filter(x=>x.id!==p.id).concat(p).sort((a,b)=>a.name.localeCompare(b.name));presetOptions();
            name=p.name;$('layoutname').textContent=name;$('presetname').value='';pending=false;writeState('Preset und Layout gespeichert.');
        });
        $('test').onclick=()=>exclusive('Test-PDF erstellen',async()=>{const d=await api('test',snapshot());pending=false;writeState('Layout gespeichert.');return d;},true);
        $('print').onclick=()=>{
            if(!/^[0-9]{1,6}$/.test($('start').value)||!$('count').checkValidity()||!$('count').value||Number($('start').value)+Number($('count').value)-1>999999){notice('Bitte gültige Startnummer und Anzahl eingeben.',true);return;}
            exclusive('Druck-PDF erstellen',async()=>{
                const d=await api('print',{...snapshot(),start:$('start').value,count:$('count').value});
                pending=false;writeState('Layout gespeichert.');$('start').value=d.next;draw();renderHistory(d.history);return d;
            },true);
        };
        $('historyrows').onclick=e=>{
            const button=e.target.closest('button[data-job]'); if(!button)return;
            exclusive('Original-PDF laden',async()=>{const d=await api('reprint',{id:button.dataset.job});try{renderHistory(await api('history'));}catch(_){}return d;},true);
        };
        $('refresh').onclick=()=>exclusive('Historie aktualisieren',async()=>renderHistory(await api('history')));
        $('older').onclick=()=>exclusive('Historie laden',async()=>{if(older)renderHistory(await api('history',{before:older}),true);});
        window.addEventListener('beforeunload',event=>{if(pending){event.preventDefault();event.returnValue='';}});
    }
    api('init').then(mount).catch(e=>{root.textContent=e.message;});
})();
