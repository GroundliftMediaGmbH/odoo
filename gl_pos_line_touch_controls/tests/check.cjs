// Run: node tests/check.cjs [path to Odoo 19 order_summary.js]
// The optional path executes the actual upstream implementation against mock
// POS records. No browser, Odoo database, or TSE is needed by these tests.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function patch(proto, extension) {
    const parent = Object.create(Object.getPrototypeOf(proto));
    for (const key of Reflect.ownKeys(extension)) {
        const desc = Object.getOwnPropertyDescriptor(proto, key);
        if (desc) Object.defineProperty(parent, key, desc);
    }
    Object.setPrototypeOf(extension, parent);
    Object.defineProperties(proto, Object.getOwnPropertyDescriptors(extension));
}

let nativeDialogCalls = 0;
const ctx = {
    patch, Component: class {}, Orderline: class {}, OrderDisplay: class {},
    AlertDialog: class {}, NumberPopup: class {}, _t: (s) => s, parseFloat,
    makeAwaitable: async () => { nativeDialogCalls++; return null; },
};
vm.createContext(ctx);
if (process.argv[2]) {
    const core = fs.readFileSync(process.argv[2], "utf8")
        .replace(/^import .*;\s*$/gm, "")
        .replace("export class OrderSummary", "class OrderSummary");
    vm.runInContext(core + "\nthis.OrderSummary = OrderSummary;", ctx);
} else {
    // Minimal native-contract fixture. For additional confidence run against
    // the actual Odoo 19 source as documented above.
    ctx.OrderSummary = class {
        get currentOrder() { return this.pos.getOrder(); }
        async updateSelectedOrderline({ buffer, key }) {
            const line = this.currentOrder.getSelectedOrderline();
            if (line.isTipLine()) {
                if (key === "Backspace") this._setValue("remove");
                return;
            }
            if (this.pos.numpadMode === "quantity" && this.pos.disallowLineQuantityChange()) {
                await this._showDecreaseQuantityPopup();
                if (line.getQuantity() === 0) this._setValue("remove");
                return;
            }
            this._setValue(buffer === null ? "remove" : buffer);
        }
        _setValue(value) {
            const line = this.currentOrder.getSelectedOrderline();
            if (value === "remove") this.currentOrder.removeOrderline(line);
            else line.setQuantity(value);
        }
        async _showDecreaseQuantityPopup() { nativeDialogCalls++; }
        async updateQuantityNumber(qty) {
            const line = this.currentOrder.getSelectedOrderline();
            const saved = line.uiState.savedQuantity;
            if (qty >= line.getQuantity() || qty >= saved) line.setQuantity(qty);
            else {
                const offset = this.getNewLine();
                offset.setQuantity(qty - saved);
                line.setQuantity(saved);
            }
            return true;
        }
        getNewLine() {
            const line = this.currentOrder.getSelectedOrderline();
            return this.currentOrder.lines.find((item) => item.uuid === line.uiState.decreaseLineUuid);
        }
    };
}
const patchCode = fs.readFileSync(path.join(__dirname, "../static/src/js/order_summary.js"), "utf8")
    .replace(/^import .*;\s*$/gm, "");
vm.runInContext(patchCode, ctx);

function fixture({ restricted = true, saved = 0, id = "local-id", qty = 3, offset = null, prepared = false } = {}) {
    const summary = new ctx.OrderSummary();
    const order = {
        uuid: "order", finalized: false, lines: [], last_order_preparation_change: { lines: prepared ? { line: {uuid:"line"} } : {} },
        getSelectedOrderline() { return this.selected; },
        assertEditable() { assert.equal(this.finalized, false); },
        removeOrderline(line) { this.lines = this.lines.filter((l) => l !== line); this.selected = this.lines[0]; },
    };
    const product = { tracking:"none" };
    const make = (uuid, q, i, savedQuantity) => ({
        uuid, id: i, order_id: order, product_id: product, qty: q,
        uiState: { savedQuantity },
        getQuantity() { return this.qty; },
        setQuantity(v) { this.qty = Number(v); return true; },
        isTipLine() { return false; }, isGlobalDiscountLine() { return false; },
    });
    const target = make("line", qty, id, saved);
    const other = make("other", 7, "other-id", 0);
    order.lines.push(target, other);
    if (offset !== null) {
        const decrease = make("decrease", offset, "decrease-id", 0);
        target.uiState.decreaseLineUuid = decrease.uuid;
        order.lines.push(decrease);
    }
    order.selected = other;
    summary.pos = {
        selectedOrder: order, numpadMode: "price", getOrder: () => order,
        selectOrderLine: (o,l) => { o.selected = l; },
        disallowLineQuantityChange: () => restricted,
        restrictLineDiscountChange: () => false, restrictLinePriceChange: () => false,
    };
    summary.numberBuffer = {reset() {}, state: {}};
    summary.dialog = {add() { throw new Error("unexpected alert"); }};
    return {summary,order,target,other};
}

(async () => {
    for (const restricted of [true,false]) {
        for (const id of ["local-id", 813]) {
            const {summary,order,target,other} = fixture({restricted,id});
            nativeDialogCalls = 0;
            await summary.glTouchChangeLine(target,"plus");
            assert.equal(target.qty,4);
            assert.equal(other.qty,7);
            assert.equal(summary.pos.numpadMode,"quantity");
            await summary.glTouchChangeLine(target,"minus");
            assert.equal(target.qty,3);
            // Simulate ordinary keypad input: still uses native dialog when restricted.
            if (restricted) {
                await summary.updateSelectedOrderline({buffer:"4",key:"4"});
                assert.equal(nativeDialogCalls,1);
                assert.equal(target.qty,3);
            }
            const before = nativeDialogCalls;
            await summary.glTouchChangeLine(target,"remove");
            assert.equal(order.lines.includes(target),false);
            assert.equal(nativeDialogCalls,before);
        }
    }
    {
        const {summary,order,target} = fixture({qty:1});
        await summary.glTouchChangeLine(target,"minus");
        assert.equal(order.lines.includes(target),false);
    }
    {
        const {summary,target,order} = fixture({id:9,saved:5,qty:5,offset:-1});
        const effective = () => target.qty + order.lines.find((l)=>l.uuid==="decrease").qty;
        nativeDialogCalls = 0;
        assert.equal(effective(),4);
        await summary.glTouchChangeLine(target,"minus");
        assert.equal(effective(),3);
        await summary.glTouchChangeLine(target,"plus");
        assert.equal(effective(),4);
        await summary.glTouchChangeLine(target,"minus");
        assert.equal(effective(),3);
        await summary.glTouchChangeLine(target,"remove");
        assert.equal(effective(),0);
        assert.equal(order.lines.includes(target),true); // saved audit trail
        assert.equal(nativeDialogCalls,0);
    }
    {
        const {summary,target} = fixture({prepared:true});
        nativeDialogCalls = 0;
        await summary.glTouchChangeLine(target,"plus");
        assert.equal(nativeDialogCalls,1);
        assert.equal(target.qty,3);
    }
    {
        const {summary,target} = fixture();
        target.event_ticket_id = {id: 3};
        nativeDialogCalls = 0;
        await summary.glTouchChangeLine(target,"plus");
        assert.equal(target.qty,3);
        assert.equal(nativeDialogCalls,0);
    }
    {
        const {summary,target,order} = fixture();
        order.finalized = true;
        await summary.glTouchChangeLine(target,"remove");
        assert.equal(order.lines.includes(target),true);
    }
    console.log("PASS: direct quantities, synced drafts, keypad, removal, saved decrease lines, protected lines");
})().catch((e) => {console.error(e); process.exitCode = 1;});
