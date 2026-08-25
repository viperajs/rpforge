'use strict';

const RESOURCE = GetParentResourceName();
const overlay  = document.getElementById('overlay');
const FADE_MS  = 220;
let isVisible  = false;

function post(endpoint, body) {
    return fetch(`https://${RESOURCE}/${endpoint}`, {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify(body || {}),
    }).then(r => r.json()).catch(() => null);
}

function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
}

function emptyMsg(text) {
    return `<div class="empty"><span class="empty-icon">🗂️</span>${esc(text)}</div>`;
}

// ---- Open / close ----

function openMDT() {
    overlay.classList.remove('closing');
    overlay.classList.add('visible');
    isVisible = true;
    switchTab('citizens');
}

function closeMDT() {
    if (!isVisible) return;
    overlay.classList.add('closing');
    const finalize = () => {
        overlay.classList.remove('visible', 'closing');
        isVisible = false;
        overlay.removeEventListener('transitionend', finalize);
    };
    overlay.addEventListener('transitionend', finalize, { once: true });
    setTimeout(finalize, FADE_MS + 50);
}

// ---- Tabs ----

function switchTab(name) {
    document.querySelectorAll('.tab').forEach(t =>
        t.classList.toggle('active', t.dataset.tab === name));
    document.querySelectorAll('.panel').forEach(p =>
        p.classList.toggle('active', p.dataset.panel === name));
    if (name === 'reports')  loadReports();
    if (name === 'warrants') loadWarrants();
}

document.querySelectorAll('.tab[data-tab]').forEach(tab => {
    tab.addEventListener('click', () => switchTab(tab.dataset.tab));
});

document.getElementById('close').addEventListener('click', () => post('close'));

// ---- Citizens ----

async function searchCitizens() {
    const query = document.getElementById('citizenQuery').value.trim();
    const box   = document.getElementById('citizenResults');
    if (!query) { box.innerHTML = emptyMsg('Enter a name or citizen ID.'); return; }

    const rows = await post('searchCitizens', { query }) || [];
    if (rows.length === 0) { box.innerHTML = emptyMsg('No matching citizens.'); return; }

    box.innerHTML = rows.map((c, i) => {
        const vehicles = (c.vehicles || []).map(v =>
            `<div class="field"><b>${esc(v.plate)}</b> — ${esc(v.model)} (${esc(v.colour)})${v.stolen ? ' <span class="flag">STOLEN</span>' : ''}</div>`
        ).join('') || '<div class="field">None registered.</div>';

        return `<div class="card" style="--i:${i}">
            ${c.photo ? `<img class="photo" src="${esc(c.photo)}" alt="photo">` : ''}
            <h3>${esc(c.firstname)} ${esc(c.lastname)}</h3>
            <div class="field"><b>Citizen ID:</b> ${esc(c.citizenid)}</div>
            <div class="field"><b>DOB:</b> ${esc(c.dob || 'Unknown')}</div>
            <div class="field"><b>Licences:</b> ${esc(c.licences || 'None')}</div>
            <div class="field"><b>Criminal record:</b> ${esc(c.criminal_record || 'Clean')}</div>
            <div class="sub"><div class="field"><b>Registered vehicles</b></div>${vehicles}</div>
        </div>`;
    }).join('');
}

document.getElementById('citizenSearch').addEventListener('click', searchCitizens);
document.getElementById('citizenQuery').addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); searchCitizens(); }
});

// ---- Vehicles ----

async function searchVehicle() {
    const plate = document.getElementById('vehicleQuery').value.trim();
    const box   = document.getElementById('vehicleResult');
    if (!plate) { box.innerHTML = emptyMsg('Enter a plate.'); return; }

    const v = await post('searchVehicle', { plate });
    if (!v) { box.innerHTML = emptyMsg('No vehicle found.'); return; }

    box.innerHTML = `<div class="card" style="--i:0">
        <h3>${esc(v.plate)}</h3>
        <div class="field"><b>Owner:</b> ${esc(v.owner_name || v.owner || 'Unknown')}</div>
        <div class="field"><b>Model:</b> ${esc(v.model || 'Unknown')}</div>
        <div class="field"><b>Colour:</b> ${esc(v.colour || 'Unknown')}</div>
        <div class="field"><b>Status:</b> ${v.stolen ? '<span class="flag">FLAGGED STOLEN</span>' : 'Clean'}</div>
    </div>`;
}

document.getElementById('vehicleSearch').addEventListener('click', searchVehicle);
document.getElementById('vehicleQuery').addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); searchVehicle(); }
});

// ---- Reports ----

async function loadReports() {
    const box  = document.getElementById('reportList');
    const rows = await post('listReports') || [];
    if (rows.length === 0) { box.innerHTML = emptyMsg('No reports on file.'); return; }

    box.innerHTML = rows.map((r, i) => `<div class="card" style="--i:${i}">
        <h3>${esc(r.title)}</h3>
        <div class="field"><b>Officer:</b> ${esc(r.officer)}</div>
        <div class="field"><b>Involved:</b> ${esc(r.involved || 'N/A')}</div>
        <div class="field"><b>Charges:</b> ${esc(r.charges || 'N/A')}</div>
        <div class="sub field">${esc(r.description)}</div>
    </div>`).join('');
}

async function submitReport() {
    const payload = {
        title:       document.getElementById('reportTitle').value.trim(),
        description: document.getElementById('reportDesc').value.trim(),
        involved:    document.getElementById('reportInvolved').value.trim(),
        charges:     document.getElementById('reportCharges').value.trim(),
    };
    if (!payload.title) return;

    const res = await post('createReport', payload);
    if (res && res.ok) {
        document.getElementById('reportTitle').value    = '';
        document.getElementById('reportDesc').value     = '';
        document.getElementById('reportInvolved').value = '';
        document.getElementById('reportCharges').value  = '';
        loadReports();
    }
}

document.getElementById('reportSubmit').addEventListener('click', submitReport);

// ---- Warrants ----

async function loadWarrants() {
    const box  = document.getElementById('warrantList');
    const rows = await post('listWarrants') || [];
    if (rows.length === 0) { box.innerHTML = emptyMsg('No active warrants.'); return; }

    box.innerHTML = rows.map((w, i) => `<div class="card" style="--i:${i}">
        <h3>${esc(w.citizen_name)}</h3>
        <div class="field"><b>Citizen ID:</b> ${esc(w.citizenid)}</div>
        <div class="field"><b>Reason:</b> ${esc(w.reason || 'N/A')}</div>
        <div class="card-actions">
            <button class="btn danger serve" data-id="${esc(w.id)}">Mark as Served</button>
        </div>
    </div>`).join('');

    box.querySelectorAll('.serve').forEach(btn => {
        btn.addEventListener('click', async () => {
            btn.disabled = true;
            const res = await post('serveWarrant', { id: Number(btn.dataset.id) });
            if (res && res.ok) loadWarrants();
            else btn.disabled = false;
        });
    });
}

// ---- Message bridge ----

window.addEventListener('message', (e) => {
    const data = e.data || {};
    if (data.action === 'open')  openMDT();
    if (data.action === 'close') closeMDT();
});

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && isVisible) { e.preventDefault(); post('close'); }
});