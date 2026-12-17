/* node tests/check_labels_preview.js — geometry and event-state regression without Odoo. */
'use strict';
const assert=require('node:assert/strict');
const preview=require('../static/src/labels_preview.js');
const d={cols:8,rows:4,left:5,top:8.5,pitch_x:25,pitch_y:72,label_w:25,label_h:64,
    field_x:0,field_y:0,field_w:25,field_h:17,offset_x:0,offset_y:0,inset:.75,bar_h:8,font_h:2.4};
assert.equal(Object.keys(preview.meta).length,17);
const keys=[...Object.keys(preview.meta),...Array.from({length:3},(_,i)=>preview.rowGapKey(i))];
const svg=preview.sheetSvg(d), detail=preview.detailSvg(d);
for(const k of preview.sheetKeys)assert(svg.includes('data-dim="'+k+'"'),k);
for(const k of preview.detailKeys)assert(detail.includes('data-dim="'+k+'"'),k);
assert.equal((svg.match(/class="dim-area field-area"/g)||[]).length,32);
assert(svg.includes('class="dim-area field-area" x="5" y="8.5" width="25" height="17"'));
assert(svg.includes('class="dim-area field-area" x="180" y="224.5" width="25" height="17"'));
const shifted={...d,field_x:1,field_y:2,field_w:20,offset_x:-1.5,offset_y:3};
assert(preview.sheetSvg(shifted).includes('class="dim-area field-area" x="4.5" y="13.5" width="20" height="17"'));
for(const v of [d,shifted,{...d,cols:1,rows:1},{...d,field_w:1,field_h:1,inset:20}]){
    for(const html of [preview.sheetSvg(v),preview.detailSvg(v)])assert(!/NaN|Infinity|width="-|height="-/.test(html));
}
const uneven={...d,row_gaps:[3.25,0,10.5]};
assert.deepEqual(preview.rowPositions(uneven),[8.5,75.75,139.75,214.25]);
assert.deepEqual(preview.rowPositions({...d,row_gaps:[null,2,null]}),[8.5,80.5,146.5,218.5]);
assert.deepEqual(preview.rowPositions({...d,row_gaps:[null,null,null]}),preview.rowPositions(d));
const unevenSvg=preview.sheetSvg(uneven);
assert(unevenSvg.includes('data-dim="row_gap_0"><rect class="dim-area gap-area" x="5" y="72.5" width="200" height="3.25"'));
assert(unevenSvg.includes('data-dim="row_gap_1"><line')||unevenSvg.includes('class="dim-target measure" data-dim="row_gap_1"'));
assert(unevenSvg.includes('class="dim-area field-area" x="180" y="214.25" width="25" height="17"'));
assert(!/NaN|Infinity|width="-|height="-/.test(unevenSvg));
assert.equal(preview.effectiveGap(uneven,1),0);
assert.equal(preview.effectiveGap(d,1),8);
assert.equal(preview.fmt('offset_x',-1.5),'-1,5 mm');
assert.equal(preview.fmt('rows',4),'4');

class El {
    constructor(key=null,classes=[],parent=null) {
        this.dataset=key?{dim:key}:{};
        this.attrs={};this.hidden=false;this.parentElement=parent;
        this.classes=new Set(classes);
        this.classList={contains:k=>this.classes.has(k),toggle:(k,on)=>on?this.classes.add(k):this.classes.delete(k)};
    }
    setAttribute(k,v){this.attrs[k]=v;}
    closest(selector) {
        if(selector==='[data-dim]'&&this.dataset.dim)return this;
        if(selector==='.dim-field'&&this.classes.has('dim-field'))return this;
        if(selector==='.preview'&&this.classes.has('preview'))return this;
        if(selector==='#dim-clear'&&this.id==='dim-clear')return this;
        return this.parentElement?.closest(selector)||null;
    }
    getBoundingClientRect(){return {top:20,bottom:40,height:20};}
    scrollIntoView(){}
}
const fields=Object.fromEntries(keys.map(k=>[k,new El(k,['dim-field'])]));
const chip=Object.fromEntries(keys.map(k=>[k,new El(k,['dim-chip','preview'])]));
const shape=Object.fromEntries(keys.map(k=>[k,new El(k,['preview'])]));
const nodes=[...Object.values(fields),...Object.values(chip),...Object.values(shape)];
const hint=new El(null,[],new El()), clear=new El();clear.id='dim-clear';
const sheet=new El(),zoom=new El(),listeners={};
const selectors={'#sheet':sheet,'#sheet-detail':zoom,'#dim-hint':hint,'#dim-clear':clear,
    '#sheet-dimensions':new El(),'#detail-dimensions':new El(),'#row-gap-dimensions':new El(),'.columns>aside':new El()};
const vals=keys.map(k=>{const el=new El();el.dataset.dimValue=k;return el;});
const root={
    querySelector:s=>selectors[s]||fields[s.replace('#f_','')],
    querySelectorAll:s=>s==='[data-dim]'?nodes:vals,
    addEventListener:(k,fn)=>listeners[k]=fn,
};
global.innerWidth=1200;global.innerHeight=800;
const ui=preview.mount(root);
ui.render(d);
const ev=(type,target,relatedTarget=null,opts={})=>listeners[type]({target,relatedTarget,pointerType:'mouse',...opts});
const active=k=>{for(const node of nodes)assert.equal(node.classList.contains('dim-active'),node.dataset.dim===k,JSON.stringify(node.dataset));};
for(const key of keys){
    ev('pointerover',fields[key]);active(key);assert(hint.textContent.includes(preview.metaFor(key)[0]));
    ev('pointerout',fields[key]);active(null);
    ev('pointerover',shape[key]);active(key);
    ev('pointerout',shape[key]);active(null);
}
ev('focusin',fields.offset_x);active('offset_x');
ui.render(shifted);active('offset_x');assert(hint.textContent.includes('-1,5 mm'));
ev('focusout',fields.offset_x);active(null);
ev('pointerover',chip.pitch_y,null,{pointerType:'touch'});active(null);
ev('click',chip.pitch_y);active('pitch_y');
assert.equal(clear.hidden,false);
ev('pointerover',fields.left);active('left');
ev('pointerout',fields.left);active('pitch_y');
ev('click',clear);active(null);assert.equal(clear.hidden,true);
ev('click',fields.font_h);active('font_h');
ev('keydown',fields.font_h,null,{key:'Escape'});active(null);
ui.render(null);assert.equal(sheet.innerHTML,'');
ui.render(d);assert(sheet.innerHTML.includes('field-area'));
ui.render(uneven);
ev('pointerover',fields.row_gap_0);active('row_gap_0');assert(hint.textContent.includes('3,25 mm'));
ev('pointerout',fields.row_gap_0);active(null);
ev('pointerover',shape.row_gap_1);active('row_gap_1');assert(hint.textContent.includes('0 mm'));
ev('pointerout',shape.row_gap_1);active(null);
ev('click',chip.row_gap_2);active('row_gap_2');
ui.render({...d,rows:2,row_gaps:[5]});active(null);
assert(!selectors['#row-gap-dimensions'].innerHTML.includes('row_gap_2'));
ui.render({...d,rows:1,row_gaps:[]});assert(selectors['#row-gap-dimensions'].hidden);
console.log('PASS: all base and row-gap parameters, both hover directions, independent row positions, zero/null gaps, keyboard, touch selection, redraw, clear');
