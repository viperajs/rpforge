'use strict';

(function () {
    function el(id) { return document.getElementById(id); }

    var RES = (typeof GetParentResourceName === 'function') ? GetParentResourceName() : 'qb-fishingjob';
    var CLOSE_FALLBACK_MS = 400;
    var panel = el('panel');
    var VIEWS = { market: el('view-market'), rental: el('view-rental') };
    var TITLES = { market: 'Fish Market', rental: 'Boat Rental' };
    var STATUS_TEXT = {
        none: 'You have no rented boat.',
        active: 'Boat rented. Park it at the pier to return it.',
        refund_due: 'Your deposit is ready to be refunded.',
        paying: 'Refund is under staff review.',
        pending: 'Rental payment is under staff review.'
    };
    var state = { open: false, mode: 'market', gen: 0, busy: false, closeTimer: null, closeGen: -1 };

    function owns(n) { return typeof n === 'string' && Object.prototype.hasOwnProperty.call(VIEWS, n); }

    function showView(n) {
        if (!owns(n)) { n = 'market'; }
        Object.keys(VIEWS).forEach(function (k) { VIEWS[k].classList.toggle('hidden', k !== n); });
        el('panel-title').textContent = TITLES[n];
        state.mode = n;
    }

    function setMessage(text, kind) {
        var m = el('message');
        m.textContent = typeof text === 'string' ? text : '';
        m.className = 'message' + (kind ? ' ' + kind : '');
    }

    function setBusy(b) {
        state.busy = b;
        var buttons = document.querySelectorAll('#panel button.btn');
        for (var i = 0; i < buttons.length; i++) {
            if (b) { buttons[i].disabled = true; } else if (buttons[i].dataset.empty !== '1') { buttons[i].disabled = false; }
        }
    }

    function post(name, payload) {
        return fetch('https://' + RES + '/' + name, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json; charset=UTF-8' },
            body: JSON.stringify(payload || {})
        }).then(function (r) { return r.json(); });
    }

    function money(n) { return '$' + (Number(n) || 0); }

    function renderMarket(data) {
        var rows = el('market-rows');
        while (rows.firstChild) { rows.removeChild(rows.firstChild); }
        var list = (data && Array.isArray(data.market)) ? data.market : [];
        el('market-hold').textContent = 'Cooler: ' + (Number(data && data.total) || 0) + ' / ' + (Number(data && data.capacity) || 0);
        list.forEach(function (f, index) {
            if (!f || typeof f.key !== 'string') { return; }
            var owned = Number(f.amount) || 0;
            var tr = document.createElement('tr');
            tr.style.animationDelay = (index * 45) + 'ms';
            var tdName = document.createElement('td'); tdName.textContent = String(f.label);
            var tdPrice = document.createElement('td'); tdPrice.textContent = money(f.price);
            var tdOwned = document.createElement('td'); tdOwned.textContent = String(owned);
            var tdInput = document.createElement('td');
            var input = document.createElement('input');
            input.type = 'number'; input.min = '1'; input.step = '1';
            input.value = String(Math.max(1, owned));
            tdInput.appendChild(input);
            var tdBtn = document.createElement('td');
            var btn = document.createElement('button');
            btn.className = 'btn'; btn.type = 'button'; btn.textContent = 'Sell';
            btn.dataset.empty = owned > 0 ? '0' : '1';
            btn.disabled = state.busy || owned <= 0;
            btn.addEventListener('click', function () { sell(f.key, parseInt(input.value, 10)); });
            tdBtn.appendChild(btn);
            tr.appendChild(tdName); tr.appendChild(tdPrice); tr.appendChild(tdOwned); tr.appendChild(tdInput); tr.appendChild(tdBtn);
            rows.appendChild(tr);
        });
    }

    function renderRental(rental) {
        var r = (rental && typeof rental === 'object') ? rental : {};
        var status = Object.prototype.hasOwnProperty.call(STATUS_TEXT, r.status) ? r.status : 'none';
        el('rental-status').textContent = STATUS_TEXT[status];
        el('rental-deposit').textContent = status === 'refund_due'
            ? 'Refund: ' + money(r.refund)
            : 'Deposit: ' + money(r.deposit) + ' (bank, refunded on return)';
        el('btn-rent').classList.toggle('hidden', status !== 'none');
        el('btn-return').classList.toggle('hidden', status !== 'active');
        el('btn-claim').classList.toggle('hidden', status !== 'refund_due');
    }

    function handleReply(gen, res) {
        if (gen !== state.gen || !state.open) { return; }
        setBusy(false);
        if (!res || typeof res !== 'object' || res.stale) { return; }
        if (res.market) { renderMarket(res); }
        if (res.rental) { renderRental(res.rental); }
        if (res.ok) {
            setMessage(res.message || 'Done.', 'success');
        } else {
            if (owns(res.mode)) { showView(res.mode); }
            setMessage(res.error || 'Request failed.', 'error');
        }
    }

    function request(name, payload) {
        if (!state.open || state.busy) { return; }
        var gen = state.gen;
        setBusy(true);
        setMessage('', '');
        post(name, payload).then(function (res) {
            handleReply(gen, res);
        }).catch(function () {
            if (gen !== state.gen || !state.open) { return; }
            setBusy(false);
            setMessage('Request failed.', 'error');
        });
    }

    function sell(key, amount) {
        if (!Number.isInteger(amount) || amount < 1 || amount > 1000) {
            setMessage('Enter a valid amount.', 'error');
            return;
        }
        request('sell', { fish: key, amount: amount });
    }

    function cancelPendingClose() {
        if (state.closeTimer !== null) {
            clearTimeout(state.closeTimer);
            state.closeTimer = null;
        }
        state.closeGen = -1;
        panel.classList.remove('closing');
    }

    function openPanel(data) {
        cancelPendingClose();
        state.gen += 1;
        state.open = true;
        setBusy(false);
        setMessage('', '');
        var mode = owns(data.mode) ? data.mode : 'market';
        var payload = (data.data && typeof data.data === 'object') ? data.data : {};
        showView(mode);
        if (mode === 'market') { renderMarket(payload); } else { renderRental(payload.rental); }
        panel.classList.remove('hidden');
    }

    // Immediate hide (Lua-initiated close; Lua already released focus).
    function hidePanel() {
        cancelPendingClose();
        state.gen += 1;
        state.open = false;
        setBusy(false);
        panel.classList.add('hidden');
    }

    // Finish an animated close exactly once, then let Lua release focus.
    function finishClose(gen) {
        if (state.closeGen !== gen) { return; }
        cancelPendingClose();
        panel.classList.add('hidden');
        post('close', {}).catch(function () {});
    }

    function closeMenu() {
        if (!state.open) { return; }
        state.gen += 1;
        state.open = false;
        setBusy(false);
        var gen = state.gen;
        state.closeGen = gen;
        panel.classList.add('closing');
        state.closeTimer = setTimeout(function () { finishClose(gen); }, CLOSE_FALLBACK_MS);
    }

    panel.addEventListener('animationend', function (event) {
        if (event.target !== panel || event.animationName !== 'panelOut') { return; }
        finishClose(state.closeGen);
    });

    window.addEventListener('message', function (event) {
        var data = event.data;
        if (!data || typeof data !== 'object' || typeof data.action !== 'string') { return; }
        if (data.action === 'open') {
            openPanel(data);
        } else if (data.action === 'close') {
            hidePanel();
        }
    });

    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') {
            closeMenu();
        }
    });

    el('btn-close').addEventListener('click', closeMenu);
    el('btn-rent').addEventListener('click', function () { request('rent', {}); });
    el('btn-return').addEventListener('click', function () { request('returnBoat', {}); });
    el('btn-claim').addEventListener('click', function () { request('claim', {}); });

    post('uiReady', {}).catch(function () {});
})();