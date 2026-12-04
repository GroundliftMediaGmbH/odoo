/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { RPCError } from "@web/core/network/rpc";

export class GlInventoryReceiptField extends Component {
    static template = "gl_inventory_overview.ReceiptField";
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({ value: "0", busy: false, uncertain: false });
        this.token = null;
    }
    get enabled() {
        return Boolean(this.props.record.resId && this.props.record.data.active);
    }
    onInput(ev) {
        if (!this.state.busy && !this.state.uncertain) {
            this.state.value = ev.target.value;
        }
    }
    onFocus(ev) {
        ev.target.select();
    }
    async onKeydown(ev) {
        // Never allow list navigation to interpret Enter as opening the product form.
        if (ev.key === "Escape" && !this.state.busy && !this.state.uncertain) {
            ev.preventDefault();
            this.state.value = "0";
            ev.target.value = "0";
            return;
        }
        if (ev.key !== "Enter" || ev.isComposing) {
            return;
        }
        ev.preventDefault();
        if (!this.enabled || this.state.busy || ev.repeat) {
            return;
        }
        const raw = this.state.value.trim();
        if (!raw || /^0(?:[.,]0+)?$/.test(raw)) {
            this.state.value = "0";
            return;
        }
        // Accept German decimal comma and decimal dot, not thousands separators.
        const qty = Number(raw.replace(",", "."));
        if (!/^\d+(?:[.,]\d+)?$/.test(raw) || !Number.isFinite(qty) || qty <= 0 || qty > 1e12) {
            this.notification.add("Bitte eine positive Liefermenge ohne Tausendertrennzeichen eingeben.", {type: "warning"});
            return;
        }
        this.state.busy = true;
        const record = this.props.record;
        try {
            this.token ||= globalThis.crypto.randomUUID();
            await this.orm.call("gl.inventory.line", "action_inline_receive", [[record.resId], qty, this.token], {context: record.context});
        } catch (error) {
            // A server-side error rolls back the booking; a lost connection may not.
            if (error instanceof RPCError) {
                this.state.uncertain = false;
                this.token = null;
                throw error;
            }
            this.state.uncertain = true;
            this.notification.add("Buchungsstatus unklar. Dieselbe Eingabe mit Enter erneut prüfen; nicht nochmals als neue Lieferung erfassen.", {type: "warning", sticky: true});
            return;
        } finally {
            this.state.busy = false;
        }
        this.state.uncertain = false;
        this.state.value = "0";
        this.token = null;
        this.state.busy = true;
        try {
            await record.load();
        } catch {
            // The booking has already succeeded. Never re-send it because a refresh failed.
            this.notification.add("Lieferung gebucht. Bitte die Liste über Aktualisieren neu laden.", {type: "warning", sticky: true});
        } finally {
            this.state.busy = false;
        }
    }
}

registry.category("fields").add("gl_inventory_receipt", {
    component: GlInventoryReceiptField,
    supportedTypes: ["float"],
});
