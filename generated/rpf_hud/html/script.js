'use strict';

const RESOURCE = GetParentResourceName();

const ringDefs = [
    { key: 'health',  css: 'showHealth',  color: 'var(--health)',  icon: '❤' },
    { key: 'armour',  css: 'showArmour',  color: 'var(--armour)',  icon: '🛡' },
    { key: 'hunger',  css: 'showHunger',  color: 'var(--hunger)',  icon: '🍔' },
    { key: 'thirst',  css: 'showThirst',  color: 'var(--thirst)',  icon: '💧' },
    { key: 'stamina', css: 'showStamina', color: 'var(--stamina)', icon: '⚡' },
    { key: 'voice',   css: 'showVoice',   color: 'var(--voice)',   icon: '🎙' },
];

const RING_CIRC = 289; // 2*pi*46
const rings = {};
let settings = {};

// Build ring DOM.
const ringsWrap = document.getElementById('rings');
ringDefs.forEach((def) => {
    const el = document.createElement('div');
    el.className = 'ring';
    el.dataset.key = def.key;
    el.innerHTML = `
        <svg viewBox="0 0 52 52">
            <circle class="track" cx="26" cy="26" r="23"></circle>
            <circle class="arc" cx="26" cy="26" r="23" style="stroke:${def.color}"></circle>
        </svg>
        <div class="icon">${def.icon}</div>`;
    ringsWrap.appendChild(el);
    rings[def.key] = { el, arc: el.querySelector('.arc'), def };
});

function setRing(key, pct) {
    const r = rings[key];
    if (!r) return;
    pct = Math.max(0, Math.min(100, pct));
    r.arc.style.strokeDashoffset = RING_CIRC - (RING_CIRC * pct / 100);
    // Pulse red for health/hunger below 20%.
    if ((key === 'health' || key === 'hunger') && pct <= 20) {
        r.el.classList.add('pulse');
    } else {
        r.el.classList.remove('pulse');
    }
}

// Voice rings show discrete range (1/2/3 -> 33/66/100).
function voiceToPct(idx) {
    if (idx <= 1) return 33;
    if (idx === 2) return 66;
    return 100;
}

// ── Vehicle panel ──
const veh = document.getElementById('vehicle');
const speedArc = document.getElementById('speed-arc');
const speedVal = document.getElementById('speed-val');
const speedUnit = document.getElementById('speed-unit');
const fuelFill = document.getElementById('fuel-fill');
const engineFill = document.getElementById('engine-fill');
const seatbeltEl = document.getElementById('seatbelt');
const SPEED_CIRC = 327; // 2*pi*52
const MAX_SPEED = 200;  // arc scales to this

function updateVehicle(v) {
    if (!v || !v.driving || settings.showVehicle === false) {
        veh.classList.remove('visible');
        veh.classList.add('hidden');
        return;
    }
    veh.classList.remove('hidden');
    veh.classList.add('visible');

    speedVal.textContent = v.speed;
    speedUnit.textContent = v.unit;
    const spPct = Math.min(1, v.speed / MAX_SPEED);
    speedArc.style.strokeDashoffset = SPEED_CIRC - (SPEED_CIRC * spPct);

    fuelFill.style.width = Math.max(0, Math.min(100, v.fuel)) + '%';
    engineFill.style.width = Math.max(0, Math.min(100, v.engine)) + '%';
    engineFill.style.background =
        v.engine <= 30 ? 'var(--danger)' : 'var(--engine)';
}

// ── Apply settings (visibility + scale) ──
function applySettings(s) {
    settings = s || {};
    ringDefs.forEach((def) => {
        const show = settings[def.css] !== false;
        rings[def.key].el.classList.toggle('hidden', !show);
    });
    const scale = settings.scale || 1;
    document.getElementById('hud').style.transform = `scale(${scale})`;
}

// ── Settings menu ──
const overlay = document.getElementById('overlay');
const togglesWrap = document.getElementById('toggles');

const toggleDefs = [
    { key: 'showHealth',  label: 'Health' },
    { key: 'showArmour',  label: 'Armour' },
    { key: 'showHunger',  label: 'Hunger' },
    { key: 'showThirst',  label: 'Thirst' },
    { key: 'showStamina', label: 'Stamina' },
    { key: 'showVoice',   label: 'Voice range' },
    { key: 'showVehicle', label: 'Vehicle panel' },
];

// Working copy edited inside the menu.
let draft = {};

function buildToggles() {
    togglesWrap.innerHTML = '';
    toggleDefs.forEach((t) => {
        const on = draft[t.key] !== false;
        const el = document.createElement('div');
        el.className = 'toggle' + (on ? ' on' : '');
        el.innerHTML = `<span>${t.label}</span><div class="knob"></div>`;
        el.addEventListener('click', () => {
            draft[t.key] = !(draft[t.key] !== false) ? true : false;
            draft[t.key] = !el.classList.contains('on');
            el.classList.toggle('on', draft[t.key]);
        });
        togglesWrap.appendChild(el);
    });
}

function setUnitButtons() {
    const mph = !!draft.useMph;
    document.querySelectorAll('.unit-btn').forEach((b) => {
        const isMph = b.dataset.unit === 'mph';
        b.classList.toggle('active', isMph === mph);
    });
}

document.querySelectorAll('.unit-btn').forEach((b) => {
    b.addEventListener('click', () => {
        draft.useMph = b.dataset.unit === 'mph';
        setUnitButtons();
    });
});

const scaleInput = document.getElementById('scale');
const scaleValEl = document.getElementById('scale-val');
scaleInput.addEventListener('input', () => {
    draft.scale = parseFloat(scaleInput.value);
    scaleValEl.textContent = draft.scale.toFixed(2);
});

function openMenu(s) {
    draft = Object.assign({}, s);
    buildToggles();
    setUnitButtons();
    scaleInput.value = draft.scale || 1;
    scaleValEl.textContent = (draft.scale || 1).toFixed(2);
    overlay.classList.add('visible');
}

function post(name, body) {
    fetch(`https://${RESOURCE}/${name}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body || {}),
    }).catch(() => {});
}

function closeMenu() {
    overlay.classList.remove('visible');
    post('closeMenu', {});
}

document.getElementById('save').addEventListener('click', () => {
    post('saveSettings', draft);
    overlay.classList.remove('visible');
    post('closeMenu', {});
});
document.getElementById('close').addEventListener('click', closeMenu);
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && overlay.classList.contains('visible')) {
        e.preventDefault();
        closeMenu();
    }
});

// ── Message bridge ──
window.addEventListener('message', (e) => {
    const d = e.data || {};
    switch (d.action) {
        case 'settings':
            applySettings(d.settings);
            break;
        case 'stats':
            setRing('health',  d.health);
            setRing('armour',  d.armour);
            setRing('hunger',  d.hunger);
            setRing('thirst',  d.thirst);
            setRing('stamina', d.stamina);
            setRing('voice',   voiceToPct(d.voice));
            updateVehicle(d.vehicle);
            break;
        case 'seatbelt':
            seatbeltEl.classList.toggle('on', d.on);
            seatbeltEl.classList.toggle('off', !d.on);
            break;
        case 'visible':
            document.getElementById('hud').classList.toggle('hidden', !d.visible);
            break;
        case 'openMenu':
            openMenu(d.settings);
            break;
        case 'closeMenu':
            overlay.classList.remove('visible');
            break;
    }
});