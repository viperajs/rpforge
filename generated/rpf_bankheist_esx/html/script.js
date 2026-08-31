'use strict';

const RESOURCE = GetParentResourceName();
const overlay  = document.getElementById('overlay');
const grid     = document.getElementById('grid');
const timerbar = document.getElementById('timerbar');
const attemptsEl = document.getElementById('attempts');

const SIZE = 5;
let tiles = [];
let selected = new Set();
let attemptsLeft = 3;
let totalTime = 45000;
let timerHandle = null;
let startTs = 0;

function buildGrid() {
    grid.innerHTML = '';
    tiles = [];
    selected = new Set();
    for (let r = 0; r < SIZE; r++) {
        for (let c = 0; c < SIZE; c++) {
            const t = document.createElement('div');
            t.className = 'tile';
            t.dataset.r = r;
            t.dataset.c = c;
            if (c === 0 || c === SIZE - 1) t.classList.add('node');
            t.addEventListener('click', () => toggle(t));
            grid.appendChild(t);
            tiles.push(t);
        }
    }
}

function key(r, c) { return r + ':' + c; }

function toggle(t) {
    const k = key(+t.dataset.r, +t.dataset.c);
    if (selected.has(k)) {
        selected.delete(k);
        t.classList.remove('on');
    } else {
        selected.add(k);
        t.classList.add('on');
    }
}

// Validate a connected path from any left-column tile to any right-column tile
// using orthogonal adjacency over the selected tiles.
function validatePath() {
    const inSel = (r, c) => selected.has(key(r, c));
    const visited = new Set();
    const queue = [];

    for (let r = 0; r < SIZE; r++) {
        if (inSel(r, 0)) { queue.push([r, 0]); visited.add(key(r, 0)); }
    }

    while (queue.length) {
        const [r, c] = queue.shift();
        if (c === SIZE - 1) return true;
        const neighbours = [[r-1,c],[r+1,c],[r,c-1],[r,c+1]];
        for (const [nr, nc] of neighbours) {
            if (nr < 0 || nr >= SIZE || nc < 0 || nc >= SIZE) continue;
            const nk = key(nr, nc);
            if (inSel(nr, nc) && !visited.has(nk)) {
                visited.add(nk);
                queue.push([nr, nc]);
            }
        }
    }
    return false;
}

function updateTimerBar() {
    const elapsed = Date.now() - startTs;
    const remaining = Math.max(0, totalTime - elapsed);
    const pct = (remaining / totalTime) * 100;
    timerbar.style.width = pct + '%';
    timerbar.classList.toggle('low', pct < 30);
    if (remaining <= 0) {
        finish(false);
    }
}

function startTimer() {
    startTs = Date.now();
    clearInterval(timerHandle);
    timerHandle = setInterval(updateTimerBar, 100);
}

function open(payload) {
    totalTime = payload.time || 45000;
    attemptsLeft = payload.attempts || 3;
    attemptsEl.textContent = 'Attempts: ' + attemptsLeft;
    buildGrid();
    overlay.classList.remove('closing');
    overlay.classList.add('visible');
    startTimer();
}

function finish(success) {
    clearInterval(timerHandle);
    overlay.classList.add('closing');
    const done = () => {
        overlay.classList.remove('visible', 'closing');
        overlay.removeEventListener('transitionend', done);
    };
    overlay.addEventListener('transitionend', done, { once: true });
    setTimeout(done, 280);

    fetch(`https://${RESOURCE}/minigameResult`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ success }),
    }).catch(() => {});
}

document.getElementById('submit').addEventListener('click', () => {
    if (validatePath()) {
        finish(true);
    } else {
        attemptsLeft--;
        attemptsEl.textContent = 'Attempts: ' + attemptsLeft;
        tiles.forEach(t => t.classList.add('flash-error'));
        setTimeout(() => tiles.forEach(t => t.classList.remove('flash-error')), 320);
        if (attemptsLeft <= 0) {
            finish(false);
        } else {
            selected.clear();
            tiles.forEach(t => t.classList.remove('on'));
        }
    }
});

document.getElementById('reset').addEventListener('click', () => {
    selected.clear();
    tiles.forEach(t => t.classList.remove('on'));
});

window.addEventListener('message', (e) => {
    const data = e.data || {};
    if (data.action === 'open')  open(data);
    if (data.action === 'close') { clearInterval(timerHandle); }
});