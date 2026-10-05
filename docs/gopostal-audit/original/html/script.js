'use strict';

var IS_GAME = typeof GetParentResourceName === 'function';
var RES = IS_GAME ? GetParentResourceName() : 'qb-gopostal';

function el(id) { return document.getElementById(id); }

var VIEWS = { route: el('view-route'), done: el('view-done') };
var state = { open: false, gen: 0, mode: 'route', endsAt: 0, timer: null };

function owns(n) { return typeof n === 'string' && Object.prototype.hasOwnProperty.call(VIEWS, n); }

function showView(n) {
    if (!owns(n)) { n = 'route'; }
    Object.keys(VIEWS).forEach(function (k) { VIEWS[k].classList.toggle('hidden', k !== n); });
    state.mode = n;
}

function post(name, body) {
    if (!IS_GAME) { return; }
    fetch('https://' + RES + '/' + name, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json; charset=UTF-8' },
        body: JSON.stringify(body || {})
    }).catch(function () {});
}

function num(v, d) {
    var n = Number(v);
    return isFinite(n) ? n : d;
}

function fmt(n) { return Math.round(n).toLocaleString('en-US'); }

function setAccent(c) {
    if (typeof c === 'string' && /^#[0-9a-fA-F]{6}$/.test(c)) {
        document.documentElement.style.setProperty('--accent', c);
    }
}

function tick(node, text) {
    if (node.textContent === text) { return; }
    node.textContent = text;
    node.classList.remove('tick');
    void node.offsetWidth;
    node.classList.add('tick');
}

function stopTimer() {
    if (state.timer) {
        clearInterval(state.timer);
        state.timer = null;
    }
}

function renderTimer() {
    var left = Math.max(0, Math.ceil((state.endsAt - Date.now()) / 1000));
    var m = Math.floor(left / 60);
    var s = left % 60;
    el('timer').textContent = m + ':' + (s < 10 ? '0' : '') + s;
    el('express').classList.toggle('critical', left < 60);
    if (left <= 0) { stopTimer(); }
}

function startTimer(seconds) {
    stopTimer();
    var row = el('express');
    if (typeof seconds !== 'number' || !isFinite(seconds)) {
        row.classList.add('hidden');
        return;
    }
    row.classList.remove('hidden');
    state.endsAt = Date.now() + Math.max(0, seconds) * 1000;
    renderTimer();
    var g = state.gen;
    var id = setInterval(function () {
        if (g !== state.gen) {
            clearInterval(id);
            return;
        }
        renderTimer();
    }, 250);
    state.timer = id;
}

function apply(d) {
    if (!d || typeof d !== 'object') { return; }
    el('route-name').textContent = typeof d.route === 'string' ? d.route : 'Route';
    var total = Math.max(0, Math.floor(num(d.total, 0)));
    var remaining = Math.max(0, Math.floor(num(d.remaining, 0)));
    tick(el('remaining'), String(remaining));
    el('total').textContent = '/ ' + total;
    el('level').textContent = String(Math.max(1, Math.floor(num(d.level, 1))));

    var into = Math.max(0, num(d.xpInto, 0));
    var need = Math.max(0, num(d.xpNeed, 0));
    var ratio = need > 0 ? Math.min(1, into / need) : 1;
    el('xp-fill').style.transform = 'scaleX(' + ratio + ')';
    el('xp-text').textContent = need > 0 ? fmt(into) + ' / ' + fmt(need) + ' XP' : 'Max level';

    var broken = Math.max(0, Math.floor(num(d.broken, 0)));
    el('broken').textContent = String(broken);
    el('broken-row').classList.toggle('hidden', broken === 0);

    startTimer(d.expressRemaining);

    el('payout').textContent = '$' + fmt(Math.max(0, num(d.payout, 0)));
    var status = el('pay-status');
    status.textContent = d.payPending ? 'Payment failed, collect at the depot' : 'Paid to bank';
    status.classList.toggle('failed', d.payPending === true);
}

function openPanel(data) {
    state.gen += 1;
    state.open = true;
    var d = data && typeof data === 'object' ? data : {};
    var mode = owns(d.mode) ? d.mode : 'route';
    showView(mode);
    apply(d);
    el('tablet').classList.add('visible');
}

function closePanel() {
    state.gen += 1;
    state.open = false;
    stopTimer();
    el('tablet').classList.remove('visible');
}

function closeMenu() {
    closePanel();
    post('close');
}

window.addEventListener('message', function (event) {
    var msg = event.data;
    if (!msg || typeof msg !== 'object') { return; }
    if (msg.action === 'config') {
        setAccent(msg.accent);
    } else if (msg.action === 'open') {
        openPanel(msg.data);
    } else if (msg.action === 'update') {
        if (msg.data && typeof msg.data === 'object') {
            if (owns(msg.data.mode)) { showView(msg.data.mode); }
            apply(msg.data);
        }
    } else if (msg.action === 'close') {
        closePanel();
    }
});

document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') {
        closeMenu();
    }
});

if (IS_GAME) {
    post('uiReady');
} else {
    document.body.classList.add('preview');
    openPanel({
        route: 'Express Route',
        mode: 'route',
        remaining: 4,
        total: 7,
        level: 3,
        xpInto: 120,
        xpNeed: 200,
        broken: 0,
        payout: 0,
        payPending: false,
        expressRemaining: 95
    });
}