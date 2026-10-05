'use strict';

var IS_GAME = typeof GetParentResourceName === 'function';
var RES = IS_GAME ? GetParentResourceName() : 'qb-gopostal';

function el(id) { return document.getElementById(id); }

var VIEWS = { route: el('view-route'), done: el('view-done') };
var state = { gen: 0, endsAt: 0, timer: null, payout: 0, target: 0, countUp: null };

// What the player does next: icon from the sprite + the instruction
var STEPS = {
    drive: { icon: 'i-truck', text: function () { return 'Follow the GPS to the stop'; } },
    pickup: { icon: 'i-box', text: function (d) { return 'Grab a package from the back of the ' + (d.routeType === 'Bulk' ? 'truck' : 'van'); } },
    ring: { icon: 'i-bell', text: function () { return 'Ring the door for a signature'; } },
    signing: { icon: 'i-pen', text: function () { return 'The recipient is coming to sign'; } },
    deliver: { icon: 'i-door', text: function () { return 'Leave the package at the door'; } },
    'return': { icon: 'i-depot', text: function () { return 'Return to the depot to clock out'; } },
    collect: { icon: 'i-cash', text: function () { return 'Collect your pay at the depot'; } }
};

var PAY_STATES = {
    paid: { text: 'Paid to your bank', cls: 'ok', icon: 'i-check' },
    failed: { text: 'Payment failed, collect it at the depot', cls: 'bad', icon: 'i-alert' },
    unknown: { text: 'Payment status unknown, contact staff', cls: 'warn', icon: 'i-alert' },
    pending: { text: 'Processing payment', cls: '', icon: 'i-clock' }
};

var SEGMENTS = { done: 1, 'done-dmg': 1, now: 1, 'now-dmg': 1, todo: 1 };

function owns(n) { return typeof n === 'string' && Object.prototype.hasOwnProperty.call(VIEWS, n); }

function showView(n) {
    if (!owns(n)) { n = 'route'; }
    Object.keys(VIEWS).forEach(function (k) { VIEWS[k].classList.toggle('hidden', k !== n); });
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

function text(v, d) { return typeof v === 'string' && v !== '' ? v : d; }

function money(n) { return '$' + Math.round(n).toLocaleString('en-US'); }

function setAccent(c) {
    if (typeof c !== 'string' || !/^#[0-9a-fA-F]{6}$/.test(c)) { return; }
    var root = document.documentElement.style;
    var rgb = [1, 3, 5].map(function (i) { return parseInt(c.substr(i, 2), 16); }).join(', ');
    root.setProperty('--accent', c);
    root.setProperty('--accent-soft', 'rgba(' + rgb + ', 0.16)');
}

function tick(node, value) {
    if (node.textContent === value) { return; }
    node.textContent = value;
    node.classList.remove('tick');
    void node.offsetWidth;
    node.classList.add('tick');
}

function setIcon(node, id) { node.setAttribute('href', '#' + id); }

// Distance: hero number + unit, km from 1000 m
function renderDistance(d) {
    var m = num(d, -1);
    var box = el('dist');
    box.classList.toggle('hidden', m < 0);
    if (m < 0) { return; }
    if (m >= 1000) {
        tick(el('distance'), (m / 1000).toFixed(1));
        el('dist-unit').textContent = 'km';
    } else {
        tick(el('distance'), String(Math.round(m)));
        el('dist-unit').textContent = 'm';
    }
}

function renderTrack(list) {
    var box = el('segments');
    var states = Array.isArray(list) ? list : [];
    while (box.children.length > states.length) { box.removeChild(box.lastChild); }
    while (box.children.length < states.length) {
        var seg = document.createElement('span');
        box.appendChild(seg);
    }
    states.forEach(function (s, i) {
        var st = typeof s === 'string' && SEGMENTS[s] ? s : 'todo';
        box.children[i].className = 'seg seg-' + st;
    });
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
    var row = el('express');
    el('timer').textContent = m + ':' + (s < 10 ? '0' : '') + s;
    row.classList.toggle('critical', left > 0 && left < 60);
    row.classList.toggle('missed', left === 0);
    el('express-label').textContent = left === 0 ? 'Express bonus missed' : 'Express window';
    if (left <= 0) { stopTimer(); }
}

function startTimer(seconds) {
    var row = el('express');
    if (typeof seconds !== 'number' || !isFinite(seconds)) {
        stopTimer();
        row.classList.add('hidden');
        return;
    }
    row.classList.remove('hidden');
    var endsAt = Date.now() + Math.max(0, seconds) * 1000;
    // Updates arrive every few hundred ms; only resync on real drift
    if (state.timer && Math.abs(endsAt - state.endsAt) < 1500) { return; }
    stopTimer();
    state.endsAt = endsAt;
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

function countPayout(target) {
    if (target === state.target) { return; }
    state.target = target;
    if (state.countUp) { cancelAnimationFrame(state.countUp); }
    var from = state.payout;
    var start = performance.now();
    var dur = 900;
    var node = el('payout');
    function frame(now) {
        var t = Math.min(1, (now - start) / dur);
        var eased = 1 - Math.pow(1 - t, 3);
        node.textContent = money(from + (target - from) * eased);
        if (t < 1) {
            state.countUp = requestAnimationFrame(frame);
        } else {
            state.countUp = null;
            state.payout = target;
        }
    }
    state.countUp = requestAnimationFrame(frame);
}

function renderBreakdown(b) {
    var d = b && typeof b === 'object' ? b : {};
    el('bd-deliveries').textContent = money(Math.max(0, num(d.deliveries, 0)));
    el('bd-bonus').textContent = money(Math.max(0, num(d.routeBonus, 0)));
    var express = d.expressBonus;
    el('bd-express-row').classList.toggle('hidden', typeof express !== 'number');
    el('bd-express').textContent = money(Math.max(0, num(express, 0)));
    el('bd-express-row').classList.toggle('lost', express === 0);
    var lost = Math.max(0, num(d.lost, 0));
    el('bd-lost-row').classList.toggle('hidden', lost === 0);
    el('bd-lost').textContent = '-' + money(lost);
}

function renderObjective(d) {
    var step = typeof d.step === 'string' && STEPS[d.step] ? STEPS[d.step] : null;
    var nodes = [el('objective'), el('done-objective')];
    nodes.forEach(function (n) { n.classList.toggle('hidden', !step); });
    if (!step) { return; }
    var line = step.text({ place: text(d.place, 'the next stop'), routeType: d.routeType });
    el('obj-text').textContent = line;
    el('done-obj-text').textContent = line;
    setIcon(el('obj-icon'), step.icon);
    setIcon(el('done-obj-icon'), step.icon);
    var m = num(d.distance, -1);
    el('done-obj-dist').textContent = m < 0 ? '' : (m >= 1000 ? (m / 1000).toFixed(1) + ' km' : Math.round(m) + ' m');
}

function apply(d) {
    if (!d || typeof d !== 'object') { return; }
    el('route-name').textContent = text(d.route, 'Route');
    el('tracker').setAttribute('data-route', text(d.routeType, 'Standard'));
    el('level').textContent = String(Math.max(1, Math.floor(num(d.level, 1))));

    var total = Math.max(0, Math.floor(num(d.total, 0)));
    var remaining = Math.max(0, Math.floor(num(d.remaining, 0)));
    var current = Math.min(total, total - remaining + 1);
    el('stop-no').textContent = String(Math.max(1, current));
    el('stop-total').textContent = String(total);
    tick(el('earned'), money(Math.max(0, num(d.earned, 0))));
    renderTrack(d.track);

    el('place').textContent = text(d.place, '');
    renderDistance(d.distance);
    renderObjective(d);

    var fragile = d.routeType === 'Fragile';
    var damagedNow = Array.isArray(d.track) && d.track.indexOf('now-dmg') !== -1;
    el('cargo-row').classList.toggle('hidden', !fragile);
    el('cargo').textContent = damagedNow ? 'Damaged' : 'Intact';
    el('cargo-row').classList.toggle('damaged', damagedNow);

    startTimer(d.expressRemaining);

    var into = Math.max(0, num(d.xpInto, 0));
    var need = Math.max(0, num(d.xpNeed, 0));
    var ratio = need > 0 ? Math.min(1, into / need) : 1;
    el('xp-fill').style.transform = 'scaleX(' + ratio + ')';
    el('xp-text').textContent = need > 0 ? Math.round(into).toLocaleString('en-US') + ' / ' + Math.round(need).toLocaleString('en-US') + ' XP' : 'Max level';

    var payout = Math.max(0, num(d.payout, 0));
    if (d.mode === 'done') { countPayout(payout); }
    renderBreakdown(d.breakdown);
    var gained = Math.max(0, Math.floor(num(d.xpGained, 0)));
    el('xp-gained').textContent = '+' + gained.toLocaleString('en-US') + ' XP';
    var pay = PAY_STATES[d.payState] || PAY_STATES.pending;
    var status = el('pay-status');
    el('pay-status-text').textContent = pay.text;
    setIcon(el('pay-icon'), pay.icon);
    status.className = 'pay-status' + (pay.cls ? ' ' + pay.cls : '');
    el('payout').classList.toggle('owed', pay.cls !== 'ok');
}

function openPanel(data) {
    state.gen += 1;
    var d = data && typeof data === 'object' ? data : {};
    if (state.countUp) { cancelAnimationFrame(state.countUp); }
    state.countUp = null;
    state.payout = d.mode === 'done' ? Math.max(0, num(d.payout, 0)) : 0;
    state.target = state.payout;
    el('payout').textContent = money(state.payout);
    showView(owns(d.mode) ? d.mode : 'route');
    apply(d);
    el('tracker').classList.add('visible');
}

function closePanel() {
    state.gen += 1;
    stopTimer();
    el('tracker').classList.remove('visible');
}

window.addEventListener('message', function (event) {
    var msg = event.data;
    if (!msg || typeof msg !== 'object') { return; }
    if (msg.action === 'config') {
        setAccent(msg.accent);
        if (typeof msg.closeKey === 'string' && msg.closeKey !== '') { pad.closeKey = msg.closeKey.toUpperCase(); }
    } else if (msg.action === 'trackerShow') {
        openPanel(msg.data);
    } else if (msg.action === 'trackerUpdate') {
        if (msg.data && typeof msg.data === 'object') {
            if (owns(msg.data.mode)) { showView(msg.data.mode); }
            apply(msg.data);
        }
    } else if (msg.action === 'trackerHide') {
        closePanel();
    } else if (msg.action === 'promptShow') {
        showPrompt(msg.options, msg.selected);
    } else if (msg.action === 'promptHide') {
        el('prompt').classList.remove('visible');
    } else if (msg.action === 'tabletShow') {
        openPad(msg.data);
    } else if (msg.action === 'tabletHide') {
        hidePad();
    }
});


// ---------- Interaction prompt ----------
function showPrompt(options, selected) {
    var list = Array.isArray(options) ? options : [];
    var sel = Math.max(1, Math.floor(num(selected, 1)));
    var box = el('prompt-rows');
    while (box.firstChild) { box.removeChild(box.firstChild); }
    list.forEach(function (label, i) {
        var row = document.createElement('div');
        row.className = 'prompt-row' + (i + 1 === sel ? ' is-selected' : '');
        var keycap = document.createElement('span');
        keycap.className = 'keycap';
        keycap.textContent = 'E';
        var text = document.createElement('span');
        text.className = 'prompt-label';
        text.textContent = String(label);
        row.appendChild(keycap);
        row.appendChild(text);
        box.appendChild(row);
    });
    el('prompt-hint').classList.toggle('hidden', list.length < 2);
    el('prompt').classList.toggle('visible', list.length > 0);
}

// ---------- Tablet ----------
var TABS = ['routes', 'profile', 'stats', 'board'];
var TYPE_ICONS = { Standard: 'i-box', Fragile: 'i-glass', Express: 'i-clock', Signature: 'i-pen', Bulk: 'i-truck' };
var STOP_PILLS = {
    done: { text: 'Delivered', cls: 'pill-done' },
    'done-dmg': { text: 'Damaged', cls: 'pill-dmg' },
    now: { text: 'Current', cls: 'pill-now' },
    'now-dmg': { text: 'Damaged', cls: 'pill-dmg' },
    todo: { text: 'Pending', cls: 'pill-todo' }
};
var pad = { open: false, tab: 'routes', data: null, cooldownEnds: 0, waiting: false, expressEnds: 0, timer: null, closeKey: 'F7' };

function fmtInt(n) { return Math.round(n).toLocaleString('en-US'); }

function make(tag, cls, value) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (value !== undefined && value !== null) { n.textContent = String(value); }
    return n;
}

function icon(id) {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    var use = document.createElementNS(ns, 'use');
    svg.setAttribute('class', 'icon');
    use.setAttribute('href', '#' + id);
    svg.appendChild(use);
    return svg;
}

function clear(node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
}

function clock(seconds) {
    var t = Math.max(0, Math.ceil(seconds));
    var m = Math.floor(t / 60);
    var s = t % 60;
    return m + ':' + (s < 10 ? '0' : '') + s;
}

function meters(m) { return m >= 1000 ? (m / 1000).toFixed(1) + ' km' : Math.round(m) + ' m'; }

function selectTab(name, focus) {
    if (TABS.indexOf(name) === -1) { name = 'routes'; }
    pad.tab = name;
    TABS.forEach(function (t) { el('tab-' + t).classList.toggle('hidden', t !== name); });
    Array.prototype.forEach.call(document.querySelectorAll('.nav-btn'), function (b) {
        var on = b.getAttribute('data-tab') === name;
        b.setAttribute('aria-selected', on ? 'true' : 'false');
        b.tabIndex = on ? 0 : -1;
        if (on && focus) { b.focus(); }
    });
}

function cooldownLeft() { return Math.max(0, (pad.cooldownEnds - Date.now()) / 1000); }

// Why a route cannot start right now; null when it can
function startBlock(d) {
    if (!d.atDepot) {
        var dist = num(d.depotDistance, -1);
        return { icon: 'i-depot', text: 'Go to the GoPostal depot to start a route' + (dist >= 0 ? ' (' + meters(dist) + ')' : '') };
    }
    var cd = cooldownLeft();
    if (cd > 0) { return { icon: 'i-clock', text: 'Next route available in ' + clock(cd) }; }
    return null;
}

function renderStatus(d) {
    var a = d.active && typeof d.active === 'object' ? d.active : null;
    var block = a ? null : startBlock(d);
    var line;
    if (a && a.mode === 'done') {
        line = a.payState === 'failed'
            ? { icon: 'i-cash', text: 'Route complete: collect your pay at the depot', ready: false }
            : { icon: 'i-depot', text: 'Route complete: return to the depot to clock out', ready: true };
    } else if (a) {
        line = { icon: 'i-truck', text: 'Route in progress: the tracker shows your next stop', ready: true };
    } else if (block) {
        line = { icon: block.icon, text: block.text, ready: false };
    } else {
        line = { icon: 'i-check', text: d.choice === false ? 'At the depot: dispatch assigns a route for your level' : 'At the depot: pick a route to start', ready: true };
    }
    var status = el('route-status');
    status.classList.toggle('ready', line.ready);
    status.classList.toggle('blocked', !line.ready);
    setIcon(el('route-status-icon'), line.icon);
    el('route-status-text').textContent = line.text;
    var dispatch = el('dispatch-btn');
    dispatch.classList.toggle('hidden', !!a || d.choice !== false);
    dispatch.disabled = !!block;
}

// What every route shares is shown once above the cards; a card only shows what is its own
function payChips(pay) {
    var lo = num(pay.minStops, 0);
    var hi = num(pay.maxStops, 0);
    return [
        { t: lo === hi ? lo + ' stops' : lo + '-' + hi + ' stops' },
        { t: money(num(pay.perPackage, 0)) + ' per parcel', c: 'money' },
        { t: '+' + money(num(pay.routeBonus, 0)) + ' route bonus', c: 'money' }
    ];
}

function chipsFor(r, pay) {
    var list = [{ t: r.truck ? 'Box truck' : 'Van' }];
    if (r.type === 'Express') { list.push({ t: clock(num(pay.expressSeconds, 0)) + ' for +' + money(num(pay.expressBonus, 0)), c: 'extra' }); }
    if (r.type === 'Fragile') { list.push({ t: '-' + num(pay.fragileCut, 0) + '% per damaged parcel', c: 'extra' }); }
    if (r.type === 'Signature') { list.push({ t: 'Recipient signs', c: 'extra' }); }
    return list;
}

function fillChips(box, list) {
    clear(box);
    list.forEach(function (c) { box.appendChild(make('span', 'chip' + (c.c ? ' ' + c.c : ''), c.t)); });
}

function renderCards(d) {
    var box = el('route-cards');
    clear(box);
    var pay = d.pay && typeof d.pay === 'object' ? d.pay : {};
    var block = startBlock(d);
    fillChips(el('pay-summary'), payChips(pay));
    (Array.isArray(d.routes) ? d.routes : []).forEach(function (r) {
        if (!r || typeof r !== 'object') { return; }
        var unlocked = r.unlocked === true;
        var card = make('div', 'card' + (unlocked ? '' : ' locked'));
        var top = make('div', 'card-top');
        var badge = make('span', 'card-icon');
        badge.appendChild(icon(TYPE_ICONS[r.type] || 'i-box'));
        top.appendChild(badge);
        if (!unlocked) {
            var lock = make('span', 'card-lock');
            lock.appendChild(icon('i-lock'));
            lock.appendChild(make('span', null, 'LVL ' + num(r.unlock, 1)));
            top.appendChild(lock);
        }
        card.appendChild(top);
        card.appendChild(make('div', 'card-title', text(r.label, String(r.type))));
        card.appendChild(make('div', 'card-info', text(r.info, '')));
        var chips = make('div', 'chips');
        fillChips(chips, chipsFor(r, pay));
        card.appendChild(chips);
        if (d.choice !== false) {
            var btn = make('button', 'btn', unlocked ? 'Start route' : 'Unlocks at level ' + num(r.unlock, 1));
            btn.type = 'button';
            btn.disabled = !unlocked || !!block;
            btn.setAttribute('data-start', String(r.type));
            card.appendChild(btn);
        }
        box.appendChild(card);
    });
}

function renderRoutes(d) {
    var a = d.active && typeof d.active === 'object' ? d.active : null;
    renderStatus(d);
    el('route-cards').classList.toggle('hidden', !!a);
    el('pay-summary').classList.toggle('hidden', !!a);
    el('active-route').classList.toggle('hidden', !a);
    pad.expressEnds = 0;
    if (!a) {
        renderCards(d);
        return;
    }
    el('active-name').textContent = text(a.route, 'Route');
    var total = Math.max(0, Math.floor(num(a.total, 0)));
    var done = Math.max(0, total - Math.max(0, Math.floor(num(a.remaining, 0))));
    el('active-stops').textContent = done + ' / ' + total;
    el('active-earned').textContent = money(Math.max(0, num(a.earned, 0)));
    var timed = typeof a.expressRemaining === 'number' && a.mode !== 'done';
    el('active-timer-box').classList.toggle('hidden', !timed);
    if (timed) {
        pad.expressEnds = Date.now() + Math.max(0, a.expressRemaining) * 1000;
        el('active-timer').textContent = clock(a.expressRemaining);
    }
    var list = el('stop-list');
    clear(list);
    (Array.isArray(a.stops) ? a.stops : []).forEach(function (st, i) {
        var stop = st && typeof st === 'object' ? st : {};
        var state = typeof stop.state === 'string' && STOP_PILLS[stop.state] ? stop.state : 'todo';
        var li = make('li', 'stop' + (state === 'now' || state === 'now-dmg' ? ' now' : ''));
        li.appendChild(make('span', 'stop-no', i + 1));
        li.appendChild(make('span', 'stop-name', text(stop.label, 'Stop ' + (i + 1))));
        var showDist = typeof stop.distance === 'number' && state.indexOf('done') !== 0;
        li.appendChild(make('span', 'stop-dist num', showDist ? meters(stop.distance) : ''));
        li.appendChild(make('span', 'pill ' + STOP_PILLS[state].cls, STOP_PILLS[state].text));
        list.appendChild(li);
    });
}

function renderProfile(d) {
    var level = Math.max(1, Math.floor(num(d.level, 1)));
    var into = Math.max(0, num(d.xpInto, 0));
    var need = Math.max(0, num(d.xpNeed, 0));
    var ratio = need > 0 ? Math.min(1, into / need) : 1;
    el('profile-level').textContent = String(level);
    el('ring-fill').style.strokeDashoffset = String(439.82 * (1 - ratio));
    el('profile-xp').textContent = need > 0 ? fmtInt(into) + ' / ' + fmtInt(need) + ' XP' : 'Max level';
    var routes = (Array.isArray(d.routes) ? d.routes : []).filter(function (r) { return r && typeof r === 'object'; });
    routes.sort(function (a, b) { return num(a.unlock, 1) - num(b.unlock, 1); });
    var next = null;
    routes.forEach(function (r) { if (!next && r.unlocked !== true) { next = r; } });
    var line = need > 0 ? fmtInt(need - into) + ' XP to level ' + (level + 1) : 'You reached the top level';
    if (next) { line += '. Next unlock: ' + text(next.label, String(next.type)) + ' at level ' + num(next.unlock, 1); }
    el('profile-next').textContent = line;
    var list = el('unlock-list');
    clear(list);
    routes.forEach(function (r) {
        var open = r.unlocked === true;
        var li = make('li', 'unlock' + (open ? ' open' : '') + (r === next ? ' next' : ''));
        li.appendChild(make('span', 'unlock-lvl', 'LVL ' + num(r.unlock, 1)));
        li.appendChild(make('span', null, text(r.label, String(r.type))));
        var st = make('span', 'unlock-state');
        st.appendChild(icon(open ? 'i-check' : 'i-lock'));
        st.appendChild(make('span', null, open ? 'Unlocked' : 'Locked'));
        li.appendChild(st);
        list.appendChild(li);
    });
}

function renderStats(d) {
    var st = d.stats && typeof d.stats === 'object' ? d.stats : {};
    var packages = Math.max(0, num(st.packages, 0));
    var damaged = Math.max(0, num(st.damaged, 0));
    el('st-routes').textContent = fmtInt(Math.max(0, num(st.routes, 0)));
    el('st-packages').textContent = fmtInt(packages);
    el('st-damaged').textContent = fmtInt(damaged);
    el('st-rate').textContent = packages > 0 ? Math.round(damaged / packages * 100) + '% of packages' : 'No packages yet';
    el('st-earned').textContent = money(Math.max(0, num(st.earned, 0)));
    el('stats-note').classList.toggle('hidden', d.statsOk !== false);
}

function renderBoard(d) {
    var rows = (Array.isArray(d.board) ? d.board : []).filter(function (r) { return r && typeof r === 'object'; });
    var box = el('board-rows');
    clear(box);
    rows.forEach(function (r, i) {
        var row = make('div', 'board-row' + (r.you === true ? ' you' : ''));
        var cell = make('span');
        cell.appendChild(make('span', 'rank' + (i < 3 ? ' rank-' + (i + 1) : ''), i + 1));
        row.appendChild(cell);
        row.appendChild(make('span', null, text(r.name, 'Courier')));
        row.appendChild(make('span', null, Math.max(1, Math.floor(num(r.level, 1)))));
        row.appendChild(make('span', null, fmtInt(Math.max(0, num(r.xp, 0)))));
        row.appendChild(make('span', null, fmtInt(Math.max(0, num(r.routes, 0)))));
        box.appendChild(row);
    });
    el('board-empty').classList.toggle('hidden', rows.length > 0);
    var rank = Math.floor(num(d.rank, 0));
    el('your-rank').textContent = rank > 0 ? '#' + rank : '-';
}

function stopPadTimer() {
    if (pad.timer) {
        clearInterval(pad.timer);
        pad.timer = null;
    }
}

// Once a second: the express clock, and the cooldown until routes can start
function padTick() {
    var d = pad.data;
    if (!d) { return; }
    if (pad.expressEnds) { el('active-timer').textContent = clock((pad.expressEnds - Date.now()) / 1000); }
    if (pad.waiting) {
        renderStatus(d);
        if (cooldownLeft() <= 0) {
            pad.waiting = false;
            renderCards(d);
        }
    }
}

function openPad(data) {
    var d = data && typeof data === 'object' ? data : {};
    pad.data = d;
    pad.open = true;
    pad.cooldownEnds = Date.now() + Math.max(0, num(d.cooldown, 0)) * 1000;
    pad.waiting = cooldownLeft() > 0 && !d.active;
    el('pad-name').textContent = text(d.name, 'Courier');
    el('pad-level').textContent = String(Math.max(1, Math.floor(num(d.level, 1))));
    el('tracker-switch').setAttribute('aria-checked', d.tracker === false ? 'false' : 'true');
    renderRoutes(d);
    renderProfile(d);
    renderStats(d);
    renderBoard(d);
    el('pad').classList.add('visible');
    selectTab(pad.tab, false);
    stopPadTimer();
    pad.timer = setInterval(padTick, 1000);
}

function hidePad() {
    pad.open = false;
    stopPadTimer();
    el('pad').classList.remove('visible');
}

function requestClose() {
    if (!pad.open) { return; }
    hidePad();
    post('tabletClose');
}

el('pad-close').addEventListener('click', requestClose);

document.querySelector('.pad-nav').addEventListener('click', function (e) {
    var b = e.target.closest('.nav-btn');
    if (b) { selectTab(b.getAttribute('data-tab'), false); }
});

el('route-cards').addEventListener('click', function (e) {
    var b = e.target.closest('[data-start]');
    if (!b || b.disabled || !pad.open) { return; }
    hidePad();
    post('startRoute', { type: b.getAttribute('data-start') });
});

el('dispatch-btn').addEventListener('click', function () {
    if (el('dispatch-btn').disabled || !pad.open) { return; }
    hidePad();
    post('startRoute', { type: null });
});

el('tracker-switch').addEventListener('click', function () {
    var sw = el('tracker-switch');
    var on = sw.getAttribute('aria-checked') !== 'true';
    sw.setAttribute('aria-checked', on ? 'true' : 'false');
    post('tracker', { visible: on });
});

document.addEventListener('keydown', function (e) {
    if (!pad.open) { return; }
    if (e.key === 'Escape' || String(e.key).toUpperCase() === pad.closeKey) {
        e.preventDefault();
        requestClose();
        return;
    }
    var onNav = e.target && e.target.classList && e.target.classList.contains('nav-btn');
    if (onNav && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
        e.preventDefault();
        var i = TABS.indexOf(pad.tab) + (e.key === 'ArrowDown' ? 1 : -1);
        selectTab(TABS[(i + TABS.length) % TABS.length], true);
    }
});

// ---------- Start ----------
var SAMPLE_ROUTES = [
    { type: 'Standard', label: 'Standard Route', info: 'Door-to-door parcels around the city.', unlock: 1, unlocked: true, truck: false },
    { type: 'Fragile', label: 'Fragile Route', info: 'Crashing the van damages the next package and cuts its pay.', unlock: 1, unlocked: true, truck: false },
    { type: 'Express', label: 'Express Route', info: 'Beat the clock for an express bonus.', unlock: 3, unlocked: true, truck: false },
    { type: 'Signature', label: 'Signature Route', info: 'The recipient comes out to sign for each parcel.', unlock: 5, unlocked: false, truck: false },
    { type: 'Bulk', label: 'Bulk Freight', info: 'Heavy freight in a box truck.', unlock: 8, unlocked: false, truck: true }
];

var SAMPLE_PAD = {
    name: 'Tony Delgado', level: 4, xp: 520, xpInto: 70, xpNeed: 250, routes: SAMPLE_ROUTES, choice: true,
    pay: { perPackage: 85, routeBonus: 250, expressBonus: 300, expressSeconds: 600, fragileCut: 50, minStops: 5, maxStops: 8 },
    stats: { routes: 23, packages: 151, damaged: 9, earned: 19860 }, statsOk: true, rank: 4,
    board: [
        { name: 'Maria Santos', level: 10, xp: 3120, routes: 88 },
        { name: 'Dwayne Fox', level: 8, xp: 1910, routes: 61 },
        { name: 'Lena Petrova', level: 7, xp: 1420, routes: 47 },
        { name: 'Tony Delgado', level: 4, xp: 520, routes: 23, you: true },
        { name: 'Sam Okafor', level: 3, xp: 300, routes: 12 }
    ],
    cooldown: 0, atDepot: true, depotDistance: 2, tracker: true
};

if (IS_GAME) {
    post('uiReady');
} else {
    document.body.classList.add('preview');
    if (location.hash === '#tablet') {
        openPad(SAMPLE_PAD);
    } else {
        openPanel({
            route: 'Express Route',
            routeType: 'Express',
            mode: 'route',
            remaining: 5,
            total: 7,
            track: ['done', 'done', 'now', 'todo', 'todo', 'todo', 'todo'],
            earned: 170,
            level: 3,
            xpInto: 120,
            xpNeed: 200,
            broken: 0,
            payState: 'pending',
            step: 'drive',
            place: 'Mirror Park Blvd',
            distance: 640,
            expressRemaining: 412
        });
    }
}
