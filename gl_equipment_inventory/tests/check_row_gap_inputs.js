/* Exercise the actual form helpers without a running Odoo or browser. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../static/src/labels.js'),'utf8');
const helpers=source.slice(source.indexOf('    function syncRowGapInputs('),source.indexOf('    function snapshot()'));
const base={cols:8,rows:4,left:5,top:8.5,pitch_x:25,pitch_y:72,label_w:25,label_h:64,
    field_x:0,field_y:0,field_w:25,field_h:17,offset_x:0,offset_y:0,inset:.75,bar_h:8,font_h:2.4};
const fields={};
for(const [key,value] of Object.entries(base)) fields['f_'+key]={value:String(value),min:'-30',max:'297'};
fields['row-gap-section']={};
fields['row-gap-standard']={};
let inputs=[];
fields['row-gap-fields']={
    querySelectorAll:()=>inputs,
    set innerHTML(markup){
        for(const field of inputs)delete fields[field.id];
        inputs=Array.from(markup.matchAll(/id="(f_row_gap_\d+)" value="([^"]*)"/g),m=>{
            const f={id:m[1],value:m[2],validity:{badInput:false}};
            fields[f.id]=f;return f;
        });
    },
};
const ctx={keys:Object.keys(base),$:id=>fields[id],esc:String,renderedGapCount:-1};
vm.createContext(ctx);vm.runInContext(helpers,ctx);
const read=()=>JSON.parse(JSON.stringify(ctx.readLayout()));
ctx.syncRowGapInputs(base);
assert.equal(inputs.length,3);
assert.equal(inputs[0].placeholder,'8');
assert.deepEqual(read().row_gaps,[null,null,null]);
inputs[0].value='3.25';inputs[1].value='0';
assert.deepEqual(read().row_gaps,[3.25,0,null]);
fields.f_pitch_y.value='73';ctx.syncRowGapInputs();
assert.equal(inputs[2].placeholder,'9');
assert.deepEqual(read().row_gaps,[3.25,0,null]);
fields.f_rows.value='5';ctx.syncRowGapInputs();
assert.equal(inputs.length,4);
assert.deepEqual(read().row_gaps,[3.25,0,null,null]);
fields.f_rows.value='2';ctx.syncRowGapInputs();
assert.deepEqual(read().row_gaps,[3.25]);
fields.f_rows.value='4';ctx.syncRowGapInputs({...base,row_gaps:[null,0,9.5]});
assert.deepEqual(read().row_gaps,[null,0,9.5]);
inputs[2].value='-1';assert.throws(()=>read(),/0–297/);
inputs[2].value='';inputs[2].validity.badInput=true;assert.throws(()=>read(),/gültige Zeilenabstände/);
fields.f_rows.value='1';ctx.syncRowGapInputs();
assert.deepEqual(read().row_gaps,[]);
assert.equal(fields['row-gap-section'].hidden,true);
console.log('PASS: default values, custom/zero gaps, resizing, preset load, invalid input and single row');
