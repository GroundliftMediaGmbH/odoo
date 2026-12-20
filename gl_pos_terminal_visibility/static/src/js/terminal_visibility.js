/** @odoo-module **/

import { Component, reactive, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService, useOwnedDialogs } from "@web/core/utils/hooks";
import { Dialog } from "@web/core/dialog/dialog";
import { Navbar } from "@point_of_sale/app/components/navbar/navbar";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import {
    isTerminal, configuredMethods, canSaveHidden, normalizeHidden, effectiveHidden,
    isMethodVisible, visibilityKey, readHidden, writeHidden, hasPaymentInProgress,
} from "@gl_pos_terminal_visibility/js/visibility_policy";

// One shared, reactive UI preference per POS configuration, on this browser only.
// No record fields, RPCs or modifications of payment_methods_from_config.
const preferences = new Map();

function localStorageOrNull() {
    try {
        return globalThis.localStorage;
    } catch {
        return null;
    }
}

function preferenceFor(pos) {
    const key = visibilityKey(pos, globalThis.odoo?.info?.db || globalThis.odoo?.db || "");
    if (!preferences.has(key)) {
        const hidden = readHidden(localStorageOrNull(), key);
        preferences.set(key, reactive({ key, hidden }));
    }
    return preferences.get(key);
}

class TerminalVisibilityDialog extends Component {
    static template = "gl_pos_terminal_visibility.TerminalVisibilityDialog";
    static components = { Dialog };
    static props = { pos: Object, close: Function };

    setup() {
        this.notification = useService("notification");
        this.preference = preferenceFor(this.props.pos);
        this.draft = useState({
            hidden: effectiveHidden(
                this.preference.hidden, this.methods, this.props.pos.cashier?._role
            ),
        });
    }

    get methods() {
        return configuredMethods(this.props.pos);
    }

    get terminals() {
        return this.methods.filter(isTerminal);
    }

    get canSave() {
        return canSaveHidden(this.draft.hidden, this.methods, this.props.pos.cashier?._role);
    }

    visible(id) {
        return !this.draft.hidden.includes(id);
    }

    toggle(id) {
        this.draft.hidden = this.visible(id)
            ? [...this.draft.hidden, id]
            : this.draft.hidden.filter((hiddenId) => hiddenId !== id);
    }

    showAll() {
        this.draft.hidden = [];
    }

    save() {
        if (hasPaymentInProgress(this.props.pos)) {
            this.notification.add("Bitte zuerst die aktuelle Zahlung abschließen.", { type: "warning" });
            return;
        }
        if (!this.canSave) {
            return;
        }
        const ids = normalizeHidden(this.draft.hidden, this.methods);
        const saved = writeHidden(localStorageOrNull(), this.preference.key, ids);
        this.preference.hidden = ids;
        if (!saved) {
            this.notification.add(
                "Die Auswahl wurde übernommen, kann aber nicht dauerhaft im Browser gespeichert werden.",
                { type: "warning" }
            );
        }
        this.props.close();
    }
}

patch(Navbar.prototype, {
    setup() {
        super.setup(...arguments);
        this.glTerminalDialog = useOwnedDialogs();
    },

    get glHasPaymentTerminals() {
        return configuredMethods(this.pos).some(isTerminal);
    },

    glOpenTerminalVisibility() {
        if (hasPaymentInProgress(this.pos)) {
            this.notification.add("Bitte zuerst die aktuelle Zahlung abschließen.", { type: "warning" });
            return;
        }
        this.glTerminalDialog(TerminalVisibilityDialog, { pos: this.pos });
    },
});

patch(PaymentScreen.prototype, {
    setup() {
        super.setup(...arguments);
        // Owl subscribes the payment template to dialog changes, also while
        // PaymentScreen is already open (no reload required after initial install).
        this.glTerminalPreference = useState(preferenceFor(this.pos));
    },

    glTerminalIsVisible(method) {
        return isMethodVisible(method, this.glTerminalPreference?.hidden || [],
            this.payment_methods_from_config, this.pos.cashier?._role);
    },

    updateSelectedPaymentline() {
        // Standard Odoo 19 selects the first configured payment method on
        // numeric input when there is no unpaid payment line. Do not silently
        // pick a hidden terminal. All normal Odoo payment behaviour is preserved.
        const firstMethod = this.payment_methods_from_config?.[0];
        if (
            firstMethod && !this.glTerminalIsVisible(firstMethod) &&
            this.paymentLines.every((line) => line.paid)
        ) {
            this.numberBuffer.reset();
            this.notification.add(
                "Bitte zuerst eine sichtbare Zahlungsmethode auswählen.",
                { type: "warning" }
            );
            return;
        }
        return super.updateSelectedPaymentline(...arguments);
    },
});
