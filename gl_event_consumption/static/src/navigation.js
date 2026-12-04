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
        if (prep) { a.classList.add('gl-consume-prep'); return; }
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
