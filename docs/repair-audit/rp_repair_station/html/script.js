(function () {
    'use strict';

    var RES = (typeof GetParentResourceName === 'function')
        ? GetParentResourceName()
        : 'rp_repair_station';

    var panel = document.getElementById('panel');
    var list = document.getElementById('services');
    var titleEl = document.getElementById('title');
    var cancelBtn = document.getElementById('cancel');
    var progress = document.getElementById('progress');
    var progressLabel = document.getElementById('progress-label');
    var progressBar = document.getElementById('progress-bar');

    var progressRaf = null;
    var closeTimer = null;
    var closeHandler = null;

    function post(name, data) {
        fetch('https://' + RES + '/' + name, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json; charset=UTF-8' },
            body: JSON.stringify(data || {})
        }).catch(function () { /* ignore */ });
    }

    function money(value) {
        var n = Number(value);
        if (!isFinite(n)) { n = 0; }
        return '$' + n.toLocaleString('en-US');
    }

    function clearCloseAnimation() {
        if (closeTimer !== null) {
            clearTimeout(closeTimer);
            closeTimer = null;
        }
        if (closeHandler) {
            panel.removeEventListener('animationend', closeHandler);
            closeHandler = null;
        }
        panel.classList.remove('closing');
    }

    function hidePanelNow() {
        clearCloseAnimation();
        panel.classList.add('hidden');
    }

    // Plays the exit animation, then hides. Focus is released by the client the
    // moment the close callback is sent, so this is purely visual.
    function animateHide() {
        if (panel.classList.contains('hidden') || panel.classList.contains('closing')) {
            return;
        }
        clearCloseAnimation();
        panel.classList.add('closing');

        closeHandler = function (event) {
            if (event.target !== panel || event.animationName !== 'panel-out') { return; }
            hidePanelNow();
        };
        panel.addEventListener('animationend', closeHandler);
        closeTimer = setTimeout(hidePanelNow, 300); // fallback
    }

    function showPanel() {
        clearCloseAnimation();
        panel.classList.remove('hidden');
        // restart entrance animation
        panel.style.animation = 'none';
        void panel.offsetWidth;
        panel.style.animation = '';
    }

    function renderServices(items) {
        list.textContent = '';
        if (!Array.isArray(items)) { return; }

        items.forEach(function (s) {
            if (!s || typeof s.id !== 'string') { return; }

            var row = document.createElement('button');
            row.type = 'button';
            row.className = 'service';

            var text = document.createElement('div');
            text.className = 'svc-text';

            var name = document.createElement('span');
            name.className = 'svc-name';
            name.textContent = String(s.label || s.id);

            var desc = document.createElement('span');
            desc.className = 'svc-desc';
            desc.textContent = String(s.description || '');

            text.appendChild(name);
            text.appendChild(desc);

            var price = document.createElement('span');
            price.className = 'svc-price';
            price.textContent = money(s.price);

            row.appendChild(text);
            row.appendChild(price);

            row.addEventListener('click', function () {
                if (panel.classList.contains('hidden') || panel.classList.contains('closing')) {
                    return;
                }
                animateHide();
                post('select', { id: s.id });
            });

            list.appendChild(row);
        });
    }

    function closeMenu() {
        if (panel.classList.contains('hidden') || panel.classList.contains('closing')) {
            return;
        }
        animateHide();
        post('close');
    }

    function stopProgress() {
        if (progressRaf !== null) {
            cancelAnimationFrame(progressRaf);
            progressRaf = null;
        }
        progress.classList.add('hidden');
        progressBar.style.width = '0%';
    }

    function startProgress(duration, label) {
        stopProgress();
        var total = Number(duration);
        if (!isFinite(total) || total < 250) { total = 5000; }
        progressLabel.textContent = String(label || 'Working...');
        progress.classList.remove('hidden');
        progress.style.animation = 'none';
        void progress.offsetWidth;
        progress.style.animation = '';

        var start = performance.now();
        var step = function (now) {
            var p = Math.min(1, (now - start) / total);
            progressBar.style.width = (p * 100).toFixed(1) + '%';
            if (p < 1) {
                progressRaf = requestAnimationFrame(step);
            } else {
                progressRaf = null;
            }
        };
        progressRaf = requestAnimationFrame(step);
    }

    window.addEventListener('message', function (event) {
        var data = event.data;
        if (!data || typeof data !== 'object' || typeof data.action !== 'string') { return; }

        switch (data.action) {
            case 'config':
                if (typeof data.title === 'string') { titleEl.textContent = data.title; }
                renderServices(data.services);
                break;
            case 'open':
                if (typeof data.title === 'string') { titleEl.textContent = data.title; }
                renderServices(data.services);
                showPanel();
                break;
            case 'close':
                if (!panel.classList.contains('hidden')) {
                    animateHide();
                } else {
                    hidePanelNow();
                }
                break;
            case 'progress':
                hidePanelNow();
                startProgress(data.duration, data.label);
                break;
            case 'progressStop':
                stopProgress();
                break;
            default:
                break;
        }
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            closeMenu();
        }
    });

    cancelBtn.addEventListener('click', closeMenu);

    hidePanelNow();
    progress.classList.add('hidden');
    post('ready');
})();
