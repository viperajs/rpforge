'use strict';

const hud       = document.getElementById('hud');
const cardCash  = document.getElementById('card-cash');
const cardBank  = document.getElementById('card-bank');
const cashEl    = document.getElementById('cash-value');
const bankEl    = document.getElementById('bank-value');

const state = {
    prefix:   '$',
    animate:  true,
    cash:     0,
    bank:     0,
};

const anim = { cash: null, bank: null };

function format(value) {
    return state.prefix + Math.round(value).toLocaleString('en-US');
}

function flash(el, direction) {
    el.classList.remove('up', 'down');
    if (!direction) return;
    // Force a reflow so the class re-application always retriggers the transition.
    void el.offsetWidth;
    el.classList.add(direction);
    setTimeout(() => el.classList.remove(direction), 700);
}

function countTo(key, el, from, to) {
    if (anim[key]) {
        cancelAnimationFrame(anim[key]);
        anim[key] = null;
    }

    if (!state.animate || from === to) {
        el.textContent = format(to);
        return;
    }

    const duration = 420;
    const start    = performance.now();

    const step = (now) => {
        const t    = Math.min((now - start) / duration, 1);
        const ease = 1 - Math.pow(1 - t, 3);
        el.textContent = format(from + (to - from) * ease);
        if (t < 1) {
            anim[key] = requestAnimationFrame(step);
        } else {
            el.textContent = format(to);
            anim[key] = null;
        }
    };

    anim[key] = requestAnimationFrame(step);
}

function applyConfig(data) {
    hud.dataset.pos = data.position || 'top-right';
    state.prefix    = typeof data.prefix === 'string' ? data.prefix : '$';
    state.animate   = data.animate !== false;

    cardCash.classList.toggle('hidden', data.showCash === false);
    cardBank.classList.toggle('hidden', data.showBank === false);

    cashEl.textContent = format(state.cash);
    bankEl.textContent = format(state.bank);
}

function applyMoney(data) {
    const cash = Number(data.cash) || 0;
    const bank = Number(data.bank) || 0;

    if (cash !== state.cash) {
        flash(cashEl, cash > state.cash ? 'up' : 'down');
        countTo('cash', cashEl, state.cash, cash);
        state.cash = cash;
    }

    if (bank !== state.bank) {
        flash(bankEl, bank > state.bank ? 'up' : 'down');
        countTo('bank', bankEl, state.bank, bank);
        state.bank = bank;
    }
}

window.addEventListener('message', (e) => {
    const data = e.data || {};
    switch (data.action) {
        case 'config': applyConfig(data);           break;
        case 'money':  applyMoney(data);            break;
        case 'show':   hud.classList.add('visible');    break;
        case 'hide':   hud.classList.remove('visible'); break;
    }
});
