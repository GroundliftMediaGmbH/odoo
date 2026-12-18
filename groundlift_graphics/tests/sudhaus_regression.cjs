/* node tests/sudhaus_regression.cjs – offline display state and timing */
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm"), path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../static/src/sudhaus/sudhaus.js"),"utf8");
let displayed, number=0, now=0;
function makeCanvas(stage=false){
    const ops=[];
    const canvas={ops,style:{},setAttribute(name,value){this[name]=value;}};
    const ctx={
        clearRect(){if(stage)displayed=null;else ops.length=0;},
        drawImage(img,...args){if(stage)displayed=img;else ops.push(["image",img.url,args]);},
        fillRect(...args){ops.push(["rect",...args]);},
        fillText(text,x,y){ops.push(["text",text,x,y]);},
        measureText(text){return {width:text.length*13};},
        save(){},restore(){},beginPath(){},moveTo(){},lineTo(){},closePath(){},clip(){},
    };
    canvas.getContext=()=>ctx;
    return canvas;
}
const stage=makeCanvas(true), listeners={}, timers=new Map();
const window={innerWidth:1920,innerHeight:1080,addEventListener(name,fn){listeners[name]=fn;}};
const document={getElementById:()=>stage,createElement:()=>makeCanvas(),addEventListener(){},documentElement:{}};
function schedule(fn,time,repeat=false){timers.set(++number,{fn,at:now+time,interval:repeat&&time});return number;}
async function advance(ms){
    const end=now+ms;
    while(true){
        const [id,task]=[...timers].sort((a,b)=>a[1].at-b[1].at)[0]||[];
        if(!task||task.at>end)break;
        now=task.at;
        if(task.interval)task.at+=task.interval;else timers.delete(id);
        await task.fn();
    }
    now=end;
}
const RealDate=Date;class Clock extends RealDate{static now(){return now;}}
let broken=false, brokenMenu=false, loads=0, validity=3600;
const poster={id:1,title:"Gespeichert",poster:"/sudhausmain/bild/a",menu:"/sudhausmain/karte/1?v=1"};
const event={id:2,title:"Band – Konzert",price:"ab 25 €",category:"Live",sold:true,
    photos:["bad","good"],date:"17.12.2026",start:"20:00",menu:"/sudhausmain/karte/2?v=1"};
let items=[poster,event];
class Image{
    set src(url){
        this.url=url;
        if(url===poster.poster)loads++;
        if(url==="bad"||(url===poster.poster&&broken)||(brokenMenu&&url.includes("/karte/")))return this.onerror();
        this.naturalWidth=1922;this.naturalHeight=1080;this.onload();
    }
}
const fetch=async url=>{
    if(!items)throw Error("offline");
    const slides=url.endsWith("?ersatz=1")?[{...event,id:1,menu:poster.menu}]:items;
    return{ok:true,json:async()=>({slides,valid_for:validity,welcome_menu:"/sudhausmain/karte/0?v=1"})};
};
vm.runInNewContext(source,{document,window,fetch,Image,Date:Clock,AbortController,console:{warn(){}},
    setTimeout:schedule,setInterval:(fn,delay)=>schedule(fn,delay,true),
    clearTimeout:id=>timers.delete(id),clearInterval:id=>timers.delete(id)});
const images=()=>displayed.ops.filter(x=>x[0]==="image").map(x=>x[1]);
const texts=()=>displayed.ops.filter(x=>x[0]==="text").map(x=>x[1]);
(async()=>{
    await new Promise(resolve=>setImmediate(resolve));
    assert.deepEqual(images(),[poster.poster,poster.menu]);
    assert.ok(Math.abs(parseFloat(stage.style.width)/parseFloat(stage.style.height)-1922/1080)<.00001);
    window.innerWidth=3840;window.innerHeight=2160;listeners.resize();
    assert.ok(parseFloat(stage.style.width)<=3840&&parseFloat(stage.style.height)<=2160);
    assert.ok(Math.abs(parseFloat(stage.style.width)/parseFloat(stage.style.height)-1922/1080)<.00001);
    await advance(15000);
    assert.ok(texts().includes("BAND"));assert.ok(texts().includes("AUSVERKAUFT"));
    assert.ok(texts().includes("20.00 UHR"));assert.ok(texts().includes("ab 25 €"));
    assert.ok(images().includes("good"));assert.equal(images().at(-1),event.menu);
    await advance(15000);
    assert.equal(images().at(-1),poster.menu);
    await advance(30000);
    assert.equal(loads,1);
    // Product price or preset changed; the saved poster path stays the same.
    items=[{...poster,menu:"/sudhausmain/karte/1?v=2"},event];await listeners.online();
    assert.equal(images().at(-1),"/sudhausmain/karte/1?v=2");
    assert.equal(images()[0],poster.poster);
    // On failure, a saved image's old red price section is masked completely.
    brokenMenu=true;items=[{...poster,menu:"/sudhausmain/karte/1?v=3"}];await listeners.online();
    assert.ok(texts().includes("Getränke an der Bar"));assert.ok(displayed.ops.some(x=>x[0]==="rect"&&x[1]===737));
    brokenMenu=false;broken=true;items=[poster];await listeners.online();
    assert.ok(texts().includes("BAND"));assert.equal(images().at(-1),poster.menu);
    broken=false;await advance(60000);assert.deepEqual(images(),[poster.poster,poster.menu]);
    items=[];await listeners.online();
    assert.ok(texts().includes("Herzlich willkommen"));assert.equal(images().at(-1),"/sudhausmain/karte/0?v=1");
    validity=4;items=[poster];await listeners.online();items=null;
    await advance(5100);assert.ok(texts().includes("Herzlich willkommen"));assert.ok(!images().includes(poster.poster));
    validity=3600;items=[event];await advance(15000);
    assert.ok(texts().includes("BAND"));assert.equal(images().at(-1),event.menu);
    console.log("PASS: fixed aspect ratio, saved artwork + live menu, fallback, sold out, 15s rotation, refresh, welcome, expiry, recovery");
})().catch(error=>{console.error(error);process.exitCode=1;});
