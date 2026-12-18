/* A single raster canvas with a fixed aspect ratio. Same signage timing as /foyer. */
(function () {
    "use strict";
    const W=1922, H=1080, SPLIT=737;
    const stage=document.getElementById("stage");
    const ctx=stage.getContext("2d");
    const assetRoot="/groundlift_graphics/static/src/img/templates/sudhaus_main/";
    const rotationMs=15000, pollMs=60000;
    let slides=[], current=0, rotation, poll, expiry, refreshing=false, welcome, assetsPromise;

    function fitScreen() {
        const w=window.innerWidth || document.documentElement.clientWidth;
        const h=window.innerHeight || document.documentElement.clientHeight;
        if(!w||!h)return;
        const factor=Math.min(w/W,h/H);
        stage.style.width=(W*factor)+"px";
        stage.style.height=(H*factor)+"px";
    }

    function photo(url) {
        return new Promise(resolve=>{
            if(!url){resolve(null);return;}
            const img=new Image();
            img.referrerPolicy="no-referrer";
            // Do not read pixels or request CORS for publicly linked event images.
            const finish=result=>{clearTimeout(timer);img.onload=img.onerror=null;resolve(result);};
            const timer=setTimeout(()=>finish(null),8000);
            img.onload=()=>finish(img.naturalWidth&&img.naturalHeight?img:null);
            img.onerror=()=>finish(null);
            img.src=url;
        });
    }

    async function assets() {
        if(!assetsPromise)assetsPromise=Promise.all([
            photo(assetRoot+"Sudhaus%20Main_Verlauf.png"),
            photo(assetRoot+"Sudhaus%20Main_Logo.png"),
            photo(assetRoot+"Sudhaus%20Main_Rahmen.png"),
        ]).then(async images=>{
            if(document.fonts && document.fonts.load) {
                try { await Promise.race([Promise.all([document.fonts.load('400 24px Sudhaus'),document.fonts.load('700 36px Sudhaus')]),new Promise(resolve=>setTimeout(resolve,1500))]); }
                catch(_error){}
            }
            if(images.some(img=>!img))assetsPromise=null;
            return images;
        });
        return assetsPromise;
    }

    function canvas() {
        const el=document.createElement("canvas");
        el.width=W;el.height=H;
        return el;
    }
    function text(g,value,x,y,size,weight,maxWidth,align="left",min=14) {
        value=String(value||"");
        g.fillStyle="#fff";g.textBaseline="alphabetic";g.textAlign=align;
        const font=n=>weight+" "+n+"px Sudhaus, Arial, sans-serif";
        g.font=font(size);
        while(size>min&&g.measureText(value).width>maxWidth)g.font=font(--size);
        if(g.measureText(value).width>maxWidth){
            while(value.length>1&&g.measureText(value+"…").width>maxWidth)value=value.slice(0,-1);
            value+="…";
        }
        g.fillText(value,x,y);
    }

    function wrap(g,value,x,y,size,weight,width,maxLines) {
        const words=String(value||"").split(/\s+/).filter(Boolean);
        g.font=weight+" "+size+"px Sudhaus, Arial, sans-serif";
        const lines=[];let line="";
        for(const word of words){
            const next=line?line+" "+word:word;
            if(line&&g.measureText(next).width>width){
                lines.push(line);line=word;
            }else line=next;
        }
        if(line)lines.push(line);
        const shown=lines.slice(0,maxLines);
        if(lines.length>maxLines)shown[shown.length-1]+=" …";
        shown.forEach((value,i)=>text(g,value,x,y+i*(size+2),size,weight,width,"left",Math.max(14,size-10)));
        return shown.length*(size+2);
    }

    function dateLabel(date) {
        const parts=(date||"").split(".").map(Number);
        if(parts.length!==3||!parts[0]||!parts[1]||!parts[2])return date||"";
        const day=new Date(parts[2],parts[1]-1,parts[0]).getDay();
        return ["SO","MO","DI","MI","DO","FR","SA"][day]+" "+("0"+parts[0]).slice(-2)+"."+("0"+parts[1]).slice(-2)+".";
    }

    function cover(g,img,x,y,w,h) {
        const scale=Math.max(w/img.naturalWidth,h/img.naturalHeight);
        const dw=img.naturalWidth*scale, dh=img.naturalHeight*scale;
        g.drawImage(img,x+(w-dw)/2,y+(h-dh)/2,dw,dh);
    }

    function background(g,a) {
        g.fillStyle="#10105b";g.fillRect(0,0,W,H);
        if(a[0])g.drawImage(a[0],0,0,W,H);
    }
    function logo(g,a) {
        if(a[1])g.drawImage(a[1],0,0,W,H);
        else text(g,"GROUNDLIFT",SPLIT/2,112,34,700,600,"center");
    }

    function menuLayer(g,img) {
        if(img) { g.drawImage(img,0,0,W,H); return; }
        // Never reveal outdated static prices from an underlying saved JPG.
        g.fillStyle="#da4122"; g.fillRect(SPLIT,0,W-SPLIT,H);
        text(g,"DRINKS",866,86,35,700,950);
        text(g,"Getränke an der Bar",887,132,22,400,900);
    }

    function fallback(g,item,img,a) {
        background(g,a);
        if(img){
            g.save();g.beginPath();g.moveTo(106,113);g.lineTo(735,234);g.lineTo(623,881);g.lineTo(0,761);g.closePath();g.clip();
            cover(g,img,0,113,736,769);
            g.restore();
        }
        if(a[2])g.drawImage(a[2],0,0,W,H);
        logo(g,a);
        const parts=String(item.title||"").split(/\s+[-–—]\s+/);
        const title=parts.shift()||"GROUNDLIFT", subtitle=parts.join(" – ");
        g.fillStyle="#fff";g.fillRect(271,908,7,120);
        text(g,dateLabel(item.date),255,939,36,700,238,"right");
        text(g,(item.start||"").replace(":","." )+" UHR",255,992,28,700,238,"right");
        text(g,(item.category||"").toUpperCase(),255,1024,27,700,238,"right");
        const height=wrap(g,title.toUpperCase(),300,936,34,700,409,2);
        if(subtitle)wrap(g,subtitle.toUpperCase(),300,936+height+5,23,400,409,2);
        if(item.price)text(g,item.price,300,1062,23,400,409);
        if(item.sold){
            g.fillStyle="#da4122";g.fillRect(300,152,408,50);
            text(g,"AUSVERKAUFT",504,186,30,700,388,"center");
        }
    }

    function makeWelcome(menu,a) {
        const el=canvas(), g=el.getContext("2d");
        background(g,a);
        // Keep the original logo at its template position, as on event days.
        logo(g,a);
        text(g,"Herzlich willkommen",SPLIT/2,548,39,400,650,"center");
        menuLayer(g,menu);
        return el;
    }

    function show() {
        const item=slides[current];
        const node=item?item.node:welcome;
        if(node){ctx.clearRect(0,0,W,H);ctx.drawImage(node,0,0);}
        stage.setAttribute("aria-label",item?(item.title||"Veranstaltung")+" · Getränkekarte":"GROUNDLIFT · Herzlich willkommen");
    }

    function update(next) {
        const previous=slides[current];
        slides=next;
        const index=previous?next.findIndex(item=>item.id===previous.id):-1;
        current=Math.max(0,index);
        show();
        if(next.length<2||index<0){clearInterval(rotation);rotation=null;}
        if(next.length>1&&!rotation)rotation=setInterval(()=>{current=(current+1)%slides.length;show();},rotationMs);
    }

    async function programme(replacement) {
        const controller=new AbortController();
        const timer=setTimeout(()=>controller.abort(),15000);
        try{
            const r=await fetch("/sudhausmain/programm"+(replacement?"?ersatz=1":""),{cache:"no-store",credentials:"omit",signal:controller.signal});
            if(!r.ok)throw new Error("Programm nicht verfügbar");
            const data=await r.json();
            if(!Array.isArray(data.slides)||!Number.isFinite(data.valid_for))throw new Error("Ungültiges Programm");
            return data;
        }finally{clearTimeout(timer);}
    }

    async function prepare(item,replacements,a) {
        const signature=JSON.stringify(item);
        const existing=slides.find(slide=>slide.signature===signature&&!slide.retry);
        if(existing)return existing;
        const result={id:item.id,title:item.title,signature,retry:false};
        const menuPromise=photo(item.menu);
        let poster=null, eventPhoto=null;
        if(item.poster){
            poster=await photo(item.poster);
            if (poster && Math.abs(poster.naturalWidth/poster.naturalHeight-W/H)>0.025) poster=null;
            if(!poster){
                result.retry=true;
                const replacement=(await replacements()).slides.find(slide=>slide.id===item.id);
                if(!replacement)return null;
                item=replacement;
            }
        }
        if(!poster){
            if (a.some(img=>!img)) result.retry=true;
            for(const url of item.photos||[]){
                eventPhoto=await photo(url);
                if(eventPhoto)break;
                result.retry=true;
            }
        }
        const menu=await menuPromise;
        if(!menu)result.retry=true;
        const el=canvas(),g=el.getContext("2d");
        if(poster){
            // Preserve all of the left hand artwork. The 1922x1080 native
            // template differs from old 1920x1080 outputs by just two pixels.
            g.drawImage(poster,0,0,W,H);
        }else fallback(g,item,eventPhoto,a);
        menuLayer(g,menu);
        result.node=el;return result;
    }

    async function refresh() {
        if(refreshing)return;
        refreshing=true;clearTimeout(poll);
        let delay=15000;
        const started=Date.now();
        try{
            const data=await programme(false);
            const a=await assets();
            let backup;
            const replacements=()=>backup||(backup=programme(true));
            const ready=await Promise.all(data.slides.map(async item=>{
                try{return await prepare(item,replacements,a);}
                catch(error){console.warn("Sudhaus: Motiv wird erneut geladen",error);return null;}
            }));
            const noEvents=!data.slides.length;
            welcome=makeWelcome(noEvents?await photo(data.welcome_menu):null,a);
            const remaining=data.valid_for*1000-(Date.now()-started);
            clearTimeout(expiry);
            if(remaining>0){
                update(ready.filter(Boolean));
                expiry=setTimeout(()=>{welcome=makeWelcome(null,a);update([]);},Math.min(remaining,5*pollMs));
            }else{welcome=makeWelcome(null,a);update([]);}
            delay=Math.min(pollMs,Math.max(1000,remaining+250));
        }catch(error){console.warn("Sudhaus: Aktualisierung wird wiederholt",error);}
        finally{refreshing=false;poll=setTimeout(refresh,delay);}
    }

    fitScreen();
    window.addEventListener("resize",fitScreen);
    window.addEventListener("online",refresh);
    document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh();});
    // Show a neutral screen immediately, even during network startup.
    welcome=makeWelcome(null,[null,null,null]);show();
    refresh();
})();
