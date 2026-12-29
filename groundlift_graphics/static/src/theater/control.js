/* Read-only live feedback of the requested state. The controls themselves
   are standard authenticated forms and work without JavaScript. */
(function () {
    "use strict";
    const status = document.getElementById("status");
    let checking = false, timer;
    async function refresh() {
        if (checking) return;
        checking = true;
        clearTimeout(timer);
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 4000);
        try {
            const response = await fetch("/theaterkonzert/status", {
                cache: "no-store", credentials: "same-origin", signal: controller.signal,
            });
            if (!response.ok) throw new Error("Status nicht verfügbar");
            const state = await response.json();
            if (typeof state.blackout !== "boolean") throw new Error("Ungültiger Status");
            status.dataset.mode = state.blackout ? "blackout" : "show";
            status.textContent = state.blackout ? "Blackout" : "Grafik anzeigen";
        } catch (error) {
            status.dataset.mode = "offline";
            status.textContent = "Verbindung unterbrochen";
        } finally {
            clearTimeout(timeout);
            checking = false;
            timer = setTimeout(refresh, 1500);
        }
    }
    window.addEventListener("online", refresh);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
    refresh();
})();
