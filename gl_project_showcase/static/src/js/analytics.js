/* Independent of the original showcase player / gallery. No collection before opt-in. */
(function () {
  'use strict';
  const panel = document.getElementById('gl-analytics-consent');
  if (!panel) return;
  const options = panel.querySelector('.gl-analytics-options');
  const status = panel.querySelector('.gl-analytics-status');
  const base = panel.dataset.base;
  const csrf = panel.dataset.csrf;
  const uuid = () => {
    if (crypto.randomUUID) return crypto.randomUUID();
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    const h = Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
    return h.slice(0,8)+'-'+h.slice(8,12)+'-'+h.slice(12,16)+'-'+h.slice(16,20)+'-'+h.slice(20);
  };
  const players = new Map();
  const videoTotals = new Map();
  const previews = new Map();
  let enabled = false, visit, pageSeconds = 0, last = performance.now();
  let visible = !document.hidden, interval, observer, busy = false, pendingConsent = false;
  const origin = 'https://player.vimeo.com';

  function form(values) { return new URLSearchParams(Object.assign({csrf_token: csrf}, values)); }
  function tick() {
    const now = performance.now();
    if (enabled && visible) pageSeconds += Math.min(30, Math.max(0, (now-last)/1000));
    last = now;
  }
  function collect(beacon) {
    if (!enabled) return;
    tick();
    const events = [{kind:'visit', seconds:Math.min(86400, Math.floor(pageSeconds))}];
    videoTotals.forEach((value,id) => { if (value >= 1) events.push({kind:'video', id, seconds:Math.min(86400, Math.floor(value))}); });
    // Keep requests small, including projects with a very large number of videos.
    previews.forEach((event) => events.push(event));
    if (busy && !beacon) return;
    if (!beacon) busy = true;
    const jobs = [];
    for (let i=0;i<events.length;i+=40) {
      const batch = events.slice(i,i+40);
      const body = form({visit,events:JSON.stringify(batch)});
      if (beacon && navigator.sendBeacon && navigator.sendBeacon(base+'/collect', body)) continue;
      jobs.push(fetch(base+'/collect',{method:'POST',credentials:'same-origin',body,keepalive:true}).then(response => {
        if (response.ok) batch.forEach(event => { if (event.event) previews.delete(event.event); });
        if (response.status === 403 && enabled && !pendingConsent) {
          stop(); options.hidden = false;
          status.textContent = 'Die Zustimmung ist abgelaufen. Bitte erneut auswählen.';
        }
      }).catch(() => {}));
    }
    if (!beacon) Promise.all(jobs).finally(() => {busy=false;});
  }
  function message(frame, method, value) {
    try { frame.contentWindow.postMessage(JSON.stringify(value === undefined ? {method} : {method,value}), origin); } catch (_) {}
  }
  function subscribe(frame) {
    ['timeupdate','play','playing','pause','ended','seeking','seeked','bufferstart','bufferend'].forEach(event => message(frame,'addEventListener',event));
  }
  function attachPlayers() {
    if (!enabled) return;
    document.querySelectorAll('.gl-player[data-analytics-video] iframe').forEach(frame => {
      if (players.has(frame)) return;
      const id = Number(frame.closest('.gl-player').dataset.analyticsVideo);
      if (!id || !frame.src.startsWith(origin+'/')) return;
      const state = {id, sample:null, at:0, ready:false, seeking:false, buffering:false};
      players.set(frame,state);
      frame.addEventListener('load', () => { if (enabled && players.has(frame)) {state.ready=false;state.sample=null;message(frame,'ping');subscribe(frame);} });
      message(frame,'ping'); subscribe(frame);
    });
  }
  function onMessage(event) {
    if (!enabled || event.origin !== origin) return;
    let state, frame;
    for (const [f,s] of players) { if (f.contentWindow === event.source) {frame=f;state=s;break;} }
    if (!state) return;
    let data = event.data;
    if (typeof data === 'string') { try { data=JSON.parse(data); } catch (_) {return;} }
    if (!data || typeof data !== 'object') return;
    if (data.event === 'ready' || data.method === 'ping') { if (!state.ready) {state.ready=true;subscribe(frame);} return; }
    const kind = data.event;
    if (kind === 'seeking') state.seeking=true;
    if (kind === 'seeked') state.seeking=false;
    if (kind === 'bufferstart') state.buffering=true;
    if (kind === 'bufferend') state.buffering=false;
    if (kind !== 'timeupdate') {
      if (['play','playing','pause','ended','seeking','seeked','bufferstart','bufferend'].includes(kind)) state.sample=null;
      return;
    }
    const position = data.data && data.data.seconds;
    if (!Number.isFinite(position) || state.seeking || state.buffering) {state.sample=null;return;}
    const now=performance.now();
    if (state.sample !== null) {
      const delta=position-state.sample, elapsed=(now-state.at)/1000;
      // Actual elapsed playback time, excluding seek jumps and stale/background gaps.
      if (delta>0 && elapsed>0 && elapsed<=4 && delta<=elapsed*4+0.15) {
        const increment=Math.min(elapsed,delta*4);
        videoTotals.set(state.id,(videoTotals.get(state.id)||0)+increment);
      }
    }
    state.sample=position; state.at=now; state.ready=true;
  }
  function addPreview(details) {
    if (!enabled || !details.open) return;
    const id=Number(details.dataset.analyticsDocument);
    if (!id) return;
    const key=uuid(); previews.set(key,{kind:'preview',id,event:key,seconds:0});
    collect(false);
  }
  function start() {
    if (enabled) return;
    enabled=true;visit=uuid();pageSeconds=0;last=performance.now();visible=!document.hidden;
    players.clear();videoTotals.clear();previews.clear();
    observer=new MutationObserver(attachPlayers); observer.observe(document.body,{childList:true,subtree:true});
    attachPlayers();
    interval=setInterval(() => {
      attachPlayers();players.forEach((state,frame) => {if (!state.ready) {message(frame,'ping');subscribe(frame);}});
      collect(false);
    },10000);
    collect(false);
    document.querySelectorAll('[data-analytics-document][open]').forEach(addPreview);
  }
  function stop() {
    enabled=false;clearInterval(interval);if (observer) observer.disconnect();
    players.clear();videoTotals.clear();previews.clear();
  }
  document.querySelectorAll('[data-analytics-document]').forEach(details => details.addEventListener('toggle', () => addPreview(details)));
  window.addEventListener('message',onMessage);
  document.addEventListener('visibilitychange',() => {tick();visible=!document.hidden;if (!visible) collect(true);});
  window.addEventListener('pagehide',() => {collect(true);visible=false;});
  window.addEventListener('pageshow',() => {last=performance.now();visible=!document.hidden;});
  panel.querySelector('.gl-analytics-settings').addEventListener('click',() => {options.hidden=!options.hidden;});
  panel.querySelectorAll('[data-choice]').forEach(button => button.addEventListener('click',async () => {
    if (pendingConsent) return;
    const choice=button.dataset.choice;
    pendingConsent=true;
    if (choice==='no') stop();
    status.textContent='';
    panel.querySelectorAll('[data-choice]').forEach(b=>b.disabled=true);
    try {
      const response=await fetch(base+'/consent',{method:'POST',credentials:'same-origin',body:form({allowed:choice})});
      if (!response.ok) throw new Error('consent');
      if (choice==='yes') {stop();start();}
      options.hidden=true;
    } catch (_) {status.textContent='Die Auswahl konnte nicht gespeichert werden. Bitte erneut versuchen.';}
    finally {pendingConsent=false;panel.querySelectorAll('[data-choice]').forEach(b=>b.disabled=false);}
  }));
  if (panel.dataset.choice==='yes') start();
}());
