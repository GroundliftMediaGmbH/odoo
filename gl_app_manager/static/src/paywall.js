(()=>{'use strict';const s=document.getElementById('gl-watch');if(!s)return;const seconds=Number(s.dataset.seconds);
if(seconds>0){const wall=Date.now()+seconds*1000,mono=performance.now()+seconds*1000;let expired=false;
const tick=()=>{if(expired)return;const left=Math.max(0,Math.ceil(Math.min(wall-Date.now(),mono-performance.now())/1000));const label=document.getElementById('gl-remaining');if(label)label.textContent=`${Math.floor(left/60)}:${String(left%60).padStart(2,'0')} Min.`;
if(left>0)return;expired=true;const frame=document.getElementById('gl-player');if(frame){frame.src='about:blank';frame.remove();}if(document.fullscreenElement&&document.exitFullscreen)document.exitFullscreen().catch(()=>{});location.replace(s.dataset.return);};
setTimeout(tick,seconds*1000);setInterval(tick,250);document.addEventListener('visibilitychange',tick);window.addEventListener('pageshow',tick);window.addEventListener('focus',tick);tick();}
if(s.dataset.auto==='1')document.getElementById('gl-auto')?.requestSubmit();})();
