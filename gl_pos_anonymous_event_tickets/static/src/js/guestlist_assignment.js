/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
// Make the upstream pos_event ProductScreen patch an explicit dependency.
import "@pos_event/app/screens/product_screen/product_screen";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { SelectionPopup } from "@point_of_sale/app/components/popups/selection_popup/selection_popup";

function registrations(order) {
    return (order?.lines || []).flatMap((line) => [...(line.event_registration_ids || [])]);
}

patch(ProductScreen.prototype, {
    async addProductToOrder(product) {
        if (!product.event_id || !this.pos.config.gl_anonymous_event_tickets) {
            return super.addProductToOrder(...arguments);
        }
        const order = this.pos.getOrder();
        const existing = new Set(registrations(order).map((reg) => reg.id));
        let candidates;
        try {
            // Fetch fresh reservations before the native ticket dialog. No
            // guest contact details are stored in the POS or sent with the sale.
            candidates = await this.pos.data.call("pos.config", "gl_guestlist_candidates", [
                this.pos.config.id, product.event_id.id,
            ]);
            if (!Array.isArray(candidates)) {
                throw new Error("Gästeliste nicht erreichbar");
            }
        } catch (error) {
            this.notification.add("Gästeliste nicht erreichbar. Ein Gästelistenverkauf muss später im Backend zugeordnet werden.", { type: "warning", sticky: true });
            return super.addProductToOrder(...arguments);
        }
        const result = await super.addProductToOrder(...arguments);
        const fresh = registrations(order).filter((reg) => !existing.has(reg.id)
            && reg.event_id?.id === product.event_id.id
            && reg.pos_order_line_id?.price_unit > 0
            && (reg.pos_order_line_id?.discount || 0) < 100);
        if (!fresh.length || !candidates.length || this.pos.getOrder() !== order) {
            return result;
        }
        // Reduce the server's available count by assignments held on this
        // device that have not yet been synchronized.
        const local = this.pos.models["pos.order"].getAll().flatMap(registrations);
        for (const candidate of candidates) {
            candidate.remaining -= local.filter((reg) => !reg.isSynced
                && reg.gl_guestlist_ref === candidate.id).length;
        }
        for (let i = 0; i < fresh.length; i++) {
            const reg = fresh[i];
            const available = candidates.filter((candidate) => candidate.remaining > 0);
            if (!available.length) {
                break;
            }
            const selection = await makeAwaitable(this.dialog, SelectionPopup, {
                title: `Ticket ${i + 1}/${fresh.length}: Gast von der Gästeliste?`,
                list: [
                    { id: 0, label: "Keine Gästeliste – reguläre Abendkasse", item: { id: 0 } },
                    ...available.map((candidate) => ({
                        id: candidate.id,
                        label: `${candidate.name} – ${candidate.remaining} offen`,
                        description: candidate.category,
                        item: candidate,
                    })),
                ],
            });
            if (!selection) {
                // No hidden assumptions: closing the picker leaves the ticket
                // unassigned and warns the cashier how to correct it.
                this.notification.add("Keine Zuordnung gewählt. Falls nötig, bitte im Backend nachtragen.", { type: "warning" });
                continue;
            }
            if (selection.id) {
                reg.update({ gl_guestlist_ref: selection.id });
                selection.remaining -= 1;
            }
        }
        return result;
    },
});
