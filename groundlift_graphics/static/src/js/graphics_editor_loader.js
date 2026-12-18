/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, xml, useRef } from "@odoo/owl";
import { useSetupAction } from "@web/search/action_hook";

/*
 * Deliberately tiny and stable.
 * The real renderer runs in /groundlift_graphics/editor/<id> inside an iframe.
 * Therefore a renderer error can no longer break Odoo's global backend assets.
 */
class GroundliftGraphicsEditorLoader extends Component {
    static props = ["action"];
    static template = xml`
        <div class="o_groundlift_graphics_loader" style="height: calc(100vh - 90px); min-height: 720px; background: #151821;">
            <iframe
                t-att-src="src"
                t-ref="editorFrame"
                t-on-load="onFrameLoad"
                style="width: 100%; height: 100%; border: 0; display: block; background: #151821;"
                allow="clipboard-read; clipboard-write; fullscreen"
            />
        </div>`;

    setup() {
        this.frame = useRef("editorFrame");
        useSetupAction({
            beforeLeave: async () => {
                const editor = this.frame.el?.contentWindow;
                try {
                    return editor?.glGraphicsFlushBeforeLeave ? await editor.glGraphicsFlushBeforeLeave() : true;
                } catch (error) {
                    console.error("Grafikeditor konnte nicht gespeichert werden", error);
                    return false;
                }
            },
            beforeUnload: (event) => {
                const editor = this.frame.el?.contentWindow;
                if (editor?.glGraphicsHasUnsavedChanges?.()) {
                    event.preventDefault();
                    event.returnValue = "";
                }
            },
        });
    }

    onFrameLoad() {
        const editor = this.frame.el?.contentWindow;
        if (editor) editor.glGraphicsGoBack = () => this.env.config.historyBack();
    }

    get src() {
        const posterId = this.props.action?.params?.poster_id;
        return posterId ? `/groundlift_graphics/editor/${posterId}?v=19.0.1.11.0` : "/groundlift_graphics/editor/missing?v=19.0.1.11.0";
    }
}

registry.category("actions").add("groundlift_graphics.GraphicsEditor", GroundliftGraphicsEditorLoader);
