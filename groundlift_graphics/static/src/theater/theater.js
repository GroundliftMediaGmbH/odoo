/* Theater signage: programme and blackout are independent. */
(function () {
    "use strict";
    const stage = document.getElementById("stage");
    const welcome = document.getElementById("welcome");
    const template = document.getElementById("event");
    const rotationMs = 15000;
    const pollMs = 60000;
    let slides = [];
    let current = 0;
    let rotation, poll, expiry;
    let refreshing = false;
    const blackoutLayer = document.getElementById("blackout");
    let knownBlackout = null;
    let programmeReady = false;
    let stateTimer, checkingState = false;

    function applyBlackout() {
        // Start black until the persisted state AND the initial artwork
        // are known. Refreshes and rotation never remove this overlay.
        blackoutLayer.classList.toggle("show-graphic", programmeReady && knownBlackout === false);
    }

    async function refreshState() {
        if (checkingState) return;
        checkingState = true;
        clearTimeout(stateTimer);
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 4000);
        let delay = 500;
        try {
            const response = await fetch("/theaterkonzert/status", {
                cache: "no-store", credentials: "omit", signal: controller.signal,
            });
            if (!response.ok) throw new Error("Status nicht verfügbar");
            const state = await response.json();
            if (typeof state.blackout !== "boolean") throw new Error("Ungültiger Status");
            knownBlackout = state.blackout;
            applyBlackout();
        } catch (error) {
            // A network failure must never accidentally clear an active
            // blackout. Keep the last confirmed state and reconnect.
            delay = 1000;
        } finally {
            clearTimeout(timer);
            checkingState = false;
            stateTimer = setTimeout(refreshState, delay);
        }
    }

    function fitHeading() {
        const heading = stage.querySelector(".heading");
        if (!heading) return;
        heading.style.fontSize = "";
        let size = parseFloat(getComputedStyle(heading).fontSize);
        while (heading.scrollHeight > heading.clientHeight + 1 && size > 8) {
            size *= 0.94;
            heading.style.fontSize = size + "px";
        }
    }

    function show() {
        const node = slides.length ? slides[current].node : welcome;
        if (stage.firstElementChild !== node) {
            stage.replaceChild(node, stage.firstElementChild);
            fitHeading();
        }
    }

    function update(next) {
        const previous = slides[current];
        slides = next;
        const index = previous ? slides.findIndex(slide => slide.id === previous.id) : -1;
        current = Math.max(0, index);
        show();
        // Refreshing sold-out data or adding a new poster must not keep
        // restarting the rotation at the first event.
        if (slides.length < 2 || index < 0) {
            clearInterval(rotation);
            rotation = null;
        }
        if (slides.length > 1 && !rotation) {
            rotation = setInterval(() => {
                current = (current + 1) % slides.length;
                show();
            }, rotationMs);
        }
    }

    async function programme(replacement) {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 15000);
        try {
            const response = await fetch("/theaterkonzert/programm" + (replacement ? "?ersatz=1" : ""), {
                cache: "no-store", credentials: "omit", signal: controller.signal,
            });
            if (!response.ok) throw new Error("Programm nicht verfügbar");
            const data = await response.json();
            if (!Array.isArray(data.slides) || !Number.isFinite(data.valid_for)) {
                throw new Error("Ungültiges Programm");
            }
            return data;
        } finally {
            clearTimeout(timer);
        }
    }

    function loadPhoto(url) {
        return new Promise(resolve => {
            const img = new Image();
            img.referrerPolicy = "no-referrer";
            const finish = result => {
                clearTimeout(timer);
                img.onload = img.onerror = null;
                resolve(result);
            };
            const timer = setTimeout(() => finish(null), 8000);
            img.onload = () => finish(img.naturalWidth && img.naturalHeight ? img : null);
            img.onerror = () => finish(null);
            img.src = url;
        });
    }

    async function prepare(item, replacements) {
        const signature = JSON.stringify(item);
        const previous = slides.find(slide => slide.signature === signature && !slide.retry);
        if (previous) return previous;
        const result = { id: item.id, signature, retry: false };
        if (item.poster) {
            const poster = await loadPhoto(item.poster);
            if (poster) {
                poster.className = "screen poster";
                poster.alt = item.title;
                result.node = poster;
                return result;
            }
            result.retry = true;
            const data = await replacements();
            item = data.slides.find(slide => slide.id === item.id);
            if (!item) return null;
        }
        const node = template.content.firstElementChild.cloneNode(true);
        const title = item.title.split(/\s+[-–—]\s+/);
        node.querySelector("h1").textContent = title.shift();
        node.querySelector(".subtitle").textContent = title.join(" – ");
        node.querySelector("time").textContent = item.date;
        node.querySelector(".category").textContent = item.category;
        node.querySelector(".start").textContent = item.start + " Uhr";
        node.querySelector(".price").textContent = item.price;
        node.querySelector(".sold").hidden = !item.sold;
        result.node = node;
        for (const url of item.photos) {
            const photo = await loadPhoto(url);
            if (photo) {
                const art = node.querySelector(".art");
                const blur = photo.cloneNode();
                blur.className = "blur";
                art.appendChild(blur);
                art.appendChild(photo);
                break;
            }
            result.retry = true;
        }
        return result;
    }

    async function refresh() {
        if (refreshing) return;
        refreshing = true;
        clearTimeout(poll);
        let delay = 15000;
        const started = Date.now();
        try {
            const data = await programme(false);
            // Share a single optional second request across all broken JPGs.
            let backup;
            const replacements = () => (backup || (backup = programme(true)));
            // A broken poster and an unreachable replacement must not block
            // the other events on a multi-event day.
            const ready = await Promise.all(data.slides.map(async item => {
                try {
                    return await prepare(item, replacements);
                } catch (error) {
                    console.warn("Theater: Motiv wird beim nächsten Abruf erneut geladen.", error);
                    return null;
                }
            }));
            const remaining = data.valid_for * 1000 - (Date.now() - started);
            clearTimeout(expiry);
            if (remaining > 0) {
                update(ready.filter(Boolean));
                // No old posters overnight, even when the network is down.
                expiry = setTimeout(() => update([]), Math.min(remaining, 5 * pollMs));
            } else {
                update([]);
            }
            delay = Math.min(pollMs, Math.max(1000, remaining + 250));
        } catch (error) {
            // Keep the last working presentation until it expires, then show
            // the local welcome screen. Never show an error page to visitors.
            console.warn("Theater: Aktualisierung wird wiederholt.", error);
        } finally {
            refreshing = false;
            programmeReady = true;
            applyBlackout();
            poll = setTimeout(refresh, delay);
        }
    }

    window.addEventListener("resize", fitHeading);
    window.addEventListener("online", refresh);
    window.addEventListener("online", refreshState);
    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) { refresh(); refreshState(); }
    });
    refreshState();
    refresh();
})();
