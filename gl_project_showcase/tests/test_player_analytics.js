/* Standalone regression test: node tests/test_player_analytics.js (mock player APIs, not real provider/Odoo). */
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../static/src/js/analytics.js'),'utf8');
async function test(provider) {
  let now=0,position=0,playing=true,rate=1,posts=[],intervals=[],events={};
  const node={addEventListener(){},hidden:false,textContent:''};
  const panel={dataset:{base:'/analytics',csrf:'csrf',choice:'yes'},querySelector:()=>node,querySelectorAll:()=>[]};
  const frame={isConnected:true,src:provider==='vimeo'?'https://player.vimeo.com/video/123?h=12345678':'https://www.youtube-nocookie.com/embed/abcdefghI_1?enablejsapi=1',closest:()=>({dataset:{analyticsVideo:'42'}})};
  class Vimeo {
    ready(){return Promise.resolve();}
    on(name,fn){events[name]=fn;}
    off(name){delete events[name];}
    getPaused(){return Promise.resolve(!playing);}
    getCurrentTime(){return Promise.resolve(position);}
    getPlaybackRate(){return Promise.resolve(rate);}
  }
  class YouTube {
    constructor(frame,options){events.state=options.events.onStateChange;}
    getPlayerState(){return playing?1:2;}
    getCurrentTime(){return position;}
    getPlaybackRate(){return rate;}
  }
  const context={window:{Vimeo:{Player:Vimeo},YT:{Player:YouTube},addEventListener(){}},document:{hidden:false,body:{},getElementById:()=>panel,querySelectorAll:q=>q.includes('iframe')?[frame]:[],addEventListener(){}},performance:{now:()=>now},crypto:{randomUUID:()=> '12345678-1234-4234-8234-123456789abc'},MutationObserver:class{observe(){} disconnect(){}},URL,URLSearchParams,console,navigator:{},setInterval:(fn,ms)=>{intervals.push({fn,ms});return intervals.length;},clearInterval(){},setTimeout:()=>0,clearTimeout(){},fetch:(url,opts)=>{posts.push(JSON.parse(opts.body.get('events')));return Promise.resolve({ok:true,status:200});}};
  vm.runInNewContext(code,context);
  const flush=()=>new Promise(resolve=>setImmediate(resolve));
  await flush();
  const pulse=intervals.find(x=>x.ms===1000).fn;
  const send=intervals.find(x=>x.ms===10000).fn;
  async function step(pos){now+=1000;position=pos;pulse();await flush();}
  function seconds(){const latest=posts.at(-1).find(x=>x.kind==='video');return latest?latest.seconds:0;}
  await step(1);await step(2);await step(3);send();await flush();assert.equal(seconds(),2,provider+' initial playback');
  playing=false;(events.pause||events.state)();await flush();await step(3);await step(3);send();await flush();assert.equal(seconds(),2,provider+' pause');
  playing=true;(events.play||events.state)();await flush();await step(4);await step(5);await step(120);await step(121);send();await flush();assert.equal(seconds(),4,provider+' seek');
  rate=2; if(events.playbackratechange) events.playbackratechange(); else events.state();await flush();await step(123);await step(125);send();await flush();assert.equal(seconds(),5,provider+' double speed');
  assert.equal(posts.at(-1).find(x=>x.kind==='video').id,42);
  console.log(provider+': playback, pause, seek, double speed, cumulative POST OK');
}
(async()=>{await test('vimeo');await test('youtube');})().catch(err=>{console.error(err);process.exit(1);});
