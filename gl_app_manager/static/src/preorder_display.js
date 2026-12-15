(() => {
  'use strict';
  if (location.pathname.replace(/\/$/,'') !== '/pos_preparation_display/web' || new URLSearchParams(location.search).get('display_id') !== '1') return;
  function start() {
    if (!document.body || document.getElementById('gl-preorder-shortcut')) return;
    const button=document.createElement('button'); button.id='gl-preorder-shortcut';button.type='button';button.textContent='App-Vorbestellungen';button.setAttribute('aria-expanded','false');
    const panel=document.createElement('section'); panel.id='gl-preorder-panel';panel.hidden=true;panel.setAttribute('aria-label','App-Vorbestellungen');
    const header=document.createElement('div');header.className='gl-preorder-header';
    const title=document.createElement('strong');title.textContent='App-Vorbestellungen';
    const direct=document.createElement('a');direct.href='/groundlift/app/visit/kitchen';direct.target='_blank';direct.rel='noopener';direct.textContent='Ganzes Display';
    const close=document.createElement('button');close.type='button';close.textContent='Schließen';
    const frame=document.createElement('iframe');frame.title='App-Vorbestellungen zur Zubereitung';
    header.append(title,direct,close);panel.append(header,frame);document.body.append(button,panel);
    function visible(v) {panel.hidden=!v;button.setAttribute('aria-expanded',String(v));if(v&&!frame.getAttribute('src')) frame.src='/groundlift/app/visit/kitchen?embedded=1';if(!v)frame.removeAttribute('src');}
    button.onclick=()=>visible(panel.hidden);close.onclick=()=>visible(false);
    let lastIds=new Set(),busy=false;
    async function refresh(){
      if(busy||document.hidden)return;busy=true;
      try{const response=await fetch('/groundlift/app/visit/kitchen/count',{credentials:'same-origin',cache:'no-store'});if(!response.ok)throw Error('HTTP');const data=await response.json();if(!Array.isArray(data.ids))throw Error('JSON');const ids=data.ids.map(String);button.textContent=`App-Vorbestellungen (${ids.length})`;button.classList.toggle('gl-preorder-active',ids.length>0);if(ids.some(id=>!lastIds.has(id)))visible(true);lastIds=new Set(ids);}
      catch(_){button.textContent='App-Vorbestellungen (offline)';}
      finally{busy=false;}
    }
    refresh();setInterval(refresh,15000);
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
