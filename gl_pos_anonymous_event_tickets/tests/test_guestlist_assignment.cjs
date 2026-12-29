// Standalone mock of POS ticket selection; run with Node.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
class ProductScreen {
    async addProductToOrder(product) {
        this.nativeCalls++;
        if (product.event_id && !this.cancel) {
            for (let i=0; i<this.qty; i++) {
                const reg = {id: `new${i}`, event_id: product.event_id, pos_order_line_id: {price_unit: 10},
                    update(vals) { Object.assign(this, vals); }};
                this.order.lines[0].event_registration_ids.push(reg);
            }
        }
        return 'native';
    }
}
const old = Object.getOwnPropertyDescriptors(ProductScreen.prototype);
const base = Object.create(Object.getPrototypeOf(ProductScreen.prototype));
Object.defineProperties(base, old);
const patch = (proto, ext) => { Object.setPrototypeOf(ext, base); Object.defineProperties(proto, Object.getOwnPropertyDescriptors(ext)); };
const makeAwaitable = async (dialog, Popup, props) => {
    dialog.prompts.push(props);
    const selected = dialog.answers.shift();
    return props.list.find(x => x.id === selected)?.item;
};
const source = fs.readFileSync(path.join(__dirname,'../static/src/js/guestlist_assignment.js'),'utf8').replace(/^import .*;\s*$/gm,'');
vm.runInNewContext(source,{patch,ProductScreen,makeAwaitable,SelectionPopup:class {},Set,Array,Error});
async function scenario(opts={}) {
    const x = new ProductScreen();
    const event = {id: 5};
    const existing = opts.existing || [];
    x.order={lines:[{event_registration_ids: existing}]};
    x.qty=opts.qty ?? 2; x.nativeCalls=0; x.cancel=opts.cancel;
    x.dialog={answers:opts.answers || [],prompts:[]}; x.warnings=[];
    x.notification={add: (msg) => x.warnings.push(msg)};
    x.pos={config:{id:1,gl_anonymous_event_tickets:opts.enabled!==false},getOrder:()=>x.order,
        data:{call:async()=>{if(opts.offline)throw Error('offline');return opts.candidates ?? [{id:12,name:'Gast',category:'VVK',remaining:2}];}},
        models:{'pos.order':{getAll:()=>[x.order]}}};
    assert.equal(await x.addProductToOrder(opts.nonEvent?{}:{event_id:event}),'native');
    assert.equal(x.nativeCalls,1);
    return x;
}
(async()=>{
    let x=await scenario({answers:[12,12]}); assert.equal(x.dialog.prompts.length,2); assert.equal(x.order.lines[0].event_registration_ids[1].gl_guestlist_ref,12);
    x=await scenario({answers:[12,0]}); assert.equal(x.order.lines[0].event_registration_ids[0].gl_guestlist_ref,12); assert.equal(x.order.lines[0].event_registration_ids[1].gl_guestlist_ref,undefined);
    x=await scenario({enabled:false}); assert.equal(x.dialog.prompts.length,0);
    x=await scenario({candidates:[]}); assert.equal(x.dialog.prompts.length,0);
    x=await scenario({cancel:true}); assert.equal(x.dialog.prompts.length,0);
    x=await scenario({offline:true}); assert.equal(x.dialog.prompts.length,0); assert.equal(x.warnings.length,1);
    x=await scenario({answers:[12,12],existing:[{id:'prior',gl_guestlist_ref:12,isSynced:false}]}); assert.equal(x.dialog.prompts.length,1);
    x=await scenario({nonEvent:true}); assert.equal(x.dialog.prompts.length,0);
    console.log('8 guestlist selection scenarios passed.');
})().catch(err=>{console.error(err); process.exitCode=1;});
