(() => {
  'use strict';
  if(location.pathname.replace(/\/$/,'')!=='/pos_preparation_display/web')return;
  const revision = document.currentScript && document.currentScript.src
    ? new URLSearchParams(document.currentScript.src.split('?')[1]||'').get('v') : '19.0.1.7.4';
  const root='/groundlift/app/visit/kitchen';
  const storageKey='gl_preorder_bar_'+(new URLSearchParams(location.search).get('display_id')||'default');
  function stored(){try{return localStorage.getItem(storageKey)||'';}catch(_){return '';}}
  function store(value){try{if(value)localStorage.setItem(storageKey,value);else localStorage.removeItem(storageKey);}catch(_){}}
  function start() {
    if(!document.body||document.getElementById('gl-preorder-shortcut'))return;
    const button=document.createElement('button');button.id='gl-preorder-shortcut';button.type='button';button.textContent='App-Vorbestellungen';button.setAttribute('aria-expanded','false');
    const panel=document.createElement('section');panel.id='gl-preorder-panel';panel.hidden=true;panel.setAttribute('aria-label','App-Vorbestellungen');
    const header=document.createElement('div');header.className='gl-preorder-header';
    const select=document.createElement('select');select.setAttribute('aria-label','Ausgabestelle wählen');
    const empty=document.createElement('option');empty.value='';empty.textContent='Ausgabestelle wählen';select.appendChild(empty);
    const direct=document.createElement('a');direct.href=root;direct.target='_blank';direct.rel='noopener';direct.textContent='Ganzes Display';
    const close=document.createElement('button');close.type='button';close.textContent='Schließen';
    const hint=document.createElement('p');hint.className='gl-preorder-hint';hint.textContent='Bitte Ausgabestelle auswählen.';
    const frame=document.createElement('iframe');frame.title='App-Vorbestellungen zur Zubereitung';frame.hidden=true;
    [select,direct,close].forEach(n=>header.appendChild(n));[header,hint,frame].forEach(n=>panel.appendChild(n));[button,panel].forEach(n=>document.body.appendChild(n));
    let selected=stored(),bars=[],lastIds=new Set(),busy=false,selectionRevision=0,loaded=false,timer=null,updating=false;
    const url=embedded=>root+'?bar_id='+encodeURIComponent(selected)+(embedded?'&embedded=1':'');
    function syncFrame(){
      const show=!panel.hidden&&!!selected;
      hint.hidden=!!selected;frame.hidden=!show;direct.href=selected?url(false):root;
      if(show&&frame.getAttribute('src')!==url(true))frame.setAttribute('src',url(true));
      if(!show)frame.removeAttribute('src');
    }
    function visible(v){panel.hidden=!v;button.setAttribute('aria-expanded',String(v));syncFrame();}
    function setBar(value){
      if(selected===value)return;
      selected=value;selectionRevision++;lastIds=new Set();store(value);syncFrame();
      button.textContent=value?'App-Vorbestellungen …':'App-Vorbestellungen · Bar wählen';
      button.classList.remove('gl-preorder-active');
    }
    select.onchange=()=>{setBar(select.value);refresh();};
    button.onclick=()=>visible(panel.hidden);close.onclick=()=>visible(false);
    async function read(url){
      const response=await fetch(url,{credentials:'same-origin',cache:'no-store',redirect:'error'});
      if(!response.ok)throw Error('HTTP');
      return response.json();
    }
    function applyUpdate(next){
      if(typeof next!=='string'||!/^19\.0\.\d+\.\d+\.\d+$/.test(next)||next===revision)return false;
      const css=document.getElementById('gl-preorder-css');
      const href='/gl_app_manager/static/src/preorder_display.css?v='+encodeURIComponent(next);
      if(css&&css.getAttribute('href')!==href)css.setAttribute('href',href);
      // Do not tear down the kitchen iframe during a staff action. CSS can
      // update now; JS is swapped when the panel is closed. Native POS is untouched.
      if(!panel.hidden||updating)return false;
      updating=true;clearInterval(timer);
      button.remove();panel.remove();
      const previous=document.getElementById('gl-preorder-js');
      if(previous)previous.remove();
      const script=document.createElement('script');
      script.id='gl-preorder-js';script.src='/gl_app_manager/static/src/preorder_display.js?v='+encodeURIComponent(next);
      script.onerror=()=>{script.remove();start();};
      document.head.appendChild(script);
      return true;
    }
    async function refresh(){
      if(busy||document.hidden)return;busy=true;
      try{
        const data=await read(root+'/bars');
        if(applyUpdate(data.revision))return;
        if(!Array.isArray(data.bars))throw Error('JSON');
        const next=data.bars.filter(b=>Number.isSafeInteger(b.id)&&b.id>0&&typeof b.name==='string');
        const signature=JSON.stringify(next);
        if(!loaded||signature!==JSON.stringify(bars)){
          bars=next;
          select.textContent='';select.appendChild(empty);
          bars.forEach(b=>{const o=document.createElement('option');o.value=String(b.id);o.textContent=b.name;select.appendChild(o);});
          const active=bars.filter(b=>b.active===true);
          if(!bars.some(b=>String(b.id)===selected))setBar(active.length===1?String(active[0].id):'');
          // On first use of the old one-bar Sudhaus screen, auto-select only
          // when there is exactly one active station. Never combine locations.
          if(!loaded&&!selected&&active.length===1)setBar(String(active[0].id));
          select.value=selected;loaded=true;syncFrame();
        }
        if(!selected){
          button.textContent='App-Vorbestellungen · Bar wählen';
          return;
        }
        const rev=selectionRevision,id=selected;
        const counts=await read(root+'/count?bar_id='+encodeURIComponent(id));
        if(rev!==selectionRevision||selected!==id)return; // Ignore an in-flight response from another bar.
        if(!Array.isArray(counts.ids))throw Error('JSON');
        const ids=counts.ids.map(String),match=bars.find(b=>String(b.id)===id),name=match?match.name:'';
        button.textContent=name+' · App ('+ids.length+')';
        button.classList.toggle('gl-preorder-active',ids.length>0);
        if(ids.some(i=>!lastIds.has(i)))visible(true);
        lastIds=new Set(ids);
      }catch(_){button.textContent='App-Vorbestellungen (offline)';button.classList.remove('gl-preorder-active');}
      finally{busy=false;}
    }
    refresh();timer=setInterval(refresh,10000);
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
