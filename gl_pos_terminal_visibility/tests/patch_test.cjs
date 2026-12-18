/* Lightweight integration test of the addon patch. Does not require Odoo.
   Uses mocked Owl hooks and POS objects; the real Odoo deployment must be
   tested separately. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const src = path.resolve(__dirname, "../static/src/js");
const policy = fs.readFileSync(path.join(src,"visibility_policy.js"),"utf8")
    .replace(/\bexport function/g,"function");
const addon = fs.readFileSync(path.join(src,"terminal_visibility.js"),"utf8")
    .replace(/^import\s+[\s\S]*?;\n/gm,"");

const notices = [], dialogs = [], storage = new Map();
const notification = { add: (message) => notices.push(message) };
const pos = {
    config: {id: 20, company_id: {id: 2}, payment_method_ids: [
        Object.freeze({id: 2,type:"bank",sequence:0,use_payment_terminal:"mollie"}),
        Object.freeze({id: 1,type:"cash",sequence:1}),
        Object.freeze({id: 3,type:"bank",sequence:2,payment_method_type:"terminal"})
    ]},
    cashier: {_role:"basic"}, order: {payment_ids: []},
    getOrder(){ return this.order; },
};
Object.freeze(pos.config.payment_method_ids);
let nativeCalls = 0, resets = 0;
class Component {}
class Navbar {
    setup(){this.pos = pos;this.notification = notification;}
}
class PaymentScreen {
    setup(){
        this.pos = pos;
        this.payment_methods_from_config = pos.config.payment_method_ids.slice();
        this.notification = notification;
        this.numberBuffer = {reset:()=>resets++};
    }
    get paymentLines(){return pos.order.payment_ids;}
    updateSelectedPaymentline(){nativeCalls++;return "native";}
}
// Model the super resolution of Odoo's patch API.
function patch(target, extension) {
    const skeleton = Object.create(Object.getPrototypeOf(target));
    for (const key of Reflect.ownKeys(extension)) {
        const previous = Object.getOwnPropertyDescriptor(target,key);
        if (previous) Object.defineProperty(skeleton,key,previous);
        Object.defineProperty(target,key,Object.getOwnPropertyDescriptor(extension,key));
    }
    Object.setPrototypeOf(extension,skeleton);
}
const context = {
    Component, Navbar, PaymentScreen, patch, Dialog:class {},
    reactive: x=>x, useState: x=>x, useService: ()=>notification,
    useOwnedDialogs: ()=> (...args)=> dialogs.push(args),
    localStorage: {getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},
    odoo: {info:{db:"test"}}
};
vm.createContext(context);
vm.runInContext(policy+"\n"+addon,context);
const n = new Navbar(), p = new PaymentScreen();
n.setup();p.setup();
assert(n.glHasPaymentTerminals);
assert(p.glTerminalIsVisible(pos.config.payment_method_ids[0]));
n.glOpenTerminalVisibility();
assert.equal(dialogs.length,1);
const [DialogClass, props] = dialogs[0];
let closed = false;
const dialog = new DialogClass();
dialog.props = {...props,close:()=>closed=true};
dialog.setup();
dialog.toggle(2);
assert(dialog.canSave);
assert(p.glTerminalIsVisible(pos.config.payment_method_ids[0])); // draft hasn't saved
dialog.save();
assert(closed);
assert(!p.glTerminalIsVisible(pos.config.payment_method_ids[0]));
assert(p.glTerminalIsVisible(pos.config.payment_method_ids[1]));
assert.equal(storage.size,1);
assert.deepEqual(JSON.parse([...storage.values()][0]),[2]);
assert.deepEqual(p.payment_methods_from_config.map(m=>m.id),[2,1,3]); // core list untouched
assert.equal(p.updateSelectedPaymentline(),undefined);
assert.equal(resets,1);
assert.equal(nativeCalls,0);
pos.order.payment_ids.push({paid:false});
assert.equal(p.updateSelectedPaymentline(),"native"); // existing line unchanged
n.glOpenTerminalVisibility();
assert.equal(dialogs.length,1); // can't open during a payment
pos.order.payment_ids.length=0;
n.glOpenTerminalVisibility();
const again = new dialogs[1][0]();
again.props = {...dialogs[1][1],close:()=>{}};
again.setup();
again.showAll();
pos.paymentTerminalInProgress=true;
again.save();
assert(!p.glTerminalIsVisible(pos.config.payment_method_ids[0])); // save guard
pos.paymentTerminalInProgress=false;
again.save();
assert(p.glTerminalIsVisible(pos.config.payment_method_ids[0]));
assert.equal(p.updateSelectedPaymentline(),"native");
assert.equal(nativeCalls,2);
assert.deepEqual(JSON.parse([...storage.values()][0]),[]);
assert.deepEqual(pos.config.payment_method_ids.map(m=>m.id),[2,1,3]);
console.log("POS mock patch tests passed: menu, draft/save, existing payment, restore, default guard");
