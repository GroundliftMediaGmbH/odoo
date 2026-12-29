/** @odoo-module **/

// Pure display logic. Never create an order line or write any product/price field.
export function isTicketProduct(product) {
    if (product?.event_id || product?.service_tracking === "event") {
        return true;
    }
    // Also cover GROUNDLIFT's ordinary cinema / admission products and
    // generic event-ticket products displayed in the category grid.
    const names = /^(kino|kinotickets?|veranstaltungen|events?|tickets?|event[- ]tickets?|eintrittskarten)$/i;
    for (const category of product?.pos_categ_ids || []) {
        const seen = new Set();
        let current = category;
        while (current && !seen.has(current)) {
            seen.add(current);
            if (names.test((current.name || "").trim())) {
                return true;
            }
            current = current.parent_id;
        }
    }
    return false;
}

function grossUnit(product, context, priceExtra = 0) {
    const variant = product.product_tmpl_id ? product : product.product_variant_ids?.[0];
    const target = variant || product;
    const price = target.getPrice(context.pricelist, 1, priceExtra, false, variant || false);
    if (!Number.isFinite(price)) {
        throw new Error("Missing POS unit price");
    }
    const details = target.getTaxDetails({
        overridedValues: {
            price,
            pricelist: context.pricelist,
            fiscalPosition: context.fiscalPosition,
        },
    });
    return roundedGross(details, context);
}

function roundedGross(details, context) {
    const gross = details?.total_included_currency ?? details?.total_included;
    if (!Number.isFinite(gross)) {
        throw new Error("Missing POS gross tax total");
    }
    return context.currency.round(gross);
}

// Shared by the event card and its native ticket-selection dialog. Match the
// native pos_event price_extra and price-list computation; do not modify prices.
export function ticketGrossUnit(ticket, context) {
    if (!ticket?.product_id || !Number.isFinite(ticket.price) ||
        !Number.isFinite(ticket.product_id.lst_price)) {
        throw new Error("Missing event ticket price");
    }
    return grossUnit(ticket.product_id, context, ticket.price - ticket.product_id.lst_price);
}

export function cardPrice(product, context) {
    if (product.event_id) {
        // Odoo creates synthetic event templates, not sellable products. Use each
        // actual event ticket, matching pos_event's price_extra calculation.
        const tickets = (product.event_id.event_ticket_ids || []).filter(
            (ticket) => ticket.product_id?.service_tracking === "event"
        );
        const prices = tickets.map((ticket) => ticketGrossUnit(ticket, context));
        if (!prices.length) {
            return null;
        }
        const min = Math.min(...prices);
        return { amount: min, kind: prices.some((p) => p !== min) ? "from" : "fixed" };
    }
    if (product.isCombo?.()) {
        // Native Odoo combo estimator accounts for constituent product taxes.
        const details = product.getComboTaxDetails({
            overridedValues: { pricelist: context.pricelist, fiscalPosition: context.fiscalPosition },
        });
        return { amount: roundedGross(details, context), kind: "base" };
    }
    const amount = grossUnit(product, context);
    return { amount, kind: product.isConfigurable?.() ? "base" : "fixed" };
}
