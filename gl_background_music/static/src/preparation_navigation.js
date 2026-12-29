/* Standalone script: no Enterprise OWL imports or template patches. */
(() => {
    "use strict";
    if (location.pathname.replace(/\/$/, "") !== "/pos_preparation_display/web" ||
        new URLSearchParams(location.search).get("display_id") !== "1") return;
    const id = "gl-sudhaus-music-navigation";
    function ensureButton() {
        if (!document.body || document.getElementById(id)) return;
        const link = document.createElement("a");
        link.id = id;
        link.href = "/hintergrundmusik";
        link.title = "Hintergrundmusik öffnen";
        link.setAttribute("aria-label", "Hintergrundmusik öffnen");
        const symbol = document.createElement("span");
        symbol.setAttribute("aria-hidden", "true");
        symbol.textContent = "♫";
        link.append(symbol, document.createTextNode(" Hintergrundmusik"));
        // Sibling of the OWL root: never modify the order cards or virtual DOM.
        document.body.appendChild(link);
    }
    function start() {
        ensureButton();
        // Observe body-level changes only; OWL may mount after DOMContentLoaded.
        new MutationObserver(ensureButton).observe(document.body, { childList: true });
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start, { once: true });
    } else {
        start();
    }
})();
