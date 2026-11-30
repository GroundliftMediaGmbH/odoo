/** @odoo-module **/

import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import { patch } from "@web/core/utils/patch";

patch(OrderSummary.prototype, {
    glTouchLineAvailable(line) {
        const order = this.currentOrder;
        return Boolean(order && !order.finalized && line?.order_id?.uuid === order.uuid &&
            !line.combo_parent_id && order.lines.some((item) => item.uuid === line.uuid));
    },

    glTouchQuantityAllowed(line) {
        // Event registrations, rewards, tips and returns have their own workflows.
        return this.glTouchLineAvailable(line) &&
            !line.event_ticket_id && !line.event_registration_ids?.length &&
            !line.is_reward_line && !line.isTipLine() && !line.isGlobalDiscountLine() &&
            !line.refunded_orderline_id && !line.order_id.isRefund &&
            !line.order_id.preset_id?.is_return && line.getQuantity() > 0 &&
            line.product_id?.tracking !== "serial";
    },

    glTouchStopPointer() {
        // The XML .stop modifier prevents Orderline's native timed press hook
        // from selecting/deselecting the line or opening its long-press editor.
    },

    async glTouchChangeLine(line, action) {
        if (!this.glTouchLineAvailable(line) ||
            (action !== "remove" && !this.glTouchQuantityAllowed(line))) {
            return;
        }
        if (!["plus", "minus", "remove"].includes(action)) {
            return;
        }
        // Resolve the current record by UUID; never modify another selected line.
        const order = this.currentOrder;
        const target = order.lines.find((item) => item.uuid === line.uuid);
        if (!target || this.glTouchActionPending) {
            return;
        }
        order.assertEditable();
        const quantity = target.getQuantity();
        const nextQuantity = action === "plus" ? quantity + 1 : Math.max(0, quantity - 1);
        const remove = action === "remove" || (action === "minus" && nextQuantity === 0);
        // Restricted cashier roles use Odoo's own quantity dialog instead of
        // bypassing its cancellation / audit / preparation workflow.
        const restricted = this.pos.disallowLineQuantityChange();
        if (restricted) {
            this.glTouchActionPending = true;
        }
        this.numberBuffer.reset();
        this.pos.selectOrderLine(order, target);
        try {
            // Call the same entry point as the numeric keypad. This retains
            // extension hooks (e.g. restaurant sync) and price recomputation.
            // A numeric value avoids locale-dependent decimal parsing.
            await this.updateSelectedOrderline({
                buffer: remove ? null : nextQuantity,
                key: remove ? "Backspace" : "1",
            });
        } finally {
            if (restricted) {
                this.glTouchActionPending = false;
            }
        }
    },
});
