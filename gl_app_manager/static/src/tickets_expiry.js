(() => {
    'use strict';
    const page=document.querySelector('[data-server-epoch]');
    if(!page)return;
    const server=Number(page.getAttribute('data-server-epoch'));
    if(!Number.isFinite(server))return;
    const base=Date.now();
    const cards=Array.from(page.querySelectorAll('[data-end]'));
    function check(){
        const now=server+Math.max(0,Date.now()-base);
        let remaining=0;
        cards.forEach(card=>{
            if(Number(card.getAttribute('data-end'))<=now){
                if(card.parentNode)card.parentNode.removeChild(card);
            } else if(card.parentNode)remaining++;
        });
        if(cards.length&&!remaining){const empty=document.getElementById('gl-expired-tickets');if(empty)empty.hidden=false;}
    }
    check();
    setInterval(check,1000);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden){check();location.reload();}});
    window.addEventListener('pageshow',e=>{check();if(e.persisted)location.reload();});
})();
