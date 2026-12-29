(() => {
'use strict';
const $=id=>document.getElementById(id), map=$('map'), tiles=$('tiles'), overlay=$('cells');
let z=10, center=[48.08,11.13], cells=[], drag=null, pending=false, req=0;
const maxLat=85.05112878;
function project(lat,lon,level){const n=256*2**level,r=Math.max(-maxLat,Math.min(maxLat,lat))*Math.PI/180;return [(lon+180)/360*n,(1-Math.asinh(Math.tan(r))/Math.PI)/2*n];}
function unproject(x,y,level){const n=256*2**level;return [Math.atan(Math.sinh(Math.PI*(1-2*y/n)))*180/Math.PI,x/n*360-180];}
function draw(){const w=map.clientWidth,h=map.clientHeight,[cx,cy]=project(...center,z), left=cx-w/2,top=cy-h/2, n=2**z;const wanted=new Set();for(let x=Math.floor(left/256);x<=Math.floor((left+w)/256);x++){for(let y=Math.max(0,Math.floor(top/256));y<=Math.min(n-1,Math.floor((top+h)/256));y++){let key=`${z}/${x}/${y}`;wanted.add(key);let im=tiles.querySelector(`[data-key="${key}"]`);if(!im){im=document.createElement('img');im.alt='';im.draggable=false;im.dataset.key=key;im.src=`https://tile.openstreetmap.org/${z}/${((x%n)+n)%n}/${y}.png`;tiles.append(im);}im.style.left=`${x*256-left}px`;im.style.top=`${y*256-top}px`;}}for(const im of [...tiles.children])if(!wanted.has(im.dataset.key))im.remove();overlay.replaceChildren();const peak=Math.max(1,...cells.map(c=>c.count));for(const c of cells){
 const [x,y]=project(c.lat,c.lon,z);let px=x-left;const world=256*n;px+=Math.round((w/2-px)/world)*world;const py=y-top;
 const metersPerPx=156543.03392*Math.max(.01,Math.cos(c.lat*Math.PI/180))/2**z;
 const radiusKm=c.accuracy_km||c.step*55.6;
 const mode=$('mode').value, kind=$('kind').value;
 // A heat spot is schematic, not an address or observed route. IP radius uses provider uncertainty where available.
 const size=Math.max(24,Math.min(2*Math.hypot(w,h),2*radiusKm*1000/metersPerPx));
 if(px+size<0||px-size>w||py+size<0||py-size>h)continue;
 const tooltip = c.label ? `${c.count} · ${c.label}` : String(c.count);
 const bubble=(diam,cls)=>{let d=document.createElement('div');d.className='bubble '+cls;d.title=tooltip;Object.assign(d.style,{left:`${px}px`,top:`${py}px`,width:`${diam}px`,height:`${diam}px`});overlay.append(d);return d;};
 if(mode==='heat'){let d=bubble(size,'heat');d.style.setProperty('--strength',String(.35+.55*Math.sqrt(c.count/peak)));}
 else {if(kind!=='buyer')bubble(size,'uncertainty');bubble(Math.min(54,24+Math.sqrt(c.count)*3),'groups');}
 let label=document.createElement('div');label.className='bubble-label count-only';Object.assign(label.style,{left:`${px}px`,top:`${py}px`});label.textContent=String(c.count);label.title=tooltip;overlay.append(label);
 }}
function schedule(){if(!pending){pending=true;requestAnimationFrame(()=>{pending=false;draw();});}}
function view(lat,lon,zoom){center=[lat,lon];z=Math.max(1,Math.min(14,zoom));schedule();}
function zoom(d){view(...center,z+d);}
$('plus').onclick=()=>zoom(1);$('minus').onclick=()=>zoom(-1);$('home').onclick=()=>view(48.08,11.13,10);$('world').onclick=()=>view(20,0,2);map.addEventListener('wheel',e=>{e.preventDefault();zoom(e.deltaY<0?1:-1);},{passive:false});map.addEventListener('pointerdown',e=>{if(e.target.closest('#zoom,#attribution'))return;map.setPointerCapture(e.pointerId);drag={id:e.pointerId,x:e.clientX,y:e.clientY,point:project(...center,z)};});map.addEventListener('pointermove',e=>{if(!drag||drag.id!==e.pointerId)return;let [lat,lon]=unproject(drag.point[0]+drag.x-e.clientX,drag.point[1]+drag.y-e.clientY,z);center=[Math.max(-maxLat,Math.min(maxLat,lat)),((lon+180)%360+360)%360-180];schedule();});for(const name of ['pointerup','pointercancel','lostpointercapture'])map.addEventListener(name,()=>drag=null);
function fit(){if(!cells.length){if($('kind').value!=='travel')view(20,0,2);else view(48.08,11.13,10);return;}let minLat=Math.min(...cells.map(c=>c.lat-c.step/2)),maxLat2=Math.max(...cells.map(c=>c.lat+c.step/2)),minLon=Math.min(...cells.map(c=>c.lon-c.step/2)),maxLon=Math.max(...cells.map(c=>c.lon+c.step/2));let lat=(minLat+maxLat2)/2,lon=(minLon+maxLon)/2,level=1;for(let i=14;i>=1;i--){let a=project(maxLat2,minLon,i),b=project(minLat,maxLon,i);if(b[0]-a[0]<map.clientWidth*.8&&b[1]-a[1]<map.clientHeight*.8){level=i;break;}}view(lat,lon,level);}
$('fit').onclick=fit;
const notes={origin:'Freiwillige IP-Regionen, Meldungstage statt eindeutiger Gäste. Neue Meldungen: 0,1°-Raster; historische Meldungen: 0,5°. IP-Ortung bleibt ungenau.',buyer:'Bestätigte kostenpflichtige Odoo-Tickets nach Rechnungs-PLZ. Heatmap: geschätzte eindeutige Käufer (Name ODER E-Mail), nicht Ticketzahl.',travel:'Freiwillige ungefähre Standortmeldungen der letzten zehn Minuten. Keine Verknüpfung zu Ticketinhabern.'};
async function load(fitAfter=false){
 let seq=++req,kind=$('kind').value;
 $('attendance').textContent='';$('detail').textContent='';$('explanation').textContent='Testversion – Mindestgruppengröße: 1. '+notes[kind];
 $('eventLabel').hidden=kind==='origin';$('daysLabel').hidden=kind==='travel';$('yearOption').disabled=kind!=='buyer';$('allOption').disabled=kind!=='buyer';$('channelLabel').hidden=kind!=='buyer';if(kind!=='buyer'&&['365','all'].includes($('days').value))$('days').value='30';
 $('countLabel').textContent=kind==='buyer'?'Käufer / Tickets (Web / App)':'Meldungen';$('extraLabel').textContent=kind==='buyer'?'Luftlinie nach Stegen':'Genauigkeit';
 $('legend').textContent=kind==='buyer'?'PLZ-Mittelpunkte, keine einzelnen Käuferpositionen. Entfernungen sind ungefähre Luftlinien.':kind==='origin'?'IP-Schätzungen: Kreisgröße orientiert sich am GeoIP-Radius, sofern verfügbar; sonst am Raster, nicht an der Ortungsgenauigkeit.':'Anreise-Raster: ca. 3 × 4,5 km bei Stegen. Kein Nachweis eines Staus oder fehlender Ticketinhaber.';
 try{
  const p=new URLSearchParams({kind,event_id:$('event').value,days:$('days').value,channels:['web','app'].filter(k=>$(k).checked).join(',')});
  const r=await fetch('/groundlift/app/location-map/data?'+p,{credentials:'same-origin',cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);const j=await r.json();if(seq!==req)return;
  if(kind!=='origin'){
   const old=$('event').value,events=j.events||[]; $('event').replaceChildren(new Option(kind==='buyer'?'Alle Veranstaltungen':'Bitte auswählen',''),...events.map(e=>new Option(e.title,String(e.id))));
   if(events.some(e=>String(e.id)===old))$('event').value=old;
   else if(kind==='travel'&&events.length===1){$('event').value=String(events[0].id);return load(fitAfter);}
   else if(old&&kind==='buyer')return load(fitAfter);
  }
  cells=j.cells||[];
  if(j.attendance)$('attendance').textContent=`Odoo-Registrierungen: ${j.attendance.done} eingecheckt · ${j.attendance.open} noch nicht eingecheckt (keine Verknüpfung mit Standortmeldungen).`;
  $('rows').replaceChildren();
  for(const c of cells){const tr=document.createElement('tr');const desc=c.label||`${c.lat.toFixed(2)} / ${c.lon.toFixed(2)}`;const count=kind==='buyer'?`${c.buyers} / ${c.tickets} (${c.web_tickets} / ${c.app_tickets})`:String(c.count);const extra=kind==='buyer'?`ca. ${c.distance_km} km`:kind==='origin'?(c.accuracy_km?`GeoIP-Radius ca. ${c.accuracy_km} km`:`Radius unbekannt · Raster ${c.step}°`):'Ungefähres Raster';for(const val of [desc,count,extra]){const td=document.createElement('td');td.textContent=val;tr.append(td);}$('rows').append(tr);}
  const total=cells.reduce((sum,c)=>sum+c.count,0);
  $('status').textContent=!j.enabled?'Auswertung deaktiviert.':cells.length?`${cells.length} sichtbare Gruppen · ${total} ${kind==='buyer'?'eindeutige Käufer':'Meldungen'} in diesen Gruppen`:`Keine sichtbaren Gruppen im gewählten Zeitraum (Mindestgröße: ${j.minimum??1}).`;
  if(j.message)$('detail').textContent=j.message;
  if(kind==='buyer'&&j.diagnostics){const d=j.diagnostics; const refs=Object.entries(d.reference_countries||{}).map(([k,v])=>`${k}: ${v}`).join(', ')||'keine'; $('detail').textContent+=` · Diagnose: ${d.sale_lines} bestätigte Ticketpositionen insgesamt; ${d.selected_tickets??'nicht ausgewertet'} Tickets in Auswahl; PLZ-Referenz: ${refs}; ${d.missing_zip} ohne PLZ; ${d.unknown_zip} ohne Referenztreffer; ${d.inferred_de} mit angenommener DE-Zuordnung (Land fehlt); ${d.without_registration} ohne Registrierung; ${d.without_buyer} ohne Käufer.`;}
  if(kind==='buyer'&&total){const mean=Math.round(cells.reduce((sum,c)=>sum+c.count*c.distance_km,0)/total);$('detail').textContent+=' · Käufergewichtete mittlere Luftlinie der sichtbaren Gruppen: ca. '+mean+' km.';}
  if(fitAfter)view(48.08,11.13,10);else schedule();
 }catch(e){if(seq===req){cells=[];$('rows').replaceChildren();$('status').textContent='Daten konnten nicht geladen werden. '+(e.message||'')+' Bitte Odoo.sh-Log prüfen.';schedule();}}
}
$('kind').onchange=()=>{cells=[];$('event').replaceChildren(new Option('Bitte auswählen',''));$('days').value=$('kind').value==='buyer'?'all':'30';schedule();load(true);};$('event').onchange=()=>load(true);$('days').onchange=()=>load(true);$('mode').onchange=schedule;$('web').onchange=$('app').onchange=()=>load(false);$('refresh').onclick=()=>load(false);new ResizeObserver(schedule).observe(map);load(true);setInterval(()=>{if(!document.hidden&&$('kind').value==='travel')load(false);},30000);
})();
