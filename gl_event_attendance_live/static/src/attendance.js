/** @odoo-module **/

import { Component, useEffect, useState, useSubEnv } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { ListController } from "@web/views/list/list_controller";
import { ControlPanel } from "@web/search/control_panel/control_panel";

const INTERVAL = 3000;

// Keep the event scope separate from the user's current search and pagination.
// This also preserves the existing event registration list's js_class.
patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        useSubEnv({
            glLiveAttendanceEventId: () => {
                if (this.props.resModel !== "event.registration" || this.env.inDialog) {
                    return false;
                }
                const id = Number(this.props.context?.default_event_id);
                return Number.isSafeInteger(id) && id > 0 ? id : false;
            },
        });
    },
});

export class GlLiveAttendanceCounter extends Component {
    static template = "gl_event_attendance_live.Counter";
    static props = { eventId: Number };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ present: null, missing: null, stale: false });
        useEffect(
            (eventId) => {
                let active = true;
                let running = false;
                let timer;
                this.state.present = null;
                this.state.missing = null;
                this.state.stale = false;
                const refresh = async () => {
                    if (!active || running || document.hidden) {
                        return;
                    }
                    running = true;
                    try {
                        const counts = await this.orm.silent.call(
                            "event.event", "gl_live_attendance_counts", [[eventId]]
                        );
                        if (active) {
                            this.state.present = counts.present;
                            this.state.missing = counts.missing;
                            this.state.stale = false;
                        }
                    } catch {
                        if (active) {
                            // Never display a failed request as zero attendees.
                            this.state.stale = true;
                        }
                    } finally {
                        running = false;
                    }
                };
                const resume = () => {
                    if (!document.hidden) {
                        void refresh();
                    }
                };
                void refresh();
                timer = setInterval(refresh, INTERVAL);
                document.addEventListener("visibilitychange", resume);
                return () => {
                    active = false;
                    clearInterval(timer);
                    document.removeEventListener("visibilitychange", resume);
                };
            },
            () => [this.props.eventId]
        );
    }
}

// Render next to the search slot, without replacing the native list controller
// or its event-specific registration-summary dialogs.
patch(ControlPanel, {
    components: { ...ControlPanel.components, GlLiveAttendanceCounter },
});
