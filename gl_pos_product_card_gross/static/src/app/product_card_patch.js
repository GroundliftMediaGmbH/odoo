/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { formatCurrency } from "@web/core/currency";
import { ProductCard } from "@point_of_sale/app/components/product_card/product_card";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { EventConfiguratorPopup } from "@pos_event/app/components/popup/event_configurator_popup/event_configurator_popup";
import { cardPrice, isTicketProduct, ticketGrossUnit } from "./card_price";

// Optional prop, supplied only on the main product screen. Other uses of
// ProductCard (e.g. combo configurator) retain their original appearance.
patch(ProductCard, {
    props: { ...ProductCard.props, glGrossCard: { type: Object, optional: true } },
});

function priceContext(pos, order) {
    const config = pos.config;
    return {
        currency: config.currency_id,
        pricelist: order ? order.pricelist_id : config.pricelist_id,
        fiscalPosition: order ? order.fiscal_position_id : config.default_fiscal_position_id,
    };
}

// Use a unique full sentence fragment rather than overriding the globally
// ambiguous Odoo translation of "left" (direction vs. remaining).
function remainingSeatsLabel(quantity) {
    return _t("%s tickets remaining", quantity);
}

patch(ProductCard.prototype, {
    glRemainingSeatsLabel(quantity) {
        return remainingSeatsLabel(quantity);
    },
});

const warnedTickets = new Set();
patch(EventConfiguratorPopup.prototype, {
    glRemainingSeatsLabel(quantity) {
        return remainingSeatsLabel(quantity);
    },
    glTicketGrossLabel(ticket) {
        try {
            const context = priceContext(this.pos, this.pos.getOrder());
            return formatCurrency(ticketGrossUnit(ticket, context), context.currency.id);
        } catch (error) {
            if (!warnedTickets.has(ticket.id)) {
                warnedTickets.add(ticket.id);
                console.warn("[GROUNDLIFT POS] Gross ticket price unavailable:", ticket.id, error);
            }
            // Never silently present the NET amount as if it were the gross.
            return "—";
        }
    },
});

const warnedProducts = new Set();
patch(ProductScreen.prototype, {
    glGrossCardData(product) {
        const ticket = isTicketProduct(product);
        const data = { ticket, label: "—" };
        try {
            const order = this.currentOrder;
            const context = priceContext(this.pos, order);
            const currency = context.currency;
            const result = cardPrice(product, context);
            if (result) {
                const formatted = formatCurrency(result.amount, currency.id);
                data.label = result.kind === "from" ? `ab ${formatted}` :
                    result.kind === "base" ? `Basis ${formatted}` : formatted;
            }
        } catch (error) {
            // A malformed product must not prevent the entire POS from rendering.
            if (!warnedProducts.has(product.id)) {
                warnedProducts.add(product.id);
                console.warn("[GROUNDLIFT POS] Gross card price unavailable:", product.id, error);
            }
        }
        return data;
    },
});
