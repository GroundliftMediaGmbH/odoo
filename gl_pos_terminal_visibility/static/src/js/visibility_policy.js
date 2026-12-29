/** @odoo-module **/

// Deliberately operate on copies / IDs only. Never write POS payment records or config.
export function isTerminal(method) {
    return Boolean(
        method && method.type !== "cash" && method.type !== "pay_later" &&
        (method.use_payment_terminal || method.payment_method_type === "terminal")
    );
}

export function configuredMethods(pos) {
    return Array.from(pos.config?.payment_method_ids || []).sort(
        (a, b) => (a.sequence ?? 0) - (b.sequence ?? 0)
    );
}

export function allowedForCashier(method, role) {
    return !(role === "minimal" && method.type === "pay_later");
}

export function normalizeHidden(ids, methods) {
    const valid = new Set(methods.filter(isTerminal).map((method) => method.id));
    return Array.isArray(ids)
        ? [...new Set(ids.filter((id) => Number.isSafeInteger(id) && valid.has(id)))]
        : [];
}

export function canSaveHidden(ids, methods, role) {
    const hidden = new Set(normalizeHidden(ids, methods));
    return methods.some((method) => allowedForCashier(method, role) && !hidden.has(method.id));
}

// Fail open if a configuration / cashier change makes the stored selection unusable.
export function effectiveHidden(ids, methods, role) {
    const hidden = normalizeHidden(ids, methods);
    return canSaveHidden(hidden, methods, role) ? hidden : [];
}

export function isMethodVisible(method, ids, methods, role) {
    return !isTerminal(method) || !effectiveHidden(ids, methods, role).includes(method.id);
}

export function visibilityKey(pos, dbName = "") {
    return `gl_pos_terminal_visibility:v1:${encodeURIComponent(dbName || "")}:${pos.config?.company_id?.id || 0}:${pos.config?.id || 0}`;
}

export function readHidden(storage, key) {
    try {
        const ids = JSON.parse(storage.getItem(key) || "[]");
        return Array.isArray(ids) ? ids.filter(Number.isSafeInteger) : [];
    } catch {
        return [];
    }
}

export function writeHidden(storage, key, ids) {
    try {
        storage.setItem(key, JSON.stringify(ids));
        return true;
    } catch {
        return false;
    }
}

export function hasPaymentInProgress(pos) {
    // Conservatively do not change preferences mid-payment (even partial payment).
    return Boolean(pos.paymentTerminalInProgress || pos.getOrder()?.payment_ids?.length);
}
