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
            !line.order_id.preset_id?.is_return && Number.isFinite(line.getQuantity()) &&
            line.getQuantity() > 0 &&
            line.product_id?.tracking !== "serial";
    },

    glTouchStopPointer() {
        // The XML .stop modifier prevents Orderline's native timed press hook
        // from selecting/deselecting the line or opening its long-press editor.
    },

    glTouchCanSupplyQuantity(line) {
        // A numeric database ID or a nonzero savedQuantity is not a reason to
        // ask for the same quantity again. Odoo's updateQuantityNumber handles
        // saved quantities through its native cancellation/decrease lines.
        // Leave complex products and preparation/kitchen lines to Odoo's
        // original dialogs.
        const prep = line?.order_id?.last_order_preparation_change?.lines || {};
        const saved = line?.uiState?.savedQuantity;
        const decreaseUuid = line?.uiState?.decreaseLineUuid;
        const decrease = decreaseUuid && line.order_id.lines.find((item) => item.uuid === decreaseUuid);
        return this.glTouchQuantityAllowed(line) &&
            !line.combo_line_ids?.length && !line.gift_code &&
            !line._e_wallet_program_id && !line.getEWalletGiftCardProgramType?.() &&
            line.product_id?.tracking === "none" &&
            Number.isFinite(saved) && saved >= 0 &&
            (!decreaseUuid || (decrease && decrease.product_id === line.product_id &&
                Number.isFinite(decrease.getQuantity()) && decrease.getQuantity() <= 0)) &&
            !Object.entries(prep).some(([key, value]) =>
                key === line.uuid || value?.uuid === line.uuid);
    },

    glTouchQuantityPlan(line, action) {
        const originalQuantity = line.getQuantity();
        const decrease = line.order_id.lines.find(
            (item) => item.uuid === line.uiState?.decreaseLineUuid
        );
        const offset = decrease?.getQuantity() || 0;
        const effectiveQuantity = Math.max(0, originalQuantity + offset);
        // Increasing the original line leaves any existing native cancellation
        // line intact. When going below savedQuantity the native method expects
        // the desired effective quantity instead of the original line quantity.
        let quantity;
        if (action === "plus") {
            quantity = originalQuantity + 1;
        } else if (action === "remove" || effectiveQuantity <= 1) {
            quantity = 0;
        } else if (originalQuantity - 1 >= line.uiState.savedQuantity) {
            quantity = originalQuantity - 1;
        } else {
            quantity = effectiveQuantity - 1;
        }
        return { originalQuantity, offset, quantity };
    },

    async _showDecreaseQuantityPopup(...args) {
        const request = this.glTouchQuantityRequest;
        if (!request) {
            return super._showDecreaseQuantityPopup(...args);
        }
        // Consume once, only for the selected order/line. Normal keyboard
        // actions and all other dialogs continue to use Odoo's implementation.
        this.glTouchQuantityRequest = null;
        const order = this.currentOrder;
        const line = order?.getSelectedOrderline();
        if (order?.uuid !== request.orderUuid || line?.uuid !== request.lineUuid) {
            return false;
        }
        if (!this.glTouchCanSupplyQuantity(line) ||
            typeof this.updateQuantityNumber !== "function" ||
            line.getQuantity() !== request.originalQuantity ||
            this.glTouchQuantityPlan(line, request.action).offset !== request.offset) {
            return super._showDecreaseQuantityPopup(...args);
        }
        // This is the same native method called after confirming NumberPopup.
        // Never disable disallowLineQuantityChange or call line.delete directly.
        this.numberBuffer.reset();
        return await this.updateQuantityNumber(request.quantity);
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
        this.glTouchActionPending = true;
        try {
            this.numberBuffer.reset();
            this.pos.selectOrderLine(order, target);
            // A touch action is always a quantity operation, even after the
            // cashier used the numeric keypad in price or discount mode.
            this.pos.numpadMode = "quantity";
            if (this.pos.disallowLineQuantityChange() &&
                this.glTouchCanSupplyQuantity(target)) {
                this.glTouchQuantityRequest = {
                    orderUuid: order.uuid,
                    lineUuid: target.uuid,
                    action,
                    ...this.glTouchQuantityPlan(target, action),
                };
            }
            // Keep the entire native update chain (restaurant, loyalty,
            // fiscalization, zero-quantity removal and other extensions).
            await this.updateSelectedOrderline({
                buffer: remove ? null : nextQuantity,
                key: remove ? "Backspace" : "1",
            });
        } finally {
            this.glTouchQuantityRequest = null;
            this.glTouchActionPending = false;
        }
    },
});
