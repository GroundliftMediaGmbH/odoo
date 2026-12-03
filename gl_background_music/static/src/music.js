/** @odoo-module **/
import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class GroundliftMusic extends Component {
    static template = "gl_background_music.Player";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.ui = useService("ui");
        this.state = useState({
            ready: false, busy: false, is_admin: false, connected: false,
            configured: false, agent_online: false, agent_running: false, agent_pc: "", target_name: "", target_available: false,
            active_device: "", target_active: false, playing: false, track: "", artist: "",
            image: "", track_url: "", volume: 40, volumeInput: 40, restore_volume: 0, fadeMode: "", shuffle: false,
            repeat: "off", progress_ms: 0, duration_ms: 0, progressInput: 0,
            context_uri: "", context_type: "", context_name: "", context_url: "",
            playlists: [], owned: [], devices: [], showOwned: false, showDevices: false,
            playlistName: "", playlistUrl: "", embedUrl: "", currentUrl: "",
            searchQuery: "", searchedQuery: "", searchItems: [], searchNext: null,
            searchLoading: false, searchDone: false,
        });
        this.timer = null;
        this.progressTimer = null;
        this.refreshing = false;
        this.seekDragging = false;
        this.fadeTimer = null;
        this.fadeGeneration = 0;
        this.fadeDurationMs = 4000;
        this.nextFadeSendAt = 0;
        this.volumeTimer = null;
        this.volumeInFlight = false;
        this.volumeWanted = null;
        this.lastVolumeSentAt = 0;
        this.lastVolumeSent = null;
        this.volumeLocalUntil = 0;
        this.searchTimer = null;
        this.searchVersion = 0;
        this.disposed = false;
        this.progressAnchorAt = Date.now();
        this.progressAnchorValue = 0;
        this.lastErrorMessage = "";
        this.lastErrorAt = 0;
        onMounted(async () => {
            await this.initialize();
            this.timer = setInterval(() => this.refresh(false), 30000);
            this.progressTimer = setInterval(() => this.advanceProgress(), 1000);
        });
        onWillUnmount(() => {
            if (this.timer) clearInterval(this.timer);
            if (this.progressTimer) clearInterval(this.progressTimer);
            if (this.fadeTimer) clearInterval(this.fadeTimer);
            if (this.volumeTimer) clearTimeout(this.volumeTimer);
            if (this.searchTimer) clearTimeout(this.searchTimer);
            this.disposed = true;
            this.searchVersion++;
        });
    }

    message(error) {
        return error?.data?.message || error?.data?.arguments?.[0] || error?.message || "Aktion fehlgeschlagen";
    }
    alert(error) {
        const message = this.message(error);
        // Prevent several identical sticky errors obscuring the device selector.
        if (message === this.lastErrorMessage && Date.now() - this.lastErrorAt < 8000) return;
        this.lastErrorMessage = message;
        this.lastErrorAt = Date.now();
        this.notification.add(message, { type: "danger" });
    }
    async initialize() {
        try {
            const data = await this.orm.call("gl.music.player", "bootstrap", []);
            Object.assign(this.state, data);
            this.state.ready = true;
            if (data.connected) await this.refresh(false);
            if (this.state.is_admin && this.state.connected && !this.state.target_available) {
                await this.loadDevices();
            }
        } catch (error) {
            this.state.ready = true;
            this.alert(error);
        }
    }
    async refresh(showError = true) {
        if (!this.state.connected || this.state.busy || this.refreshing) return;
        this.refreshing = true;
        try {
            const data = await this.orm.call("gl.music.player", "status", []);
            // Do not jump the seek thumb back while someone is dragging it.
            const draggedPosition = this.state.progressInput;
            const desiredVolume = this.state.volumeInput;
            const keepLocalVolume = this.state.fadeMode || this.volumeInFlight || this.volumeWanted !== null || Date.now() < this.volumeLocalUntil;
            Object.assign(this.state, data);
            if (keepLocalVolume) {
                this.state.volume = desiredVolume;
                this.state.volumeInput = desiredVolume;
            } else {
                this.state.volumeInput = this.state.volume ?? 0;
            }
            this.state.progressInput = this.seekDragging ? draggedPosition : (this.state.progress_ms || 0);
            const contextMatch = (this.state.context_uri || "").match(/^spotify:playlist:([A-Za-z0-9]{22})$/);
            if (contextMatch) {
                this.state.currentUrl = `https://open.spotify.com/playlist/${contextMatch[1]}`;
                // The official Odoo mobile app runs the backend inside a native WebView.
                // Do not instantiate the third-party Spotify iframe on phone-sized clients:
                // it is optional for control and can destabilize/crash embedded WebViews.
                this.state.embedUrl = this.ui.isSmall
                    ? ""
                    : `https://open.spotify.com/embed/playlist/${contextMatch[1]}?utm_source=generator`;
            }
            this.progressAnchorAt = Date.now();
            this.progressAnchorValue = this.state.progress_ms || 0;
        } catch (error) {
            if (showError) this.alert(error);
        } finally {
            this.refreshing = false;
        }
    }
    advanceProgress() {
        if (!this.state.playing || !this.state.target_active || this.seekDragging || !this.state.duration_ms) return;
        const next = Math.min(this.state.duration_ms,
            this.progressAnchorValue + Math.max(0, Date.now() - this.progressAnchorAt));
        this.state.progress_ms = next;
        this.state.progressInput = next;
    }
    onProgressInput(event) {
        this.seekDragging = true;
        this.state.progressInput = Number(event.target.value);
    }
    async commitSeek() {
        const position = this.state.progressInput;
        await this.run("seek", position);
        this.seekDragging = false;
        await this.refresh(false);
    }
    // Volume control uses buttons; no pointer slider (unreliable inside Odoo/tablets).
    stopFade() {
        this.fadeGeneration++;
        if (this.fadeTimer) clearInterval(this.fadeTimer);
        this.fadeTimer = null;
        this.state.fadeMode = "";
    }
    setLocalVolume(value, send = true, final = false) {
        const volume = Math.min(100, Math.max(0, Math.round(value)));
        this.state.volumeInput = volume;
        this.state.volume = volume;
        this.volumeLocalUntil = Date.now() + 3500;
        if (send && this.state.target_available) {
            this.volumeWanted = volume;
            this.scheduleVolume(final);
        }
    }
    changeVolume(delta) {
        if (!this.state.target_available || this.state.busy) return;
        this.stopFade();
        this.setLocalVolume(this.state.volumeInput + delta, true, true);
    }
    async settleVolume(value, generation = null) {
        if (generation !== null && generation !== this.fadeGeneration) return false;
        if (this.volumeTimer) clearTimeout(this.volumeTimer);
        this.volumeTimer = null;
        this.volumeWanted = null;
        // Do not let an older queued request arrive after our definitive end value.
        while (this.volumeInFlight && !this.disposed) {
            await this.delay(40);
            if (generation !== null && generation !== this.fadeGeneration) return false;
        }
        if (this.disposed || (generation !== null && generation !== this.fadeGeneration)) return false;
        await this.orm.call("gl.music.player", "transport", ["volume", value]);
        this.lastVolumeSent = value;
        this.lastVolumeSentAt = Date.now();
        this.volumeLocalUntil = Date.now() + 2500;
        this.setLocalVolume(value, false);
        return generation === null || generation === this.fadeGeneration;
    }
    async finishFade(direction, generation, targetVolume) {
        try {
            const settled = await this.settleVolume(targetVolume, generation);
            if (!settled || generation !== this.fadeGeneration || this.disposed) return;
            if (direction === "out") {
                await this.orm.call("gl.music.player", "transport", ["pause", null]);
                if (generation !== this.fadeGeneration || this.disposed) return;
                this.state.playing = false;
            }
            this.state.fadeMode = "";
            await this.delay(300);
            await this.refresh(false);
        } catch (error) {
            if (generation === this.fadeGeneration && !this.disposed) {
                this.stopFade();
                this.alert(error);
            }
        }
    }
    async startFade(direction) {
        if (!this.state.target_available || this.state.busy) return;
        this.stopFade();
        const generation = this.fadeGeneration;
        let from = Math.min(100, Math.max(0, Number(this.state.volumeInput) || 0));
        let to;
        if (direction === "out") {
            this.state.fadeMode = "out";
            if (from > 0) {
                try {
                    const remembered = await this.orm.call("gl.music.player", "remember_fade_volume", [from]);
                    if (generation !== this.fadeGeneration || this.disposed) return;
                    this.state.restore_volume = remembered;
                } catch (error) {
                    if (generation === this.fadeGeneration) {
                        this.stopFade();
                        this.alert(error);
                    }
                    return;
                }
            }
            to = 0;
            if (from === 0) {
                void this.finishFade("out", generation, 0);
                return;
            }
        } else {
            to = Number(this.state.restore_volume) || 0;
            if (!to) {
                this.notification.add("Keine vorherige Lautstärke gespeichert. Erst Lautstärke mit +/- einstellen und Fade Out verwenden.", {type: "warning"});
                return;
            }
            this.state.fadeMode = "in";
            try {
                // Start silently, resume the current Spotify context, then fade up.
                const settled = await this.settleVolume(0, generation);
                if (!settled || generation !== this.fadeGeneration || this.disposed) return;
                await this.orm.call("gl.music.player", "transport", ["play", null]);
                if (generation !== this.fadeGeneration || this.disposed) return;
                this.state.playing = true;
                this.state.target_active = true;
                from = 0;
            } catch (error) {
                if (generation === this.fadeGeneration) {
                    this.stopFade();
                    this.alert(error);
                }
                return;
            }
        }
        const started = Date.now();
        this.nextFadeSendAt = started;
        const tick = () => {
            if (generation !== this.fadeGeneration || this.disposed) return;
            const elapsed = Math.min(this.fadeDurationMs, Math.max(0, Date.now() - started));
            // Time-based ramp: slow network responses skip obsolete steps, not the end value.
            const value = Math.round(from + (to - from) * elapsed / this.fadeDurationMs);
            const finished = elapsed === this.fadeDurationMs;
            const send = !finished && Date.now() >= this.nextFadeSendAt;
            this.setLocalVolume(value, send, false);
            if (send) this.nextFadeSendAt = Date.now() + 350;
            if (finished) {
                if (this.fadeTimer) clearInterval(this.fadeTimer);
                this.fadeTimer = null;
                void this.finishFade(direction, generation, to);
            }
        };
        tick();
        this.fadeTimer = setInterval(tick, 75);
    }
    scheduleVolume(final = false) {
        if (this.disposed || this.volumeInFlight || this.volumeWanted === null) return;
        if (this.volumeTimer) clearTimeout(this.volumeTimer);
        const wait = final ? 0 : Math.max(0, 320 - (Date.now() - this.lastVolumeSentAt));
        this.volumeTimer = setTimeout(() => {
            this.volumeTimer = null;
            void this.flushVolume();
        }, wait);
    }
    async flushVolume() {
        if (this.disposed || this.volumeInFlight || this.volumeWanted === null) return;
        const volume = this.volumeWanted;
        this.volumeWanted = null;
        if (this.lastVolumeSent === volume && Date.now() - this.lastVolumeSentAt < 800) return;
        this.volumeInFlight = true;
        this.lastVolumeSentAt = Date.now();
        try {
            await this.orm.call("gl.music.player", "transport", ["volume", volume]);
            this.lastVolumeSent = volume;
            this.volumeLocalUntil = Date.now() + 2500;
        } catch (error) {
            this.volumeWanted = null; // Do not generate a retry storm on 429/offline.
            this.lastVolumeSent = null;
            this.stopFade();
            this.volumeLocalUntil = 0;
            if (!this.disposed) this.alert(error);
            void this.refresh(false);
        } finally {
            this.volumeInFlight = false;
            if (!this.disposed && this.volumeWanted !== null) this.scheduleVolume();
        }
    }
    async run(command, value = null) {
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            await this.orm.call("gl.music.player", "transport", [command, value]);
            await this.delay(650);
            this.notification.add("Befehl an den Musik-PC gesendet", { type: "success" });
        } catch (error) {
            this.alert(error);
        } finally {
            this.state.busy = false;
        }
        await this.refresh(false);
    }
    delay(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }
    async playPlaylist(url) {
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            await this.orm.call("gl.music.player", "play_playlist", [url]);
            this.state.currentUrl = url;
            const match = url.match(/(?:playlist\/|spotify:playlist:)([A-Za-z0-9]{22})/);
            this.state.embedUrl = match && !this.ui.isSmall
                ? `https://open.spotify.com/embed/playlist/${match[1]}?utm_source=generator`
                : "";
            this.notification.add("Playlist am Musik-PC gestartet", { type: "success" });
        } catch (error) { this.alert(error); }
        finally { this.state.busy = false; }
        await this.refresh(false);
    }
    async savePlaylist(ev) {
        if (ev) ev.preventDefault();
        if (!this.state.playlistName.trim() || !this.state.playlistUrl.trim()) {
            this.notification.add("Name und Playlist-Link eingeben.", { type: "warning" }); return;
        }
        try {
            await this.orm.create("gl.music.playlist", [{
                name: this.state.playlistName.trim(), url: this.state.playlistUrl.trim(),
            }]);
            this.state.playlistName = ""; this.state.playlistUrl = "";
            const data = await this.orm.call("gl.music.player", "bootstrap", []);
            this.state.playlists = data.playlists;
            this.notification.add("Playlist gespeichert", { type: "success" });
        } catch (error) { this.alert(error); }
    }
    // Debounced typeahead. Each new input invalidates older outstanding responses.
    onSearchInput(event) {
        const query = event.target.value;
        this.state.searchQuery = query;
        if (this.searchTimer) clearTimeout(this.searchTimer);
        const version = ++this.searchVersion;
        this.state.searchItems = [];
        this.state.searchNext = null;
        this.state.searchDone = false;
        this.state.searchLoading = false;
        this.state.searchedQuery = "";
        if (query.trim().length < 2 || !this.state.connected) return;
        this.searchTimer = setTimeout(() => {
            this.searchTimer = null;
            void this.fetchSearch(query.trim(), 0, version, false);
        }, 400);
    }
    searchPlaylists(event) {
        if (event) event.preventDefault();
        if (this.searchTimer) clearTimeout(this.searchTimer);
        this.searchTimer = null;
        const query = this.state.searchQuery.trim();
        const version = ++this.searchVersion;
        this.state.searchItems = [];
        this.state.searchNext = null;
        this.state.searchDone = false;
        this.state.searchLoading = false;
        if (query.length < 2) {
            this.notification.add("Bitte mindestens zwei Zeichen eingeben.", { type: "warning" });
            return;
        }
        void this.fetchSearch(query, 0, version, false);
    }
    async fetchSearch(query, offset, version, append) {
        if (version !== this.searchVersion || this.disposed) return;
        this.state.searchLoading = true;
        this.state.searchedQuery = query;
        try {
            const result = await this.orm.call("gl.music.player", "search_playlists", [query, offset]);
            if (version !== this.searchVersion || this.disposed) return;
            this.state.searchItems = append ? [...this.state.searchItems, ...result.items] : result.items;
            this.state.searchNext = result.next_offset;
            this.state.searchDone = true;
        } catch (error) {
            if (version === this.searchVersion && !this.disposed) this.alert(error);
        } finally {
            if (version === this.searchVersion && !this.disposed) this.state.searchLoading = false;
        }
    }
    moreSearch() {
        if (this.state.searchLoading || this.state.searchNext == null) return;
        void this.fetchSearch(this.state.searchedQuery, this.state.searchNext, this.searchVersion, true);
    }
    rememberSearch(item) {
        this.state.playlistName = item.name;
        this.state.playlistUrl = item.url;
        this.notification.add("Name und Link eingetragen. Zum Merken unten 'Playlist speichern' wählen.", { type: "info" });
    }
    openPreparation() {
        if (this.state.fadeMode || this.state.busy) return;
        window.location.assign("/pos_preparation_display/web?display_id=1");
    }
    openTablet() {
        this.action.doAction({ type: "ir.actions.act_url", url: "/hintergrundmusik", target: "new" });
    }
    async loadOwned() {
        try {
            this.state.owned = await this.orm.call("gl.music.player", "owned_playlists", []);
            this.state.showOwned = true;
        } catch (error) { this.alert(error); }
    }
    async loadDevices() {
        this.state.showDevices = true;
        try {
            this.state.devices = await this.orm.call("gl.music.player", "available_devices", []);
        } catch (error) { this.alert(error); }
    }
    async setTarget(device) {
        if (!device || !device.id || device.restricted) return;
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            const actualName = await this.orm.call("gl.music.player", "set_target", [device.id]);
            this.state.target_name = actualName;
            this.notification.add(`Spotify-Zielgerät festgelegt: ${actualName}`, { type: "success" });
        } catch (error) { this.alert(error); }
        finally { this.state.busy = false; }
        await this.refresh(false);
        await this.loadDevices();
    }
    async startWindows() {
        try {
            await this.orm.call("gl.music.player", "request_windows_start", []);
            this.notification.add("Startsignal an Windows vorgemerkt. Wenn der Wächter läuft, öffnet er Spotify.", { type: "info" });
        } catch (error) { this.alert(error); }
    }
    async connect() {
        try {
            const action = await this.orm.call("gl.music.player", "action_spotify_connect", []);
            await this.action.doAction(action);
        } catch (error) { this.alert(error); }
    }
    openSettings() { this.action.doAction("gl_background_music.music_settings_action"); }
    openPlaylists() { this.action.doAction("gl_background_music.music_playlist_action"); }
    get repeatLabel() {
        return { off: "Wiederholen aus", context: "Playlist wiederholen", track: "Titel wiederholen" }[this.state.repeat] || "Wiederholen aus";
    }
    get timeLabel() {
        const format = (ms) => {
            const seconds = Math.floor((ms || 0) / 1000);
            return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
        };
        return `${format(this.state.progressInput)} / ${format(this.state.duration_ms)}`;
    }
}
registry.category("actions").add("gl_background_music.player", GroundliftMusic);
