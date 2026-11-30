/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { formatCurrency } from "@web/core/currency";
import { ProductCard } from "@point_of_sale/app/components/product_card/product_card";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { cardPrice, isTicketProduct } from "./card_price";

// Optional prop, supplied only on the main product screen. Other uses of
// ProductCard (e.g. combo configurator) retain their original appearance.
patch(ProductCard, {
    props: { ...ProductCard.props, glGrossCard: { type: Object, optional: true } },
});

const warnedProducts = new Set();
patch(ProductScreen.prototype, {
    glGrossCardData(product) {
        const ticket = isTicketProduct(product);
        const data = { ticket, label: "—" };
        try {
            const order = this.currentOrder;
            const config = this.pos.config;
            const currency = config.currency_id;
            const result = cardPrice(product, {
                currency,
                pricelist: order ? order.pricelist_id : config.pricelist_id,
                fiscalPosition: order ? order.fiscal_position_id : config.default_fiscal_position_id,
            });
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
