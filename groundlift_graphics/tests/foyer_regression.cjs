/* node tests/foyer_regression.cjs – offline display state and timing */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../static/src/foyer/foyer.js"), "utf8");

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
const elements = { welcome, stage, event: { content: { firstElementChild: makeNode() } } };
const document = { getElementById: id => elements[id], addEventListener() {} };
const listeners = {};
const window = { addEventListener(name, fn) { listeners[name] = fn; } };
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
const poster = { id: 1, title: "Test", poster: "/foyer/bild/a" };
const event = {
    id: 2, title: "Band – Konzert", price: "ab 25 €", category: "Live", sold: true,
    photos: ["bad", "good"], date: "17.12.2026", start: "20:00",
};
const next = { ...event, id: 3, title: "<img src=x>", sold: false, photos: [] };
let items = [poster, event, next], validity = 3600, broken = false, loads = 0;
class Image {
    cloneNode() { return new Image(); }
    set src(url) {
        this.url = url;
        if (url === poster.poster) loads++;
        if (url === "bad" || (url === poster.poster && broken)) return this.onerror();
        this.naturalWidth = this.naturalHeight = 32;
        this.onload();
    }
}
const fetch = async url => {
    if (!items) throw Error("offline");
    const slides = url.endsWith("?ersatz=1") ? [{ ...event, id: 1 }] : items;
    return { ok: true, json: async () => ({ slides, valid_for: validity }) };
};
vm.runInNewContext(source, {
    document, window, fetch, Image, Date: { now: () => now }, AbortController,
    getComputedStyle: () => ({ fontSize: "50px" }), console: { warn() {} },
    setTimeout: schedule, setInterval: (fn, delay) => schedule(fn, delay, true),
    clearTimeout: id => timers.delete(id), clearInterval: id => timers.delete(id),
});

(async () => {
    await new Promise(resolve => setImmediate(resolve));
    await advance(14999);
    assert.equal(stage.firstElementChild.url, poster.poster);
    await advance(1);
    assert.equal(stage.querySelector("h1").textContent, "Band");
    assert.equal(stage.querySelector(".start").textContent, "20:00 Uhr");
    assert.equal(stage.querySelector(".price").textContent, "ab 25 €");
    assert.equal(stage.querySelector(".sold").hidden, false);
    assert.equal(stage.querySelector(".art").last.url, "good");
    await advance(15000);
    assert.equal(stage.querySelector("h1").textContent, "<img src=x>");
    assert.equal(stage.querySelector(".sold").hidden, true);
    await advance(15000);
    assert.equal(stage.firstElementChild.url, poster.poster);
    await advance(15000);
    assert.equal(stage.querySelector("h1").textContent, "Band");
    assert.equal(loads, 1, "an unchanged poster was requested again");
    items = [];
    await listeners.online();
    assert.equal(stage.firstElementChild, welcome);
    broken = true;
    items = [poster];
    await listeners.online();
    assert.equal(stage.querySelector("h1").textContent, "Band");
    broken = false;
    await advance(60000);
    assert.equal(stage.firstElementChild.url, poster.poster);
    validity = 4;
    await listeners.online();
    items = null;
    await advance(5100);
    assert.equal(stage.firstElementChild, welcome);
    validity = 3600;
    items = [next];
    await advance(15000);
    assert.equal(stage.querySelector("h1").textContent, "<img src=x>");
    console.log("PASS: 15 s rotation, refresh, original, fallback, sold out, welcome, midnight, recovery");
})().catch(error => { console.error(error); process.exitCode = 1; });
