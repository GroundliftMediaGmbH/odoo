/* node tests/theater_regression.cjs -- offline programme + blackout checks */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assets = name => fs.readFileSync(path.join(__dirname, "../static/src/theater", name), "utf8");

const welcome = {};
const stage = {
    firstElementChild: welcome,
    replaceChild(node, previous) { assert.equal(previous, this.firstElementChild); this.firstElementChild = node; },
    querySelector(selector) { return this.firstElementChild.querySelector?.(selector); },
};
const makeNode = () => {
    const children = {};
    return {
        cloneNode: makeNode,
        querySelector(selector) {
            return (children[selector] ||= {
                style: {}, appendChild(child) { this.last = child; }, clientHeight: 50, scrollHeight: 48,
            });
        },
    };
};
let visible = false;
const overlay = { classList: { toggle(name, flag) {
    assert.equal(name, "show-graphic");
    visible = flag;
} } };
const status = { dataset: {}, textContent: "" };
const elements = { welcome, stage, blackout: overlay, status, event: { content: { firstElementChild: makeNode() } } };
const listeners = {};
const window = { addEventListener(name, fn) { (listeners[name] ||= []).push(fn); } };
const document = { getElementById: id => elements[id], addEventListener() {} };
const timers = new Map();
let number = 0, now = 0;
function schedule(fn, time, repeat = false) {
    timers.set(++number, { fn, at: now + time, interval: repeat && time });
    return number;
}
async function advance(ms) {
    const end = now + ms;
    while (true) {
        const [id, task] = [...timers].sort((a, b) => a[1].at - b[1].at)[0] || [];
        if (!task || task.at > end) break;
        now = task.at;
        if (task.interval) task.at += task.interval;
        else timers.delete(id);
        await task.fn();
    }
    now = end;
}
const poster = { id: 1, title: "Test", poster: "/theaterkonzert/bild/a" };
const event = {
    id: 2, title: "Band – Konzert", price: "ab 25 €", category: "Live", sold: true,
    photos: ["bad", "good"], date: "17.12.2026", start: "20:00",
};
let items = [poster, event], validity = 3600, broken = false, loads = 0;
let black = true, statusOffline = false;
class Image {
    cloneNode() { return new Image(); }
    set src(url) {
        this.url = url;
        if (url === poster.poster) loads++;
        if (url === "bad" || (url === poster.poster && broken)) return this.onerror();
        this.naturalWidth = 1920;
        this.naturalHeight = 1080;
        this.onload();
    }
}
const fetch = async (url, opts) => {
    assert.equal(opts.cache, "no-store");
    if (url === "/theaterkonzert/status") {
        if (statusOffline) throw Error("offline");
        return { ok: true, json: async () => ({ blackout: black }) };
    }
    assert.ok(url.startsWith("/theaterkonzert/programm"), url);
    if (!items) throw Error("offline");
    const slides = url.endsWith("?ersatz=1") ? [{ ...event, id: 1 }] : items;
    return { ok: true, json: async () => ({ slides, valid_for: validity }) };
};
const sandbox = {
    document, window, fetch, Image, Date: { now: () => now }, AbortController,
    getComputedStyle: () => ({ fontSize: "50px" }), console: { warn() {} },
    setTimeout: schedule, setInterval: (fn, delay) => schedule(fn, delay, true),
    clearTimeout: id => timers.delete(id), clearInterval: id => timers.delete(id),
};
vm.runInNewContext(assets("theater.js"), sandbox);
vm.runInNewContext(assets("control.js"), sandbox);

async function online() {
    await Promise.all(listeners.online.map(fn => fn()));
}
(async () => {
    assert.equal(visible, false, "startup must be black");
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(stage.firstElementChild.url, poster.poster);
    assert.equal(visible, false, "reloading while black must not reveal the graphic");
    assert.equal(status.textContent, "Blackout");
    black = false;
    await advance(500);
    assert.equal(visible, true);
    await advance(1000);
    assert.equal(status.textContent, "Grafik anzeigen");
    black = true;
    await advance(500);
    assert.equal(visible, false);
    await advance(13000);
    assert.equal(stage.querySelector("h1").textContent, "Band");
    assert.equal(stage.querySelector(".art").last.url, "good");
    assert.equal(visible, false, "rotation cannot clear blackout");
    statusOffline = true;
    black = false;
    await advance(2000);
    assert.equal(visible, false, "offline retains last known blackout");
    assert.equal(status.dataset.mode, "offline");
    statusOffline = false;
    await online();
    assert.equal(visible, true, "reconnect picks up latest requested state");
    assert.equal(status.textContent, "Grafik anzeigen");
    assert.equal(loads, 1, "unchanged graphic reused");
    black = true;
    broken = true;
    items = [poster];
    // An unchanged cached image is intentionally retained until its key changes.
    items = [{ ...poster, poster: "/theaterkonzert/bild/a" }, event];
    await online();
    assert.equal(visible, false);
    items = [];
    await online();
    assert.equal(stage.firstElementChild, welcome);
    assert.equal(visible, false, "welcome also hidden");
    items = [poster];
    await online();
    assert.equal(stage.querySelector("h1").textContent, "Band", "unreadable image uses fallback");
    assert.equal(visible, false);
    broken = false;
    await advance(60000);
    assert.equal(stage.firstElementChild.url, poster.poster);
    assert.equal(visible, false);
    black = false;
    await advance(1000);
    assert.equal(visible, true);
    validity = 4;
    await online();
    items = null;
    await advance(5100);
    assert.equal(stage.firstElementChild, welcome);
    assert.equal(visible, true);
    assert.match(assets("theater.css"), /background:\s*#000/);
    assert.match(assets("theater.css"), /transition:\s*opacity 2s linear/);
    assert.match(assets("theater.css"), /#blackout\.show-graphic\s*\{\s*opacity:\s*0/);
    assert.match(assets("control.html"), /method="post"/);
    assert.match(assets("control.html"), /name="csrf_token"/);
    assert.match(assets("control.html"), /name="mode" value="blackout"/);
    assert.match(assets("control.html"), /name="mode" value="show"/);
    assert.match(assets("control.html"), /noindex,nofollow,noarchive/);
    assert.match(assets("index.html"), /noindex,nofollow,noarchive/);
    console.log("PASS: persisted blackout on reload, 500 ms polling, 2 s CSS fade, independent rotation, fallback, expiry, offline recovery, control feedback");
})().catch(error => { console.error(error); process.exitCode = 1; });
