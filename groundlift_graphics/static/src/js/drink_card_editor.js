/* Preset editing for Sudhaus Main. All products and prices come from Odoo. */
(function () {
    "use strict";
    const copy = value => JSON.parse(JSON.stringify(value));
    const empty = () => ({version: 1, footer: "", columns: [[], []]});
    const esc = value => String(value == null ? "" : value).replace(/[&<>"']/g, c =>
        ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
    const move = (array, i, j) => {
        if (j < 0 || j >= array.length) return;
        const item = array.splice(i, 1)[0]; array.splice(j, 0, item);
    };
    const newRow = kind => ({kind, product_id: false, label: "", details: "", gap: false});

    async function open({rpc, posterId, onApplied}) {
        const call = (method, ...args) => rpc("gl.graphics.poster", method, [[posterId], ...args]);
        const original = await call("get_drink_card_data");
        let profiles = original.profiles;
        let editing = original.selected || false;
        let name = original.name;
        let draft = copy(original.config);
        const products = new Map(original.products.map(p => [p.id, p]));
        let initial = JSON.stringify([name, draft]);
        let busy = false;
        let closed = false;
        let picker = null;
        let searchGeneration = 0;
        const dirty = () => JSON.stringify([name, draft]) !== initial;
        const confirmDiscard = () => !dirty() || window.confirm("Ungespeicherte Änderungen an der Getränkekarte verwerfen?");
        const remembered = document.activeElement;
        const shell = document.createElement("div");
        shell.className = "gl-drink-modal";
        shell.setAttribute("role", "dialog");
        shell.setAttribute("aria-modal", "true");
        shell.setAttribute("aria-label", "Getränkekarte");
        const editor = document.querySelector(".gl-editor");
        if (editor) editor.inert = true;
        document.body.appendChild(shell);

        const complete = new Promise(resolve => {
            function close(force) {
                if (busy && !force) return;
                if (!force && !confirmDiscard()) return;
                closed = true;
                searchGeneration++;
                document.removeEventListener("keydown", keydown);
                shell.remove();
                if (editor) editor.inert = false;
                if (remembered && remembered.focus) remembered.focus();
                resolve();
            }
            function keydown(ev) {
                if (ev.key === "Escape") {
                    ev.preventDefault();
                    if (picker) closePicker();
                    else close(false);
                }
            }
            document.addEventListener("keydown", keydown);
            const buttons = (action, text, disabled = false, title = "") =>
                `<button type="button" class="gl-btn gl-btn-light" data-action="${action}" ${disabled?"disabled":""} title="${esc(title)}">${esc(text)}</button>`;

            function groupHTML(group, c, g) {
                const rhtml = group.rows.map((row, r) => {
                    const p = products.get(row.product_id);
                    const product = row.kind === "product";
                    const destinations = draft.columns.flatMap((column, cc) => column.map((target, gg) =>
                        cc === c && gg === g ? "" : `<option value="${cc}:${gg}">${esc((cc === 0 ? "Links · " : "Rechts · ") + target.name)}</option>`)).join("");
                    return `<div class="gl-drink-row ${product && !p ? "is-unassigned" : ""}" data-row="${r}">
                        <div class="gl-drink-product">${product ?
                            `<button type="button" data-action="pick" class="gl-btn gl-btn-secondary">${esc(p ? p.name + (p.code ? " · " + p.code : "") : "Produkt auswählen")}</button>
                            <strong class="gl-drink-price">${esc(p ? p.price : "Nicht zugeordnet")}</strong>`
                            : '<strong>Zwischenüberschrift</strong>'}
                            <div class="gl-drink-actions">${buttons("row-up","↑",r===0,"Zeile nach oben")}${buttons("row-down","↓",r===group.rows.length-1,"Zeile nach unten")}${buttons("row-delete","×",false,"Zeile löschen")}</div>
                        </div>
                        <div class="gl-drink-fields">
                            <label class="gl-drink-input">Anzeigename<input class="gl-input" data-field="label" maxlength="140" placeholder="${esc(p ? p.name : 'Getränkename')}" value="${esc(row.label)}"></label>
                            <label class="gl-drink-input">Zusatz / Menge / Hinweis<input class="gl-input" data-field="details" maxlength="120" value="${esc(row.details)}"></label>
                        </div>
                        <div class="gl-drink-meta">
                            ${destinations ? `<label class="gl-drink-input">In andere Kategorie verschieben<select class="gl-input" data-move-row><option value="">Kategorie wählen …</option>${destinations}</select></label>` : "<span></span>"}
                            <label class="gl-drink-gap"><input type="checkbox" data-field="gap" ${row.gap?"checked":""}> Mehr Abstand</label>
                        </div>
                    </div>`;
                }).join("");
                return `<section class="gl-drink-group" data-col="${c}" data-group="${g}">
                    <div class="gl-drink-grouphead"><label class="gl-drink-input">Kategorie<input class="gl-input" data-field="group-name" maxlength="90" value="${esc(group.name)}"></label>
                    <div class="gl-drink-actions">${buttons("group-up","↑",g===0,"Kategorie nach oben")}${buttons("group-down","↓",g===draft.columns[c].length-1,"Kategorie nach unten")}${buttons("group-move",c===0?"→":"←",false,"In andere Spalte verschieben")}${buttons("group-delete","×",false,"Kategorie löschen")}</div></div>
                    ${rhtml}<div class="gl-drink-actions mt-2">${buttons("row-add","+ Getränk")}${buttons("section-add","+ Zwischenüberschrift")}</div>
                    </section>`;
            }

            function render() {
                const savedScroll = shell.querySelector(".gl-drink-columns")?.scrollTop || 0;
                const missing = draft.columns.flatMap(c=>c.flatMap(g=>g.rows)).filter(r=>r.kind==="product" && !products.has(r.product_id)).length;
                shell.innerHTML = `<div class="gl-drink-window">
                    <header class="gl-drink-header"><div><h2>Getränkekarte · Sudhaus Main</h2><p>Für diese Veranstaltung aktiv: <strong>${esc(original.name)}</strong>. Die Verkaufspreise werden inklusive Verkaufssteuer direkt aus Odoo berechnet.</p></div><button type="button" data-action="close" class="gl-btn gl-btn-light">Schließen ×</button></header>
                    <div class="gl-drink-setup">
                        <label class="gl-drink-input">Preset auswählen<select id="drink-preset" class="gl-input"><option value="" ${editing?"":"selected"}>${editing?"— Neues Preset —":"Neues / Standard-Preset"}</option>${profiles.map(p=>`<option value="${p.id}" ${p.id===editing?"selected":""}>${esc(p.name)}</option>`).join("")}</select></label>
                        <label class="gl-drink-input">Preset-Name<input id="drink-name" class="gl-input" maxlength="80" value="${esc(name)}"></label>
                        <div class="gl-drink-actions">${buttons("new","Neues Preset")}${buttons("copy","Als Kopie bearbeiten")}</div>
                    </div>
                    <div class="gl-drink-notice" id="drink-notice">${missing ? `${missing} Getränk(e) ohne gültige Produktzuordnung. Diese Zeilen werden auf der öffentlichen Karte noch nicht angezeigt.` : "Alle Getränke sind zugeordnet. Änderungen am Verkaufspreis erscheinen automatisch auf der Webseite."}</div>
                    <div class="gl-drink-columns">${draft.columns.map((column,c)=>`<div class="gl-drink-column" data-col="${c}"><h3>${c===0?"Linke Spalte":"Rechte Spalte"}</h3>${column.map((group,g)=>groupHTML(group,c,g)).join("")}<button class="gl-btn gl-btn-secondary" data-action="group-add">+ Kategorie</button></div>`).join("")}</div>
                    <label class="gl-drink-input gl-drink-footer">Fußnote / Zusatzstoffhinweise<input id="drink-footer" class="gl-input" maxlength="180" value="${esc(draft.footer)}"></label>
                    <footer class="gl-drink-bottom"><span id="drink-status" role="status"></span><button class="gl-btn gl-btn-secondary" data-action="apply">Für Veranstaltung verwenden</button><button class="gl-btn gl-btn-primary" data-action="save">Preset speichern &amp; verwenden</button></footer>
                    </div>`;
                shell.querySelector(".gl-drink-columns").scrollTop = savedScroll;
                shell.querySelector("#drink-name").oninput = ev => { name = ev.target.value; };
                shell.querySelector("#drink-footer").oninput = ev => { draft.footer = ev.target.value; };
                shell.querySelector("#drink-preset").onchange = async ev => {
                    const id = Number(ev.target.value) || false;
                    if (!confirmDiscard()) { ev.target.value = editing || ""; return; }
                    if (!id) { editing=false; name=""; draft=empty(); initial=JSON.stringify([name,draft]); render(); return; }
                    await run(async () => {
                        const payload = await call("get_drink_preset", id);
                        if (closed) return;
                        for (const p of payload.products) products.set(p.id,p);
                        editing=id; name=payload.name; draft=copy(payload.config);
                        initial=JSON.stringify([name,draft]); render();
                    });
                };
                shell.querySelectorAll("[data-field]").forEach(node => {
                    node.oninput = () => {
                        const groupEl = node.closest("[data-group]");
                        const group = draft.columns[Number(groupEl.dataset.col)][Number(groupEl.dataset.group)];
                        const rowEl = node.closest("[data-row]");
                        const field = node.dataset.field;
                        if (field==="group-name") group.name=node.value;
                        else if (rowEl) group.rows[Number(rowEl.dataset.row)][field]=node.type==="checkbox"?node.checked:node.value;
                    };
                });
                shell.querySelectorAll("[data-move-row]").forEach(node => {
                    node.onchange = () => {
                        if (!node.value) return;
                        const current = node.closest("[data-group]");
                        const group = draft.columns[Number(current.dataset.col)][Number(current.dataset.group)];
                        const rowIndex = Number(node.closest("[data-row]").dataset.row);
                        const [c,g] = node.value.split(":").map(Number);
                        draft.columns[c][g].rows.push(group.rows.splice(rowIndex,1)[0]);
                        render();
                    };
                });
                shell.querySelectorAll("[data-action]").forEach(node => node.onclick = () => action(node));
            }

            function status(message, error=false) {
                const el = shell.querySelector("#drink-status");
                if (el) { el.textContent = message || ""; el.classList.toggle("is-error",error); }
            }

            async function run(fn) {
                if (busy || closed) return;
                busy = true;
                const current = shell.querySelector(".gl-drink-window");
                if (current) current.inert = true;
                try { await fn(); }
                catch (error) {
                    status(error.message || String(error), true);
                    const select = shell.querySelector("#drink-preset");
                    if (select) select.value=editing || "";
                } finally {
                    busy = false;
                    if (current && !closed) current.inert = false;
                }
            }

            function closePicker() {
                searchGeneration++;
                if (picker) picker.remove();
                picker = null;
                const win = shell.querySelector(".gl-drink-window");
                if (win) win.inert = false;
            }

            function showPicker(row) {
                picker=document.createElement("div");
                picker.className="gl-drink-picker";
                picker.innerHTML=`<div class="gl-drink-picker-box"><div class="gl-drink-product"><h3>Odoo-Produkt auswählen</h3><button class="gl-btn gl-btn-light">Schließen ×</button></div><input class="gl-input" aria-label="Produkt suchen" placeholder="Mindestens zwei Buchstaben oder Artikelnummer"><div class="gl-drink-results" role="status">Bitte Suchbegriff eingeben.</div><button type="button" class="gl-btn gl-btn-light gl-drink-clear">Zuordnung entfernen</button></div>`;
                shell.appendChild(picker);
                shell.querySelector(".gl-drink-window").inert=true;
                picker.querySelector("button").onclick=closePicker;
                picker.querySelector(".gl-drink-clear").onclick=()=>{row.product_id=false;closePicker();render();};
                const input=picker.querySelector("input");
                input.value=products.has(row.product_id)?products.get(row.product_id).name:(row.label||"");
                const results=picker.querySelector(".gl-drink-results");
                let timer;
                const search=async()=>{
                    const gen=++searchGeneration;
                    const query=input.value.trim();
                    if(query.length<2){results.textContent="Bitte mindestens zwei Buchstaben eingeben.";return;}
                    results.textContent="Produkte werden gesucht…";
                    try {
                        const found=await call("search_drink_products",query);
                        if(gen!==searchGeneration || !picker)return;
                        results.innerHTML="";
                        for(const p of found){
                            const btn=document.createElement("button");
                            btn.type="button";btn.className="gl-drink-hit";
                            const a=document.createElement("span");a.textContent=p.name+(p.code?" · "+p.code:"");
                            const b=document.createElement("strong");b.textContent=p.price;
                            btn.append(a,b);
                            btn.onclick=()=>{
                                products.set(p.id,p);row.product_id=p.id;
                                if(!row.label)row.label=p.name;
                                closePicker();render();
                            };
                            results.appendChild(btn);
                        }
                        if(!found.length)results.textContent="Keine passenden verkaufbaren Produkte.";
                    }catch(error){if(gen===searchGeneration && picker)results.textContent=error.message;}
                };
                input.oninput=()=>{searchGeneration++;clearTimeout(timer);timer=setTimeout(search,220);};
                input.focus();input.select();
                if(input.value.length>=2)search();
            }

            async function action(node) {
                if (busy || closed) return;
                const cmd=node.dataset.action;
                if(cmd==="close"){close(false);return;}
                if(cmd==="new"||cmd==="copy"){
                    if(cmd==="new"&&!confirmDiscard())return;
                    editing=false; name=cmd==="copy"?name+" Kopie":"";
                    if(cmd==="new")draft=empty();
                    initial=JSON.stringify(["",empty()]); render(); return;
                }
                if(cmd==="apply"||cmd==="save"){
                    if(cmd==="apply" && (dirty()||!editing)){
                        status("Bitte das bearbeitete oder neue Preset zuerst speichern.",true);return;
                    }
                    if(cmd==="save"&&!name.trim()){status("Bitte einen Preset-Namen eingeben.",true);return;}
                    await run(async()=>{
                        status("Wird gespeichert…");
                        const payload=cmd==="save"?await call("save_drink_preset",editing,name,draft):await call("apply_drink_preset",editing);
                        await onApplied(payload);
                        close(true);
                    });
                    return;
                }
                const colEl=node.closest("[data-col]");
                if(!colEl)return;
                const c=Number(colEl.dataset.col), column=draft.columns[c];
                const groupEl=node.closest("[data-group]");
                const g=groupEl?Number(groupEl.dataset.group):-1;
                const group=column[g];
                const rowEl=node.closest("[data-row]");
                const r=rowEl?Number(rowEl.dataset.row):-1;
                if(cmd==="pick"){showPicker(group.rows[r]);return;}
                if(cmd==="group-add")column.push({name:"Neue Kategorie",rows:[]});
                else if(cmd==="group-delete")column.splice(g,1);
                else if(cmd==="group-up")move(column,g,g-1);
                else if(cmd==="group-down")move(column,g,g+1);
                else if(cmd==="group-move")draft.columns[1-c].push(column.splice(g,1)[0]);
                else if(cmd==="row-add")group.rows.push(newRow("product"));
                else if(cmd==="section-add")group.rows.push(newRow("section"));
                else if(cmd==="row-delete")group.rows.splice(r,1);
                else if(cmd==="row-up")move(group.rows,r,r-1);
                else if(cmd==="row-down")move(group.rows,r,r+1);
                render();
            }
            render();
            shell.querySelector("#drink-preset").focus();
        });
        return complete;
    }
    window.GroundliftDrinkCardEditor={open};
})();
