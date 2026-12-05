(() => {
 'use strict';
 const root=document.getElementById('gl-consume'); if(!root)return;
 const $=id=>document.getElementById(id);
 const positiveId=value=>{const n=Number(value);return Number.isSafeInteger(n)&&n>0?n:0;};
 const mode=root.dataset.mode, eventId=mode==='event'?positiveId(root.dataset.event):0, posFromUrl=positiveId(root.dataset.pos);
 let config=0,pos=posFromUrl,products=[],categories=[],event=null,category=0,currency='EUR',busy=false,toastTimer, pending=null;
 const money=v=>new Intl.NumberFormat('de-DE',{style:'currency',currency}).format(v||0);
 const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
 const button=(text,action,cls)=>{const b=node('button',text,cls);b.type='button';b.addEventListener('click',action);return b;};
 const status=(msg,err=false)=>{$('status').textContent=msg;$('status').classList.toggle('error',err);};
 const nonce=()=>crypto.randomUUID();
 const storageKey='gl-consume-pending:'+mode+':'+eventId;
 function savePending(){try{if(pending)sessionStorage.setItem(storageKey,JSON.stringify(pending));else sessionStorage.removeItem(storageKey);}catch(e){}}
 async function api(op,args={}) {
  const body=new URLSearchParams({op,csrf_token:root.dataset.csrf,...args});
  const r=await fetch('/gl-consume/api',{method:'POST',credentials:'same-origin',body,cache:'no-store'});
  if(!r.ok)throw new Error('Verbindung / Anmeldung prüfen ('+r.status+').');
  const data=await r.json();if(!data.ok){const err=new Error(data.error||'Buchung fehlgeschlagen.');err.definitive=true;throw err;}return data;
 }
 function notice(msg){clearTimeout(toastTimer);$('toast').textContent=msg;$('toast').hidden=false;toastTimer=setTimeout(()=>$('toast').hidden=true,3000);}
 function render(){
  const filter=$('search').value.toLocaleLowerCase('de-DE');
  $('categories').replaceChildren(button('Alle',()=>{category=0;render();},category===0?'selected':''));
  for(const c of categories){const b=button(c.name,()=>{category=c.id;render();},category===c.id?'selected':'');b.style.background=['#d9ece9','#f7d8c8','#b9e8c1','#ffd2d4','#c4dcfa','#fce39c','#d8c6e8'][Math.abs(Number(c.color)||c.id)%7];$('categories').append(b);}
  $('products').replaceChildren();
  if(!event||event.state==='open')for(const p of products.filter(p=>(!category||p.cats.includes(category))&&p.name.toLocaleLowerCase('de-DE').includes(filter))){
   const b=button('',()=>change(p.id,1),'product'); b.disabled=busy||!!pending;
   b.append(node('span',p.name)); if(mode==='event'){b.append(node('strong',money(event.mode==='net'?(event.lines.find(l=>l.id===p.id)?.net??p.net):(event.lines.find(l=>l.id===p.id)?.gross??p.gross)))); const q=event.lines.find(l=>l.id===p.id)?.qty;if(q)b.append(node('small',String(q),'count'));}
   $('products').append(b);
  }
  if(mode==='event'&&event){
   $('event-title').textContent=event.name;
   $('lines').replaceChildren();
   for(const l of event.lines){const row=node('div',undefined,'line');row.append(node('b',String(l.qty)),node('span',l.name),node('strong',money(l.qty*(event.mode==='net'?l.net:l.gross))));if(event.state==='open'){
     const minus=button('−',()=>change(l.id,-1),'minus'),plus=button('+',()=>change(l.id,1),'plus'),remove=button('×',()=>{if(confirm('Position '+l.name+' entfernen?'))change(l.id,-l.qty);},'remove');remove.title='Position entfernen';minus.disabled=plus.disabled=remove.disabled=busy||!!pending;row.append(minus,plus,remove);
   }$('lines').append(row);}
   $('totals').replaceChildren(node('p','Netto: '+money(event.net)),node('p','Brutto: '+money(event.gross)));
   if(event.mode==='flat')$('totals').append(node('p','Vereinbarte Pauschale: '+money(event.flat)),node('p','Nur interne Auswertung – keine Rechnungsposition'));
   if(event.state==='closed')$('totals').append(node('p','Abgeschlossen · Wareneinsatz: '+money(event.cost)));
   $('finish').hidden=event.state!=='open'||!event.can_close;$('finish').disabled=busy||!!pending||!event.lines.length;
  }
  $('config').disabled=busy||!!pending||mode==='event';
 }
 async function catalog(){const d=await api('catalog',mode==='event'?{event:eventId}:{config});products=d.products;categories=d.categories;event=d.event;pos=d.pos;render();}
 async function change(product,delta){if(busy||pending)return;pending={op:mode==='internal'?'take':'tap',args:mode==='internal'?{config,product,token:nonce()}:{event:eventId,product,delta,token:nonce()}};savePending();await commit();}
 async function commit(){
  if(busy||!pending)return;busy=true;render();status('Buchung läuft …');
  const current=pending;
  try{const d=await api(current.op,current.args);pending=null;savePending();if(d.event)event=d.event;if(d.message)notice(d.message);status('');}
  catch(e){if(e.definitive){pending=null;savePending();status(e.message,true);}else{status('Buchungsstatus unklar. Bitte dieselbe Buchung erneut prüfen, nicht erneut erfassen.',true);const retry=button('Buchung erneut prüfen',commit);$('status').append(' ',retry);}}
  finally{busy=false;render();}
 }
 $('search').addEventListener('input',render);
 $('config').addEventListener('change',async()=>{if(busy||pending)return;config=positiveId($('config').value);category=0;busy=true;render();try{await catalog();status('');}catch(e){status(e.message,true);products=[];}finally{busy=false;render();}});
 $('finish').addEventListener('click',async()=>{if(busy||pending||!event||!confirm('Veranstaltung verbindlich abschließen und Lagerabgang buchen?'))return;busy=true;render();try{const d=await api('finish',{event:eventId});event=d.event;status('Abgeschlossen. Rechnungsübernahme im Projekt möglich.');}catch(e){status(e.message,true);}finally{busy=false;render();}});
 $('cash').addEventListener('click',()=>{if(pending||busy){status('Bitte Buchung zuerst abschließen.',true);return;}try{if(window.opener&&!window.opener.closed&&window.opener.location.origin===location.origin&&/^\/pos\/ui\//.test(window.opener.location.pathname)){window.opener.focus();window.close();return;}}catch(e){}const target=posFromUrl||pos;if(target)location.assign('/pos/ui/'+target);else status('Bitte zuerst eine Kassenkonfiguration auswählen.',true);});
 addEventListener('beforeunload',e=>{if(pending||busy){e.preventDefault();e.returnValue='';}});
 // Status only: no re-render on every poll unless the actual quantities/state changed.
 setInterval(async()=>{if(mode!=='event'||busy||pending||!event||event.state!=='open'||document.hidden)return;try{const snapshot=event;const d=await api('status',{event:eventId});if(!busy&&!pending&&event===snapshot&&JSON.stringify(d.event)!==JSON.stringify(event)){event=d.event;render();}}catch(e){status('Synchronisation: '+e.message,true);}},4000);
 async function start(){try{if(mode==='event'&&!eventId)throw new Error('Strichliste fehlt. Bitte über die Veranstaltungsübersicht öffnen.');const d=await api('init');currency=d.currency;const selected=d.configs.find(c=>c.pos===posFromUrl)||d.configs[0];pos=selected?.pos||posFromUrl;config=selected?.id||0;
  if(mode==='choose'){$('choose').hidden=false;$('choose').append(node('h1','Digitale Strichlisten'),node('p','Im Projekt aktivierte Veranstaltungen'));for(const e of d.events){const a=node('a',e.name+' · '+(e.state==='open'?'Laufend':'Abgeschlossen'),'event-card');a.href='/gl-consume/event/'+e.id+(posFromUrl?'?pos_id='+posFromUrl:'');$('choose').append(a);}if(!d.events.length)$('choose').append(node('p','Noch keine aktive Strichliste. Im Odoo-Projekt eine Strichliste einrichten.'));return;}
  if(!config&&mode==='internal'){status('Noch keine Kassenkonfiguration eingerichtet.',true);return;}
  for(const c of d.configs){const o=node('option',c.name);o.value=c.id;$('config').append(o);}
  $('config').value=String(config);$('work').hidden=false;root.classList.toggle('internal',mode==='internal');await catalog();if(event){config=event.config;$('config').value=String(config);}status('');try{const saved=sessionStorage.getItem(storageKey);if(saved){pending=JSON.parse(saved);await commit();}}catch(e){status('Vorherige Buchung konnte nicht geprüft werden.',true);}
 }catch(e){status(e.message,true);}}
 start();
})();
