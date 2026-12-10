/** @odoo-module **/

import { useEffect, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { KanbanRecord } from "@web/views/kanban/kanban_record";

const MODELS = new Set(["crm.lead", "helpdesk.ticket", "helpdesk.team", "project.project", "project.task"]);
const REFRESH_MS = 30000;
const BATCH_SIZE = 100;

registry.category("services").add("gl_kanban_reply_status", {
    dependencies: ["orm"],
    start(env, { orm }) {
        const subscriptions = new Map();
        let timer = null;
        let running = false;
        let dirty = false;
        function schedule(delay) {
            if (!subscriptions.size) return;
            if (timer !== null) browser.clearTimeout(timer);
            timer = browser.setTimeout(refresh, delay);
        }
        function deliver(key, value) {
            const entry = subscriptions.get(key);
            if (!entry) return;
            entry.value = value;
            for (const callback of entry.callbacks) callback(value);
        }
        async function refresh() {
            timer = null;
            if (running) { dirty = true; return; }
            if (!subscriptions.size) return;
            if (document.hidden) { schedule(REFRESH_MS); return; }
            running = true;
            const keys = [...subscriptions.keys()];
            try {
                for (let i = 0; i < keys.length; i += BATCH_SIZE) {
                    const batch = keys.slice(i, i + BATCH_SIZE).filter(key => subscriptions.has(key));
                    if (!batch.length) continue;
                    const requests = batch.map(key => {
                        const [model, id] = key.split(":");
                        return { model, id: Number(id) };
                    });
                    try {
                        const values = await orm.call("mail.message", "gl_kanban_reply_states", [requests], { });
                        for (const key of batch) deliver(key, values[key] || "neutral");
                    } catch (error) {
                        console.warn("Groundlift Kanban reply status: refresh failed", error);
                        for (const key of batch) deliver(key, "neutral");
                    }
                }
            } finally {
                running = false;
                const next = dirty ? 80 : REFRESH_MS;
                dirty = false;
                schedule(next);
            }
        }
        return {
            subscribe(key, callback) {
                if (!subscriptions.has(key)) {
                    subscriptions.set(key, { value: "neutral", callbacks: new Set() });
                }
                const entry = subscriptions.get(key);
                entry.callbacks.add(callback);
                callback(entry.value);
                if (running) dirty = true;
                else schedule(80);
                return () => {
                    entry.callbacks.delete(callback);
                    if (!entry.callbacks.size && subscriptions.get(key) === entry) subscriptions.delete(key);
                    if (!subscriptions.size && timer !== null) {
                        browser.clearTimeout(timer);
                        timer = null;
                    }
                };
            },
        };
    },
});

function recordKey(record) {
    if (!record || !MODELS.has(record.resModel) || !Number.isInteger(record.resId) || record.resId <= 0 || record.model?.useSampleModel) return null;
    return `${record.resModel}:${record.resId}`;
}

patch(KanbanRecord.prototype, {
    setup() {
        super.setup(...arguments);
        const service = useService("gl_kanban_reply_status");
        this.glReplyStatus = useState({ key: null, value: "neutral" });
        useEffect((key) => {
            this.glReplyStatus.key = key;
            this.glReplyStatus.value = "neutral";
            if (key) return service.subscribe(key, value => {
                if (this.glReplyStatus.key === key) this.glReplyStatus.value = value;
            });
        }, () => [recordKey(this.props.record)]);
    },
    getRecordClasses() {
        const classes = super.getRecordClasses(...arguments);
        if (!this.glReplyStatus || this.glReplyStatus.key !== recordKey(this.props.record)) return classes;
        const value = this.glReplyStatus.value;
        return value === "incoming" || value === "outgoing" ? `${classes} gl_reply_${value}` : classes;
    },
});
