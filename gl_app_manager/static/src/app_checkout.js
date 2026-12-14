(() => {
    'use strict';
    const KEY = 'gl_app_checkout_flow_v2';
    const valid = token => /^[0-9a-f]{48}$/.test(token || '');
    const entry = document.getElementById('gl-app-entry');
    if (entry && location.pathname.endsWith('/groundlift/app/buy')) {
        const target = new URL(entry.href, location.href);
        try {
            if (valid(entry.dataset.flow)) {
                sessionStorage.setItem(KEY, entry.dataset.flow);
                target.hash = 'gl_app_flow=' + entry.dataset.flow;
            }
        } catch (_) {}
        location.replace(target.href);
        return;
    }
    let token;
    try { token = sessionStorage.getItem(KEY); } catch (_) { return; }
    if (!valid(token)) return; // Normal website tabs: no changes, no request.
    function isRegistration(form) {
        if (!(form instanceof HTMLFormElement) || form.id !== 'attendee_registration') return false;
        const u = new URL(form.action, location.href);
        return u.origin === location.origin && /\/event\/[^/]+\/registration\/confirm\/?$/.test(u.pathname);
    }
    function mark(form) {
        if (!isRegistration(form)) return;
        let input = form.querySelector('input[name="gl_app_flow"]');
        if (!input) { input = document.createElement('input'); input.type = 'hidden'; input.name = 'gl_app_flow'; form.append(input); }
        input.value = token;
    }
    // An ordinary event link opened later in the same tab must not inherit the flag.
    if (/\/event\//.test(location.pathname) && location.hash === '#gl_app_flow=' + token) {
        const eventPath = path => path.match(/\/event\/([^/]+)(?:\/|$)/)?.[1];
        const eventSlug = eventPath(location.pathname);
        // Preserve the explicit flag only for navigation to the same event's registration page.
        document.addEventListener('click', event => {
            const anchor = event.target instanceof Element ? event.target.closest('a[href]') : null;
            if (!anchor || anchor.target && anchor.target !== '_self') return;
            const dest = new URL(anchor.href, location.href);
            if (dest.origin === location.origin && eventPath(dest.pathname) === eventSlug && /\/register\/?$/.test(dest.pathname) && !dest.hash) {
                dest.hash = 'gl_app_flow=' + token;
                anchor.href = dest.href;
            }
        }, true);
        document.addEventListener('submit', event => mark(event.target), true);
        document.addEventListener('formdata', event => {
            if (isRegistration(event.target)) event.formData.set('gl_app_flow', token);
        }, true);
        const scan = () => document.querySelectorAll('form#attendee_registration').forEach(mark);
        scan();
        new MutationObserver(scan).observe(document.documentElement, {childList:true, subtree:true});
    }
    if (/\/shop\/confirmation\/?$/.test(location.pathname)) {
        // Never replace the standard confirmation unless the server validates the exact app order.
        fetch('/groundlift/app/checkout-result', {
            credentials:'same-origin', cache:'no-store', headers:{'X-Groundlift-Checkout':token},
        }).then(r => r.ok ? r.json() : null).then(result => {
            if (result && result.redirect === true) {
                try { sessionStorage.removeItem(KEY); } catch (_) {}
                location.replace('/groundlift/app/my-tickets');
            }
        }).catch(() => {}); // Payment confirmation remains available on any failure.
    }
})();
