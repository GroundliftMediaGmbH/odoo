(() => {
    'use strict';
    const pos = location.pathname.match(/^\/pos\/ui\/(\d+)(?:\/|$)/);
    const prep = location.pathname.replace(/\/$/, '') === '/pos_preparation_display/web' && new URLSearchParams(location.search).get('display_id') === '1';
    if (!pos && !prep) return;
    function start() {
        if (document.getElementById('gl-consume-shortcut')) return;
        const a = document.createElement('a');
        a.id = 'gl-consume-shortcut';
        a.textContent = pos ? 'Strichliste' : 'Interne Entnahme';
        a.href = pos ? '/gl-consume?pos_id=' + pos[1] : '/gl-consume/internal';
        // New same-origin tab preserves the current POS order, PIN state and local data.
        if (pos) { a.target = 'gl-consume-pos-' + pos[1]; a.rel = 'opener'; }
        document.body.append(a);
        if (prep) {
            // Keep the OWL root untouched; position the controls in a measured
            // free header gap instead of hard-coding x=300px. On narrow screens
            // both shortcuts share a compact dock, not two overlapping overlays.
            a.classList.add('gl-consume-prep');
            const dock = document.createElement('nav');
            dock.id = 'gl-consume-prep-dock';
            dock.setAttribute('aria-label', 'Sudhaus Navigation');
            dock.append(a); document.body.append(dock);
            let scheduled = false;
            const stageText = /^(to prepare|completed|zuzubereiten|in vorbereitung|vorzubereiten|fertig|abgeschlossen|erledigt|in bearbeitung)(?:\s*\d+)?$/i;
            function layout() {
                scheduled = false;
                const music = document.getElementById('gl-sudhaus-music-navigation');
                // The old music module also appends its own link outside OWL.
                // Keep its ID, link, and event handlers; coordinate both controls.
                if (music && music.parentElement !== dock) dock.prepend(music);
                const candidates = [...document.querySelectorAll('button,a,[role=button],span,div')].filter(el => {
                    if (dock.contains(el) || el.contains(dock) || el.children.length > 4) return false;
                    const r = el.getBoundingClientRect();
                    return r.width > 0 && r.height > 0 && r.top >= 0 && r.top < 90 && r.bottom <= 120 && stageText.test(el.textContent.trim().replace(/\s+/g,' '));
                });
                const tabs = candidates.map(el => el.closest('button,a,[role=button]') || el).map(el=>el.getBoundingClientRect());
                const first = tabs.sort((x,y)=>x.left-y.left)[0];
                // Determine the right edge of the sidebar toggle from real controls.
                const leftControls = [...document.querySelectorAll('button,a,[role=button]')].filter(el=>!dock.contains(el)).map(el=>el.getBoundingClientRect()).filter(r=>r.width>0&&r.height>0&&r.left<100&&r.top>=0&&r.top<75&&r.bottom<=120&&r.right<180);
                const left = Math.max(12,...leftControls.map(r=>r.right+12),96);
                const width = dock.scrollWidth;
                const fits = first && first.left-left >= width+12 && first.height>=20;
                dock.classList.toggle('gl-prep-in-header',Boolean(fits));
                if(fits){
                    dock.style.left=`${left}px`;
                    dock.style.top=`${Math.max(4,first.top+(first.height-dock.offsetHeight)/2)}px`;
                }else{dock.style.removeProperty('left');dock.style.removeProperty('top');}
                dock.hidden = Boolean(document.querySelector('.modal.show, .o_dialog:not(.d-none)'));
            }
            function schedulePrep(){if(!scheduled){scheduled=true;requestAnimationFrame(layout);}}
            new MutationObserver(records=>{if(records.some(r=>!dock.contains(r.target)))schedulePrep();}).observe(document.body,{childList:true,subtree:true,characterData:true});
            addEventListener('resize',schedulePrep);schedulePrep();return;
        }
        let pending = false;
        function place() {
            pending = false;
            const login = /\/login(?:\/|$)/.test(location.pathname);
            const candidates = [...document.querySelectorAll('button,a,span,div')].filter(el => {
                if (el === a || el.children.length > 4 || !el.getClientRects().length) return false;
                const t = el.textContent.trim().replace(/\s+/g,' ');
                return login ? /^(Kasse öffnen|Open Register|Open Cash Register)$/i.test(t) : /^(Direktverkauf|Direct Sale|Direct sale)$/i.test(t);
            });
            const target = candidates.find(el => el.matches('button,a')) || candidates.find(el => el.classList.contains('badge')) || candidates.at(-1);
            a.classList.remove('gl-consume-positioned');
            a.style.removeProperty('left'); a.style.removeProperty('top');
            if (target) {
                const box = (login ? target.closest('button,a,.card') || target : target).getBoundingClientRect();
                const x = box.right + 8, y = box.top + (box.height - a.offsetHeight)/2;
                const fits = x + a.offsetWidth + 8 < innerWidth && y >= 0 && y + a.offsetHeight < innerHeight;
                if (fits) { a.classList.add('gl-consume-positioned'); a.style.left = `${x}px`; a.style.top = `${y}px`; }
            }
            // Avoid covering modal dialogs/payment controls. Show only on login or product/direct-sale screen.
            const modal = document.querySelector('.modal.show, .o_dialog:not(.d-none)');
            a.hidden = Boolean(modal || (!login && !target));
        }
        function schedule() { if (!pending) { pending = true; requestAnimationFrame(place); } }
        new MutationObserver(records => { if (records.some(r => r.target !== a && !a.contains(r.target))) schedule(); }).observe(document.body,{childList:true,subtree:true,characterData:true});
        addEventListener('resize',schedule); addEventListener('popstate',schedule); schedule();
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',start,{once:true}); else start();
})();
