(function () {
    var resourceName = (typeof GetParentResourceName === 'function')
        ? GetParentResourceName()
        : 'audit_delivery_job';

    var panel = document.getElementById('panel');
    var progressText = document.getElementById('progress-text');
    var progressBar = document.getElementById('progress-bar');
    var destinationEl = document.getElementById('destination');
    var earningsEl = document.getElementById('earnings');
    var lifetimeEl = document.getElementById('lifetime');
    var holdWrap = document.getElementById('hold-wrap');
    var holdBar = document.getElementById('hold-bar');
    var messageEl = document.getElementById('message');

    var earningsFrame = null;
    var earningsShown = 0;
    var messageTimer = null;
    var messageHideTimer = null;

    function num(value, fallback) {
        var n = Number(value);
        if (!isFinite(n)) return fallback;
        return n;
    }

    function str(value, fallback) {
        return (typeof value === 'string' && value.length > 0) ? value : fallback;
    }

    function animateEarnings(target) {
        if (earningsFrame !== null) {
            cancelAnimationFrame(earningsFrame);
            earningsFrame = null;
        }
        var start = earningsShown;
        var delta = target - start;
        if (delta === 0) {
            earningsEl.textContent = '$' + Math.round(target);
            return;
        }
        var startTime = null;
        var duration = 400;

        function step(ts) {
            if (startTime === null) startTime = ts;
            var t = Math.min(1, (ts - startTime) / duration);
            var current = start + delta * t;
            earningsShown = current;
            earningsEl.textContent = '$' + Math.round(current);
            if (t < 1) {
                earningsFrame = requestAnimationFrame(step);
            } else {
                earningsFrame = null;
                earningsShown = target;
            }
        }
        earningsFrame = requestAnimationFrame(step);
    }

    function hidePanel() {
        panel.classList.add('hidden');
        holdWrap.classList.add('hidden');
        holdBar.style.width = '0%';
    }

    function renderState(data) {
        if (!data || data.active !== true) {
            hidePanel();
            return;
        }

        var total = Math.max(1, num(data.total, 3));
        var delivered = Math.min(total, Math.max(0, num(data.delivered, 0)));
        var stage = data.stage === 'return' ? 'return' : 'deliver';

        progressText.textContent = delivered + ' / ' + total;
        progressBar.style.width = ((delivered / total) * 100) + '%';

        var destLabel = '-';
        if (data.destination && typeof data.destination === 'object') {
            destLabel = str(data.destination.label, '-');
        }
        destinationEl.textContent = (stage === 'return') ? 'Depot (return van)' : destLabel;

        animateEarnings(Math.max(0, num(data.earnings, 0)));

        var life = data.lifetime;
        var lifeDrops = (life && typeof life === 'object') ? Math.max(0, num(life.deliveries, 0)) : 0;
        var lifeCash = (life && typeof life === 'object') ? Math.max(0, num(life.earnings, 0)) : 0;
        lifetimeEl.textContent = Math.round(lifeDrops) + ' drops · $' + Math.round(lifeCash);

        panel.classList.remove('hidden');
    }

    function renderHold(value) {
        var v = Math.max(0, Math.min(1, num(value, 0)));
        if (v <= 0) {
            holdWrap.classList.add('hidden');
            holdBar.style.width = '0%';
            return;
        }
        holdWrap.classList.remove('hidden');
        holdBar.style.width = (v * 100) + '%';
    }

    function showMessage(text, kind) {
        if (messageTimer) { clearTimeout(messageTimer); messageTimer = null; }
        if (messageHideTimer) { clearTimeout(messageHideTimer); messageHideTimer = null; }

        messageEl.className = 'message';
        if (kind === 'success' || kind === 'error') {
            messageEl.classList.add(kind);
        }
        messageEl.textContent = text;
        messageEl.classList.remove('hidden');
        requestAnimationFrame(function () {
            messageEl.classList.add('show');
        });

        messageTimer = setTimeout(function () {
            messageEl.classList.remove('show');
            messageHideTimer = setTimeout(function () {
                messageEl.classList.add('hidden');
            }, 250);
        }, 3500);
    }

    window.addEventListener('message', function (event) {
        var data = event.data;
        if (!data || typeof data !== 'object') return;

        if (data.action === 'state') {
            renderState(data.data);
        } else if (data.action === 'hold') {
            renderHold(data.value);
        } else if (data.action === 'message') {
            if (typeof data.text === 'string' && data.text.length > 0) {
                showMessage(data.text, data.kind);
            }
        }
    });

    function ready() {
        fetch('https://' + resourceName + '/uiReady', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json; charset=UTF-8' },
            body: JSON.stringify({})
        }).catch(function () { /* NUI not available (browser preview) */ });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', ready);
    } else {
        ready();
    }
})();
