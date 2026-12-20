(() => {
  'use strict';
  const base=location.pathname.replace(/\/$/,'');
  const stateUrl=base+'/state';
  const connection=document.getElementById('connection');
  const cols=['waiting','ready'];
  let latest=null,lastSuccess=0,busy=false,page=0,lastSignature='';
  function validated(rows) {
    if(!Array.isArray(rows))throw Error('Ungültige Daten');
    return rows.filter(x=>x&&typeof x.number==='string'&&/^[0-9]{4}$/.test(x.number))
      .map(x=>({number:x.number,event:typeof x.event==='string'?x.event.slice(0,150):''}));
  }
  function textNode(tag,text,cls) {
    const n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;return n;
  }
  function draw() {
    const usable=latest&&Date.now()-lastSuccess<20000;
    const narrow=window.innerWidth<=window.innerHeight;
    for(const key of cols) {
      const area=document.getElementById(key),footer=document.getElementById(key+'-page');
      const items=usable?latest[key]:[];
      const dense=items.length>8;
      const capacity=narrow?10:dense?15:8;
      const pages=Math.max(1,Math.ceil(items.length/capacity)),idx=page%pages;
      const visible=items.slice(idx*capacity,(idx+1)*capacity);
      area.classList.toggle('dense',dense);
      const nodes=visible.map(item=>{
        const node=textNode('div',item.number,'number');
        if(item.event)node.appendChild(textNode('small',item.event));
        return node;
      });
      if(!nodes.length)nodes.push(textNode('div',usable?'—':'…','empty'));
      area.replaceChildren(...nodes);
      footer.textContent=pages>1?(idx+1)+' / '+pages:'';
    }
  }
  async function poll() {
    if(busy)return;busy=true;
    const abort=new AbortController(),timeout=setTimeout(()=>abort.abort(),4500);
    try {
      const response=await fetch(stateUrl,{credentials:'omit',cache:'no-store',signal:abort.signal,redirect:'error'});
      if(!response.ok)throw Error('HTTP '+response.status);
      const data=await response.json();
      if(typeof data.bar!=='string')throw Error('Ungültige Daten');
      const next={waiting:validated(data.waiting),ready:validated(data.ready)};
      const signature=JSON.stringify(next);
      latest=next;lastSuccess=Date.now();
      document.getElementById('bar').textContent=data.bar;
      connection.textContent='Aktuell';connection.classList.remove('offline');
      if(signature!==lastSignature){lastSignature=signature;draw();}
      else if(document.getElementById('waiting').textContent==='…'||document.getElementById('ready').textContent==='…')draw();
    } catch(_) {
      connection.textContent='Verbindung unterbrochen';connection.classList.add('offline');
      if(!latest||Date.now()-lastSuccess>=20000)draw();
    } finally {clearTimeout(timeout);busy=false;}
  }
  draw();poll();setInterval(poll,5000);
  setInterval(()=>{page++;draw();},8000);
  window.addEventListener('resize',draw);
})();
