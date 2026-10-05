'use strict';

var RESOURCE = typeof window.GetParentResourceName === 'function' ? window.GetParentResourceName() : null;
var PREVIEW = RESOURCE === null;
var SVG_NS = 'http://www.w3.org/2000/svg';
var SAFE_FILE = /^[a-z0-9_-]+$/i;

var config = { slots: 41, maxweight: 120000, hotbar: 5, accent: '#0a84ff', warnAt: 0.75, critAt: 0.9 };

var state = {
    open: false,
    closing: false,
    gen: 0,
    player: {},
    other: null,
    otherKey: '',
    menu: null,
    pending: null,
    drag: null,
    hoverNode: null
};

var memo = { player: {}, other: {}, hotbar: {} };
var closeTimer = null;

function el(id) { return document.getElementById(id); }

var dom = {
    inventory: el('inventory'),
    panel: el('panel'),
    gridPlayer: el('grid-player'),
    gridOther: el('grid-other'),
    playerWeightText: el('player-weight-text'),
    playerWeightBar: el('player-weight-bar'),
    otherTitle: el('other-title'),
    otherWeightText: el('other-weight-text'),
    otherWeightBar: el('other-weight-bar'),
    amount: el('amount'),
    hotbar: el('hotbar'),
    itembox: el('itembox'),
    required: el('required'),
    context: el('context'),
    menuUse: el('menu-use'),
    tooltip: el('tooltip'),
    tooltipTitle: el('tooltip-title'),
    tooltipDesc: el('tooltip-desc'),
    tooltipMeta: el('tooltip-meta'),
    ghost: el('ghost')
};

function post(name, data) {
    if (PREVIEW) {
        return Promise.resolve({ ok: true });
    }
    return fetch('https://' + RESOURCE + '/' + name, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json; charset=UTF-8' },
        body: JSON.stringify(data || {})
    }).then(function (response) {
        return response.json();
    }).catch(function () {
        return { ok: false };
    });
}

/* Data ------------------------------------------------------------------- */

function toMap(list) {
    var map = {};
    if (!Array.isArray(list)) {
        return map;
    }
    list.forEach(function (item) {
        if (item && typeof item.name === 'string' && Number(item.slot) >= 1) {
            map[Number(item.slot)] = item;
        }
    });
    return map;
}

function weightOf(items) {
    var total = 0;
    Object.keys(items).forEach(function (key) {
        var item = items[key];
        total += (Number(item.weight) || 0) * (Number(item.amount) || 0);
    });
    return total;
}

function kg(grams) {
    return (Math.max(0, grams) / 1000).toFixed(1);
}

function formatAmount(amount) {
    var n = Math.floor(Number(amount) || 0);
    return n.toLocaleString('en-US');
}

function itemAt(side, slot) {
    if (side === 'player') {
        return state.player[slot] || null;
    }
    return state.other && state.other.items[slot] ? state.other.items[slot] : null;
}

function typedAmount() {
    var n = Math.floor(Number(dom.amount.value));
    return isFinite(n) && n > 0 ? n : 0;
}

/* Rendering ---------------------------------------------------------------- */

function imageCandidates(item) {
    var list = [];
    if (SAFE_FILE.test(item.name)) {
        list.push('images/' + item.name + '.png');
    }
    if (typeof item.image === 'string') {
        var file = item.image.replace(/\.png$/i, '');
        if (SAFE_FILE.test(file) && file !== item.name) {
            list.push('images/' + file + '.png');
        }
    }
    list.push('images/default.png');
    return list;
}

function setImage(img, placeholder, item) {
    var key = item ? item.name + '|' + (item.image || '') : '';
    if (img.dataset.key === key) {
        return;
    }
    img.dataset.key = key;
    img.onerror = null;
    if (!item) {
        img.removeAttribute('src');
        img.classList.add('hidden');
        placeholder.classList.add('hidden');
        return;
    }
    var list = imageCandidates(item);
    var index = 0;
    img.classList.remove('hidden');
    placeholder.classList.add('hidden');
    img.onerror = function () {
        if (img.dataset.key !== key) {
            return;
        }
        index += 1;
        if (index < list.length) {
            img.src = list[index];
        } else {
            img.onerror = null;
            img.removeAttribute('src');
            img.classList.add('hidden');
            placeholder.classList.remove('hidden');
        }
    };
    img.src = list[0];
}

function makeMedia() {
    var media = document.createElement('div');
    media.className = 'slot-media';
    var img = document.createElement('img');
    img.className = 'slot-img hidden';
    img.alt = '';
    var placeholder = document.createElementNS(SVG_NS, 'svg');
    placeholder.setAttribute('class', 'slot-ph hidden');
    var use = document.createElementNS(SVG_NS, 'use');
    use.setAttribute('href', '#i-box');
    placeholder.appendChild(use);
    media.appendChild(img);
    media.appendChild(placeholder);
    return media;
}

function makeSlot(side, slot, focusable) {
    var node = document.createElement('div');
    node.className = 'slot';
    node.dataset.side = side;
    node.dataset.slot = String(slot);
    node.tabIndex = focusable ? 0 : -1;
    if (side === 'player' && slot <= config.hotbar) {
        var key = document.createElement('span');
        key.className = 'slot-key';
        key.textContent = String(slot);
        node.appendChild(key);
    }
    var amount = document.createElement('span');
    amount.className = 'slot-amount';
    var label = document.createElement('span');
    label.className = 'slot-label';
    node.appendChild(amount);
    node.appendChild(makeMedia());
    node.appendChild(label);
    return node;
}

function buildGrid(container, side, count, focusable) {
    if (container.childElementCount === count) {
        return;
    }
    container.textContent = '';
    for (var i = 1; i <= count; i += 1) {
        container.appendChild(makeSlot(side, i, focusable));
    }
}

function flash(node) {
    node.classList.remove('flash');
    void node.offsetWidth;
    node.classList.add('flash');
}

function fillSlot(node, item, store) {
    var slot = Number(node.dataset.slot);
    var amountEl = node.querySelector('.slot-amount');
    var labelEl = node.querySelector('.slot-label');
    var img = node.querySelector('.slot-img');
    var placeholder = node.querySelector('.slot-ph');
    if (!item) {
        node.classList.add('empty');
        amountEl.textContent = '';
        labelEl.textContent = '';
        setImage(img, placeholder, null);
        delete store[slot];
        return;
    }
    var previous = store[slot];
    node.classList.remove('empty');
    amountEl.textContent = formatAmount(item.amount);
    labelEl.textContent = item.label || item.name;
    setImage(img, placeholder, item);
    if (previous && previous.name === item.name && Number(item.amount) > previous.amount) {
        flash(amountEl);
    }
    store[slot] = { name: item.name, amount: Number(item.amount) || 0 };
}

function setWeight(textEl, barEl, weight, max) {
    var ratio = max > 0 ? Math.min(weight / max, 1) : 0;
    textEl.textContent = kg(weight) + ' / ' + kg(max) + ' kg';
    barEl.style.transform = 'scaleX(' + ratio.toFixed(4) + ')';
    barEl.classList.toggle('crit', ratio >= config.critAt);
    barEl.classList.toggle('warn', ratio >= config.warnAt && ratio < config.critAt);
}

function renderHotbar() {
    buildGrid(dom.hotbar, 'player', config.hotbar, false);
    Array.prototype.forEach.call(dom.hotbar.children, function (node) {
        fillSlot(node, state.player[Number(node.dataset.slot)], memo.hotbar);
    });
}

function renderPlayer() {
    buildGrid(dom.gridPlayer, 'player', config.slots, true);
    Array.prototype.forEach.call(dom.gridPlayer.children, function (node) {
        fillSlot(node, state.player[Number(node.dataset.slot)], memo.player);
    });
    setWeight(dom.playerWeightText, dom.playerWeightBar, weightOf(state.player), config.maxweight);
    renderHotbar();
}

function renderOther() {
    var other = state.other || { kind: 'ground', label: 'Ground', slots: 30, maxweight: 1000000, items: {} };
    var key = other.kind + '|' + other.label + '|' + other.slots;
    if (key !== state.otherKey) {
        state.otherKey = key;
        memo.other = {};
        dom.gridOther.textContent = '';
    }
    dom.otherTitle.textContent = other.label || 'Ground';
    buildGrid(dom.gridOther, 'other', other.slots, true);
    Array.prototype.forEach.call(dom.gridOther.children, function (node) {
        fillSlot(node, other.items[Number(node.dataset.slot)], memo.other);
    });
    setWeight(dom.otherWeightText, dom.otherWeightBar, weightOf(other.items), other.maxweight);
}

function setPlayerList(list) {
    state.player = toMap(list);
    renderPlayer();
}

function setOtherPayload(other) {
    if (!other || typeof other !== 'object') {
        state.other = null;
    } else {
        state.other = {
            kind: typeof other.kind === 'string' ? other.kind : 'ground',
            label: typeof other.label === 'string' ? other.label : 'Ground',
            slots: Math.max(1, Math.min(500, Math.floor(Number(other.slots) || 30))),
            maxweight: Number(other.maxweight) || 0,
            items: toMap(other.items)
        };
    }
    renderOther();
}

function applyConfig(cfg) {
    if (!cfg || typeof cfg !== 'object') {
        return;
    }
    if (Number(cfg.slots) >= 1) { config.slots = Math.min(500, Math.floor(Number(cfg.slots))); }
    if (Number(cfg.maxweight) > 0) { config.maxweight = Number(cfg.maxweight); }
    if (Number(cfg.hotbar) >= 1) { config.hotbar = Math.min(10, Math.floor(Number(cfg.hotbar))); }
    if (Number(cfg.warnAt) > 0) { config.warnAt = Number(cfg.warnAt); }
    if (Number(cfg.critAt) > 0) { config.critAt = Number(cfg.critAt); }
    if (typeof cfg.accent === 'string' && /^#[0-9a-f]{6}$/i.test(cfg.accent)) {
        config.accent = cfg.accent;
        document.documentElement.style.setProperty('--accent', cfg.accent);
    }
    dom.gridPlayer.textContent = '';
    dom.hotbar.textContent = '';
    memo.player = {};
    memo.hotbar = {};
    renderPlayer();
}

/* Open and close --------------------------------------------------------------- */

function openInventory(data) {
    state.gen += 1;
    clearTimeout(closeTimer);
    state.open = true;
    state.closing = false;
    hideMenu();
    hideTooltip();
    setPlayerList(data.player);
    setOtherPayload(data.other);
    dom.amount.value = '0';
    dom.inventory.classList.remove('hidden');
    dom.inventory.setAttribute('aria-hidden', 'false');
    void dom.inventory.offsetWidth;
    dom.inventory.classList.add('visible');
}

// notify = true when the page itself closes (Escape/Tab); the client then releases focus.
function closeInventory(notify) {
    state.gen += 1;
    var closeGen = state.gen;
    hideMenu();
    hideTooltip();
    cancelDrag();
    if (!state.open && !state.closing) {
        if (notify) {
            post('close');
        }
        return;
    }
    state.open = false;
    state.closing = true;
    dom.inventory.classList.remove('visible');
    var done = false;
    function finish() {
        if (done) {
            return;
        }
        done = true;
        dom.panel.removeEventListener('transitionend', onEnd);
        clearTimeout(closeTimer);
        if (closeGen !== state.gen) {
            return;
        }
        state.closing = false;
        dom.inventory.classList.add('hidden');
        dom.inventory.setAttribute('aria-hidden', 'true');
        if (notify) {
            post('close');
        }
    }
    function onEnd(event) {
        if (event.target === dom.panel && event.propertyName === 'opacity') {
            finish();
        }
    }
    dom.panel.addEventListener('transitionend', onEnd);
    closeTimer = setTimeout(finish, 260);
}

/* Requests (the server decides; the page re-renders from what it sends back) ---- */

function guard(gen) {
    return function (res) {
        if (gen !== state.gen || !res) {
            return null;
        }
        return res;
    };
}

function sendMove(from, fromSlot, to, toSlot, amount) {
    if (PREVIEW) {
        previewMove(from, fromSlot, to, toSlot, amount);
        return;
    }
    post('move', { from: from, fromSlot: fromSlot, to: to, toSlot: toSlot, amount: amount }).then(guard(state.gen));
}

function sendUse(slot) {
    post('use', { slot: slot }).then(guard(state.gen));
}

function sendGive(slot, amount) {
    post('give', { slot: slot, amount: amount }).then(guard(state.gen));
}

function sendDrop(slot, amount) {
    post('drop', { slot: slot, amount: amount }).then(guard(state.gen));
}

/* Drag and drop ------------------------------------------------------------------ */

function slotFromNode(node) {
    return node && node.closest ? node.closest('.slot:not(.ghost)') : null;
}

function slotFromPoint(x, y) {
    var node = slotFromNode(document.elementFromPoint(x, y));
    if (!node || !node.dataset.side) {
        return null;
    }
    return node;
}

function moveGhost(x, y) {
    var size = dom.ghost.offsetWidth / 2;
    dom.ghost.style.transform = 'translate(' + (x - size) + 'px, ' + (y - size) + 'px)';
}

function clearDropTarget() {
    var current = document.querySelector('.slot.drop-target');
    if (current) {
        current.classList.remove('drop-target');
    }
}

function startDrag(pending, x, y) {
    var item = itemAt(pending.side, pending.slot);
    if (!item) {
        state.pending = null;
        return;
    }
    state.drag = pending;
    hideTooltip();
    pending.node.classList.add('dragging');
    dom.ghost.textContent = '';
    var amount = document.createElement('span');
    amount.className = 'slot-amount';
    amount.textContent = formatAmount(item.amount);
    var label = document.createElement('span');
    label.className = 'slot-label';
    label.textContent = item.label || item.name;
    var media = makeMedia();
    dom.ghost.appendChild(amount);
    dom.ghost.appendChild(media);
    dom.ghost.appendChild(label);
    setImage(media.querySelector('.slot-img'), media.querySelector('.slot-ph'), item);
    dom.ghost.classList.remove('hidden');
    moveGhost(x, y);
}

function cancelDrag() {
    if (state.drag) {
        state.drag.node.classList.remove('dragging');
    }
    state.drag = null;
    state.pending = null;
    clearDropTarget();
    dom.ghost.classList.add('hidden');
}

function dragAmount(item, shift) {
    if (shift) {
        return Math.max(1, Math.floor(Number(item.amount) / 2));
    }
    var typed = typedAmount();
    if (typed > 0) {
        return Math.min(typed, Number(item.amount));
    }
    return undefined;
}

document.addEventListener('mousedown', function (event) {
    if (!state.open || event.button !== 0) {
        return;
    }
    if (!dom.context.contains(event.target)) {
        hideMenu();
    }
    var node = slotFromNode(event.target);
    if (!node || !node.dataset.side) {
        return;
    }
    var slot = Number(node.dataset.slot);
    if (!itemAt(node.dataset.side, slot)) {
        return;
    }
    event.preventDefault();
    state.pending = { side: node.dataset.side, slot: slot, node: node, x: event.clientX, y: event.clientY, shift: event.shiftKey };
});

document.addEventListener('mousemove', function (event) {
    if (state.pending && !state.drag) {
        var dx = Math.abs(event.clientX - state.pending.x);
        var dy = Math.abs(event.clientY - state.pending.y);
        if (dx + dy > 4) {
            startDrag(state.pending, event.clientX, event.clientY);
        }
    }
    if (state.drag) {
        moveGhost(event.clientX, event.clientY);
        clearDropTarget();
        var target = slotFromPoint(event.clientX, event.clientY);
        if (target) {
            target.classList.add('drop-target');
        }
        return;
    }
    if (state.hoverNode && !dom.tooltip.classList.contains('hidden')) {
        placeTooltip(event.clientX, event.clientY);
    }
});

document.addEventListener('mouseup', function (event) {
    var drag = state.drag;
    if (!drag) {
        state.pending = null;
        return;
    }
    var target = slotFromPoint(event.clientX, event.clientY);
    var item = itemAt(drag.side, drag.slot);
    cancelDrag();
    if (!target || !item) {
        return;
    }
    var toSide = target.dataset.side;
    var toSlot = Number(target.dataset.slot);
    if (toSide === drag.side && toSlot === drag.slot) {
        return;
    }
    sendMove(drag.side, drag.slot, toSide, toSlot, dragAmount(item, drag.shift || event.shiftKey));
});

document.addEventListener('dblclick', function (event) {
    if (!state.open) {
        return;
    }
    var node = slotFromNode(event.target);
    if (node && node.dataset.side === 'player' && state.player[Number(node.dataset.slot)]) {
        sendUse(Number(node.dataset.slot));
    }
});

/* Context menu --------------------------------------------------------------------- */

function hideMenu() {
    state.menu = null;
    dom.context.classList.add('hidden');
}

function showMenu(slot, x, y) {
    var item = state.player[slot];
    if (!item) {
        hideMenu();
        return;
    }
    hideTooltip();
    state.menu = { slot: slot };
    dom.menuUse.classList.toggle('hidden', !item.useable);
    dom.context.classList.remove('hidden');
    var width = dom.context.offsetWidth;
    var height = dom.context.offsetHeight;
    var left = Math.min(x, window.innerWidth - width - 8);
    var top = Math.min(y, window.innerHeight - height - 8);
    dom.context.style.left = Math.max(8, left) + 'px';
    dom.context.style.top = Math.max(8, top) + 'px';
    var first = dom.context.querySelector('.context-item:not(.hidden)');
    if (first) {
        first.focus();
    }
}

function menuAmount(slot) {
    var item = state.player[slot];
    var typed = typedAmount();
    if (!item || typed <= 0) {
        return undefined;
    }
    return Math.min(typed, Number(item.amount));
}

function runMenu(action) {
    var menu = state.menu;
    hideMenu();
    if (!menu || !state.player[menu.slot]) {
        return;
    }
    if (action === 'use') {
        sendUse(menu.slot);
    } else if (action === 'give') {
        sendGive(menu.slot, menuAmount(menu.slot));
    } else if (action === 'drop') {
        sendDrop(menu.slot, menuAmount(menu.slot));
    }
}

document.addEventListener('contextmenu', function (event) {
    event.preventDefault();
    if (!state.open) {
        return;
    }
    var node = slotFromNode(event.target);
    if (!node || node.dataset.side !== 'player') {
        hideMenu();
        return;
    }
    showMenu(Number(node.dataset.slot), event.clientX, event.clientY);
});

dom.context.addEventListener('click', function (event) {
    var button = event.target.closest ? event.target.closest('.context-item') : null;
    if (button) {
        runMenu(button.dataset.action);
    }
});

/* Tooltip ------------------------------------------------------------------------------ */

function hideTooltip() {
    state.hoverNode = null;
    dom.tooltip.classList.add('hidden');
}

function placeTooltip(x, y) {
    var width = dom.tooltip.offsetWidth;
    var height = dom.tooltip.offsetHeight;
    var left = x + 18 + width > window.innerWidth ? x - width - 12 : x + 18;
    var top = Math.min(y + 18, window.innerHeight - height - 8);
    dom.tooltip.style.left = Math.max(8, left) + 'px';
    dom.tooltip.style.top = Math.max(8, top) + 'px';
}

function showTooltip(node, item, x, y) {
    state.hoverNode = node;
    dom.tooltipTitle.textContent = item.label || item.name;
    dom.tooltipDesc.textContent = item.description || '';
    dom.tooltipDesc.classList.toggle('hidden', !item.description);
    var unit = Number(item.weight) || 0;
    var lines = ['Weight  ' + kg(unit) + ' kg x ' + formatAmount(item.amount) + ' = ' + kg(unit * (Number(item.amount) || 0)) + ' kg'];
    if (item.info && typeof item.info === 'object') {
        if (item.info.quality !== undefined) { lines.push('Quality ' + Math.round(Number(item.info.quality) || 0) + '%'); }
        if (item.info.ammo !== undefined) { lines.push('Ammo    ' + formatAmount(item.info.ammo)); }
        if (item.info.serie !== undefined) { lines.push('Serial  ' + String(item.info.serie)); }
    }
    dom.tooltipMeta.textContent = lines.join('\n');
    dom.tooltip.classList.remove('hidden');
    placeTooltip(x, y);
}

document.addEventListener('mouseover', function (event) {
    if (!state.open || state.drag || state.menu) {
        return;
    }
    var node = slotFromNode(event.target);
    if (!node || !node.dataset.side) {
        hideTooltip();
        return;
    }
    if (node === state.hoverNode) {
        return;
    }
    var item = itemAt(node.dataset.side, Number(node.dataset.slot));
    if (!item) {
        hideTooltip();
        return;
    }
    showTooltip(node, item, event.clientX, event.clientY);
});

/* Keyboard ----------------------------------------------------------------------------- */

function gridColumns(grid) {
    var template = window.getComputedStyle(grid).gridTemplateColumns;
    return template ? template.split(' ').length : 6;
}

function moveFocus(node, key) {
    var grid = node.parentNode;
    var columns = gridColumns(grid);
    var index = Array.prototype.indexOf.call(grid.children, node);
    var next = index;
    if (key === 'ArrowRight') { next = index + 1; }
    if (key === 'ArrowLeft') { next = index - 1; }
    if (key === 'ArrowDown') { next = index + columns; }
    if (key === 'ArrowUp') { next = index - columns; }
    if (next >= 0 && next < grid.children.length) {
        grid.children[next].focus();
    }
}

function moveMenuFocus(step) {
    var items = Array.prototype.filter.call(dom.context.querySelectorAll('.context-item'), function (button) {
        return !button.classList.contains('hidden');
    });
    var index = items.indexOf(document.activeElement);
    var next = items[(index + step + items.length) % items.length];
    if (next) {
        next.focus();
    }
}

document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') {
        event.preventDefault();
        if (state.menu) {
            hideMenu();
            return;
        }
        closeInventory(true);
        return;
    }
    if (!state.open) {
        return;
    }
    if (event.key === 'Tab') {
        event.preventDefault();
        closeInventory(true);
        return;
    }
    if (state.menu) {
        if (event.key === 'ArrowDown') { event.preventDefault(); moveMenuFocus(1); }
        if (event.key === 'ArrowUp') { event.preventDefault(); moveMenuFocus(-1); }
        return;
    }
    var node = slotFromNode(document.activeElement);
    if (!node || !node.dataset.side) {
        return;
    }
    if (event.key.indexOf('Arrow') === 0) {
        event.preventDefault();
        moveFocus(node, event.key);
    } else if (event.key === 'Enter' && node.dataset.side === 'player') {
        event.preventDefault();
        var rect = node.getBoundingClientRect();
        showMenu(Number(node.dataset.slot), rect.right, rect.top);
    }
});

/* Popups ------------------------------------------------------------------------------- */

function boxTag(kind, amount) {
    var n = Math.floor(Number(amount));
    var hasAmount = isFinite(n) && n > 0;
    if (kind === 'add') { return hasAmount ? '+' + formatAmount(n) : 'Added'; }
    if (kind === 'remove') { return hasAmount ? '-' + formatAmount(n) : 'Removed'; }
    if (kind === 'use') { return 'Used'; }
    return '';
}

function makeCard(item, tagText, kind) {
    var card = document.createElement('div');
    card.className = 'ibox' + (kind === 'add' || kind === 'remove' ? ' ibox-' + kind : '');
    var tag = document.createElement('span');
    tag.className = 'ibox-tag';
    tag.textContent = tagText;
    var media = makeMedia();
    var label = document.createElement('span');
    label.className = 'slot-label';
    label.textContent = item.label || item.name;
    card.appendChild(tag);
    card.appendChild(media);
    card.appendChild(label);
    setImage(media.querySelector('.slot-img'), media.querySelector('.slot-ph'), item);
    return card;
}

function showItemBox(item, kind, amount) {
    if (!item || typeof item.name !== 'string') {
        return;
    }
    var card = makeCard(item, boxTag(kind, amount), kind);
    dom.itembox.appendChild(card);
    while (dom.itembox.childElementCount > 5) {
        dom.itembox.removeChild(dom.itembox.firstChild);
    }
    setTimeout(function () {
        card.classList.add('out');
        setTimeout(function () {
            if (card.parentNode) {
                card.parentNode.removeChild(card);
            }
        }, 220);
    }, 3000);
}

function showRequired(items, show) {
    dom.required.textContent = '';
    if (!show || !Array.isArray(items) || items.length === 0) {
        dom.required.classList.add('hidden');
        return;
    }
    items.slice(0, 8).forEach(function (item) {
        if (item && typeof item.name === 'string') {
            dom.required.appendChild(makeCard(item, 'Needed', 'required'));
        }
    });
    dom.required.classList.remove('hidden');
}

/* Messages from the client script -------------------------------------------------------- */

window.addEventListener('message', function (event) {
    var data = event.data;
    if (!data || typeof data.action !== 'string') {
        return;
    }
    switch (data.action) {
        case 'init':
            applyConfig(data.config);
            break;
        case 'open':
            openInventory(data);
            break;
        case 'close':
            closeInventory(false);
            break;
        case 'setPlayer':
            setPlayerList(data.items);
            break;
        case 'setOther':
            if (state.open) {
                setOtherPayload(data.other);
            }
            break;
        case 'hotbar':
            dom.hotbar.classList.toggle('hidden', data.visible !== true);
            break;
        case 'itemBox':
            showItemBox(data.item, data.kind, data.amount);
            break;
        case 'required':
            showRequired(data.items, data.show === true);
            break;
        default:
            break;
    }
});

/* Browser preview (index.html opened outside the game) ----------------------------------- */

function previewMove(from, fromSlot, to, toSlot, amount) {
    var source = from === 'player' ? state.player : state.other.items;
    var target = to === 'player' ? state.player : state.other.items;
    var item = source[fromSlot];
    var count = amount === undefined ? Number(item.amount) : amount;
    var dest = target[toSlot];
    if (!dest) {
        target[toSlot] = Object.assign({}, item, { slot: toSlot, amount: count });
        item.amount -= count;
    } else if (dest.name === item.name && !item.unique) {
        dest.amount += count;
        item.amount -= count;
    } else if (count === Number(item.amount)) {
        target[toSlot] = Object.assign({}, item, { slot: toSlot });
        source[fromSlot] = Object.assign({}, dest, { slot: fromSlot });
        renderPlayer();
        renderOther();
        return;
    } else {
        return;
    }
    if (item.amount <= 0) {
        delete source[fromSlot];
    }
    renderPlayer();
    renderOther();
}

function startPreview() {
    document.body.classList.add('preview');
    var sample = [
        { slot: 1, name: 'phone', label: 'Phone', amount: 1, weight: 700, unique: true, useable: true, description: 'Neat phone.' },
        { slot: 2, name: 'water_bottle', label: 'Bottle of Water', amount: 6, weight: 500, useable: true, description: 'For all the thirsty out there' },
        { slot: 3, name: 'sandwich', label: 'Sandwich', amount: 3, weight: 200, useable: true, description: 'Nice bread for your stomach' },
        { slot: 4, name: 'weapon_pistol', label: 'Walther P99', amount: 1, weight: 1000, unique: true, useable: true, description: 'A small firearm', info: { quality: 92, serie: '48DKP2LA593WQRT', ammo: 24 } },
        { slot: 5, name: 'bandage', label: 'Bandage', amount: 8, weight: 0, useable: true, description: 'A bandage works every time' },
        { slot: 8, name: 'lockpick', label: 'Lockpick', amount: 2, weight: 300, useable: true, description: 'Very useful if you lose your keys a lot.' },
        { slot: 9, name: 'iron', label: 'Iron', amount: 180, weight: 500, description: 'Handy piece of metal' }
    ];
    applyConfig({ slots: 41, maxweight: 120000, hotbar: 5, accent: '#0a84ff', warnAt: 0.75, critAt: 0.9 });
    openInventory({
        player: sample,
        other: { kind: 'drop', label: 'Ground', slots: 30, maxweight: 1000000, items: [
            { slot: 1, name: 'goldbar', label: 'Gold Bar', amount: 2, weight: 7000, description: 'Looks pretty expensive to me' }
        ] }
    });
    dom.hotbar.classList.remove('hidden');
    showItemBox({ name: 'water_bottle', label: 'Bottle of Water' }, 'add', 2);
}

if (PREVIEW) {
    startPreview();
} else {
    post('ready');
}
