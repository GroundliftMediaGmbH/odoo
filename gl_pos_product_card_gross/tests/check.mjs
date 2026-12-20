// Standalone smoke tests for the display logic; no Odoo runtime required.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
const src = await readFile(new URL('../static/src/app/card_price.js', import.meta.url), 'utf8');
const {cardPrice, isTicketProduct, ticketGrossUnit} = await import('data:text/javascript;base64,' + Buffer.from(src).toString('base64'));
const currency = {round: n => Math.round((n + Number.EPSILON) * 100) / 100};
const fiscalPosition = {rate: .07};
const context = {currency, pricelist: false, fiscalPosition: false};
function item(net, tax = .19, included = false, event = false) {
    const tmpl = {isConfigurable: () => false, isCombo: () => false};
    const variant = {product_tmpl_id: tmpl, lst_price: net, service_tracking: event ? 'event' : 'no',
        getPrice(list, qty, extra, recurring, v) {
            assert.equal(qty, 1); assert.equal(v, variant);
            return (net + extra) * (list?.factor ?? 1);
        },
        getTaxDetails({overridedValues: vals}) {
            return {total_included: included ? vals.price : vals.price * (1 + (vals.fiscalPosition?.rate ?? tax))};
        }
    };
    tmpl.product_variant_ids = [variant];
    return tmpl;
}
for (const gross of [3.6, 3, 4.5, .7, 0]) {
    assert.deepEqual(cardPrice(item(gross / 1.19), context), {amount:gross, kind:'fixed'});
}
assert.equal(cardPrice(item(3.6, .19, true), context).amount, 3.6);
assert.equal(cardPrice(item(10), {...context, pricelist:{factor:.8}}).amount, 9.52);
assert.equal(cardPrice(item(10), {...context, fiscalPosition}).amount, 10.7);
const product_id = item(10, .19, false, true).product_variant_ids[0];
const event = {event_id:{event_ticket_ids:[{product_id,price:20},{product_id,price:30}]}};
assert.deepEqual(cardPrice(event, context), {amount:23.8,kind:'from'});
assert.deepEqual(cardPrice({event_id:{event_ticket_ids:[{product_id,price:0}]}}, context), {amount:0,kind:'fixed'});
assert.equal(cardPrice({event_id:{event_ticket_ids:[]}}, context), null);
assert.equal(isTicketProduct(event), true);
assert.equal(isTicketProduct({pos_categ_ids:[{name:'Abendkasse',parent_id:{name:'Veranstaltungen'}}]}),true);
assert.equal(isTicketProduct({pos_categ_ids:[{name:'Kino'}]}),true);
assert.equal(isTicketProduct({pos_categ_ids:[{name:'Bier'}]}),false);
const combo = {isCombo:()=>true,getComboTaxDetails:()=>({total_included:9.99})};
assert.deepEqual(cardPrice(combo,context), {amount:9.99,kind:'base'});
const configurable = item(5); configurable.isConfigurable=()=>true;
assert.deepEqual(cardPrice(configurable,context), {amount:5.95,kind:'base'});
// The event popup now uses exactly the same function as event cards.
assert.equal(ticketGrossUnit({product_id,price:20}, context),23.8);
assert.equal(ticketGrossUnit({product_id,price:20}, {...context,fiscalPosition}),21.4);
assert.equal(ticketGrossUnit({product_id,price:20}, {...context,pricelist:{factor:.8}}),19.04);
assert.equal(ticketGrossUnit({product_id,price:0}, context),0);
const alreadyGross = item(12,.07,true,true).product_variant_ids[0];
assert.equal(ticketGrossUnit({product_id:alreadyGross,price:12},context),12);
const tax7 = item(10,.07,false,true).product_variant_ids[0];
assert.equal(ticketGrossUnit({product_id:tax7,price:20},context),21.4);
const currencyProduct = item(10).product_variant_ids[0];
currencyProduct.getTaxDetails = () => ({total_included:5,total_included_currency:11.90});
assert.equal(ticketGrossUnit({product_id:currencyProduct,price:10},context),11.90);
assert.throws(()=>ticketGrossUnit({product_id,price:undefined},context));
console.log('PASS: display-logic cases (mocked Odoo APIs).');
