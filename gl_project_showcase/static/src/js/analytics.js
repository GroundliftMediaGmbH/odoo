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
  let playerInterval;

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
  // SDKs are requested only after analytics consent AND an explicit player load.
  const sdkPromises = new Map();
  const sdkPlayers = new WeakMap();
  const sdkConfig = {
    vimeo: {url:'https://player.vimeo.com/api/player.js', ready:()=>window.Vimeo && window.Vimeo.Player},
    youtube: {url:'https://www.youtube.com/iframe_api', ready:()=>window.YT && window.YT.Player}
  };
  function loadSDK(provider) {
    const config=sdkConfig[provider];
    if (config.ready()) return Promise.resolve();
    if (sdkPromises.has(provider)) return sdkPromises.get(provider);
    const promise=new Promise((resolve,reject)=>{
      const script=document.createElement('script');
      script.src=config.url; script.async=true;
      let timer, timeout;
      function finish(error) {
        clearInterval(timer); clearTimeout(timeout);
        if (error) {script.remove();reject(error);} else resolve();
      }
      script.onerror=()=>finish(new Error(provider+' SDK blocked'));
      timer=setInterval(()=>{if(config.ready()) finish();},100);
      timeout=setTimeout(()=>finish(new Error(provider+' SDK timeout')),15000);
      document.head.appendChild(script);
    });
    sdkPromises.set(provider,promise);
    promise.catch(()=>sdkPromises.delete(provider));
    return promise;
  }
  function withTimeout(promise,ms) {
    let timer;
    return Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('Player response timeout')),ms);})]).finally(()=>clearTimeout(timer));
  }
  function active(frame,state) {return enabled && players.get(frame)===state && frame.isConnected;}
  function reset(state) {state.sample=null;state.epoch++;}
  function sample(state,position,rate=1) {
    if (!Number.isFinite(position) || position<0) {reset(state);return;}
    const now=performance.now();
    if (state.sample!==null) {
      const delta=position-state.sample, elapsed=(now-state.at)/1000;
      const speed=Number.isFinite(rate)&&rate>0?Math.min(rate,4):1;
      // Reject seeks, repeated positions and long gaps. Count real playback time,
      // not the position in the video (or twice the time at double speed).
      if (delta>0 && elapsed>0 && elapsed<=4 && delta<=elapsed*speed+0.35) {
        const increment=Math.min(elapsed,delta/speed);
        videoTotals.set(state.id,(videoTotals.get(state.id)||0)+increment);
      }
    }
    state.sample=position;state.at=now;
  }
  function bindVimeo(frame,state,player) {
    state.player=player;
    const listen=(name,fn)=>{
      const handler=data=>{if(active(frame,state)) fn(data||{});};
      player.on(name,handler);state.cleanup.push(()=>player.off(name,handler));
    };
    ['pause','ended','seeking','bufferstart'].forEach(name=>listen(name,()=>{
      state.blocked=true;reset(state);collect(false);
    }));
    ['play','playing','seeked','bufferend','loaded','playbackratechange'].forEach(name=>listen(name,()=>{
      state.blocked=false;reset(state);
    }));
    // Polling is independent of the delivery of timeupdate events. The SDK
    // handles cross-origin messaging and the player readiness handshake.
    state.ready=true;
  }
  async function connect(frame,state) {
    try {
      await loadSDK(state.provider);
      if (!active(frame,state)) return;
      let player=sdkPlayers.get(frame);
      if (state.provider==='vimeo') {
        if (!player) {player=new window.Vimeo.Player(frame);sdkPlayers.set(frame,player);}
        await withTimeout(player.ready(),15000);
        if(active(frame,state)) bindVimeo(frame,state,player);
      } else {
        if (!player) {
          player=new window.YT.Player(frame,{events:{onStateChange:()=>{
            const current=players.get(frame);
            if(current && active(frame,current)) {reset(current);collect(false);}
          }}});
          sdkPlayers.set(frame,player);
        }
        state.player=player;state.ready=true;
      }
    } catch (error) {
      if(active(frame,state)) {
        state.retryAt=performance.now()+15000;state.ready=false;
        console.warn('Groundlift Showcase: player analytics unavailable',state.provider,error);
      }
    } finally {state.connecting=false;}
  }
  function attachPlayers() {
    if (!enabled) return;
    for (const [frame,state] of players) {
      if (!frame.isConnected) {state.cleanup.forEach(fn=>fn());players.delete(frame);}
    }
    document.querySelectorAll('.gl-player[data-analytics-video] iframe').forEach(frame=>{
      const id=Number(frame.closest('.gl-player').dataset.analyticsVideo);
      const url=new URL(frame.src);
      const provider=url.origin==='https://player.vimeo.com' && /^\/video\/\d+$/.test(url.pathname)?'vimeo':
        url.origin==='https://www.youtube-nocookie.com' && /^\/embed\/[A-Za-z0-9_-]{11}$/.test(url.pathname)?'youtube':null;
      if(!id || !provider) return; // collection/album embeds do not expose individual players
      let state=players.get(frame);
      if(!state) {
        state={id,provider,sample:null,at:0,epoch:0,ready:false,connecting:false,retryAt:0,cleanup:[],blocked:false,polling:false};
        players.set(frame,state);
      }
      if(!state.ready&&!state.connecting&&performance.now()>=state.retryAt) {state.connecting=true;connect(frame,state);}
    });
  }
  async function poll(frame,state) {
    if(!active(frame,state)||!state.ready||state.polling) return;
    state.polling=true;
    const epoch=state.epoch;
    try {
      if(state.provider==='vimeo') {
        const [paused,position,rate]=await withTimeout(Promise.all([
          state.player.getPaused(),state.player.getCurrentTime(),state.player.getPlaybackRate().catch(()=>1)
        ]),3500);
        if(!active(frame,state)||epoch!==state.epoch) return;
        if(paused||state.blocked) {state.sample=null;return;}
        sample(state,position,rate);
      } else {
        if(typeof state.player.getPlayerState!=='function'||state.player.getPlayerState()!==1) {state.sample=null;return;}
        sample(state,state.player.getCurrentTime(),state.player.getPlaybackRate());
      }
    } catch (_) {if(active(frame,state)) reset(state);}
    finally {state.polling=false;}
  }
  function pollPlayers() {
    attachPlayers();players.forEach((state,frame)=>poll(frame,state));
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
    playerInterval=setInterval(pollPlayers,1000);
    interval=setInterval(() => collect(false),10000);
    collect(false);
    document.querySelectorAll('[data-analytics-document][open]').forEach(addPreview);
  }
  function stop() {
    enabled=false;clearInterval(interval);clearInterval(playerInterval);if (observer) observer.disconnect();
    players.forEach(state=>state.cleanup.forEach(fn=>fn()));
    players.clear();videoTotals.clear();previews.clear();
  }
  document.querySelectorAll('[data-analytics-document]').forEach(details => details.addEventListener('toggle', () => addPreview(details)));
  document.addEventListener('visibilitychange',() => {tick();visible=!document.hidden;if (!visible) collect(true);players.forEach(reset);});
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
