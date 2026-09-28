/* 15-секундният вертикален клип (1080x1920) за Shorts / Reels / TikTok.
 *
 * Задачата му е да спре палеца в първата секунда. Затова:
 *   0.0  кука — "STOP / WRITING / FIVEM / SCRIPTS / BY HAND." — по дума на осмина
 *   1.5  удар на барабаните → "Type one sentence." (безплатен план)
 *   4.0  целият ресурс файл по файл → печат VALIDATED (счупеното не се плаща)
 *   8.5  пет карти в ритъм: фреймуърци, конвертор, деплой, безплатни планове, без абонамент
 *  11.8  удар по наковалнята → RP FORGE → rpforge.co
 *
 * Същите правила като scenes.js: всичко е функция на `t`, фактите идват от
 * кода (i18n.tsx, model_tiers.py, pricing.py).
 */
'use strict';

const DURATION = 15;
FILM.duration = DURATION;
FILM.out = 'promo/shorts/rpforge-15s-short.mp4';
// 120 BPM; барабаните влизат с първата стъпка, тишина преди удара по логото
FILM.music = { start: 1.5, drumsFrom: 1.5, drumsTo: 11.3, full: [[1.5, 11.3]], light: [], gaps: [[11.3, 11.8]], arpFrom: 0, fills: false };

function buildFilm() {

const stage = $('#stage');

const HOOK = [-0.06, 0.25, 0.5, 0.75, 1.0];
const SLASH = 1.16;
const CARDS = [8.5, 9.0, 9.5, 10.0, 10.5];
const STAMP = 6.5, STRIKE = 11.8;

shortBase({
  strikes: [
    ...HOOK.map((a, i) => [Math.max(0, a), 0.26 + i * 0.06, 0.18]),
    [1.5, 0.3, 0.12], [STAMP, 0.45, 0.25],
    ...CARDS.map(a => [a, 0.18, 0.08]),
    [STRIKE, 0.85, 1],
  ],
  duration: DURATION,
});

// ── 0.0 · куката ─────────────────────────────────────────────────────────
(function hook() {
  const S = $('#h-hook'), lines = $$('#h-hook .hk-line'), slash = $('#hk-slash'), box = $('#h-hook .hook');
  HOOK.forEach(a => cue(Math.max(0, a), 'hit'));
  cue(0.1, 'riser', { d: 1.4 });
  cue(SLASH, 'whoosh', { d: 0.2, v: 0.8 });
  scene('h-hook', 0, 1.7, t => {
    sceneFade(S, t, -1, 1.7, { fin: 0.01, fout: 0.3, zout: 0.25, blur: 16 });
    css(box, { transform: `scale(${(1 + p(t, 0, 1.5, E.linear) * 0.05).toFixed(4)})` });
    lines.forEach((el, i) => {
      const k = p(t, HOOK[i], 0.14, E.outExpo);
      const dim = i === 4 ? 1 - p(t, SLASH + 0.1, 0.2) * 0.45 : 1;
      css(el, {
        opacity: (clamp(k * 3) * dim).toFixed(3),
        transform: `scale(${lerp(1.6, 1, k).toFixed(4)})`,
        filter: k >= 1 ? 'none' : `blur(${((1 - k) * 16).toFixed(2)}px)`,
      });
    });
    css(slash, { transform: `scaleX(${p(t, SLASH, 0.12, E.outCubic).toFixed(4)}) rotate(-4deg)` });
  });
})();

// ── 1.5 · едно изречение ─────────────────────────────────────────────────
(function typeIt() {
  const S = $('#h-type'), cap = $('#h-type .cap'), comp = $('#ty-comp'), input = $('#ty-input'), send = $('#ty-send');
  const tap = $('#ty-tap'), plan = $('#ty-plan');
  const PROMPT = 'Drug lab with 3 stations and police alerts';
  html(input, esc(PROMPT)); // замерване с пълния текст
  const sp = rel(send, stage);
  const typer = Typer(PROMPT, 1.95, 34, 3);
  const SEND = typer.end + 0.22;
  cue(SEND, 'click');
  cue(SEND + 0.3, 'success', { v: 0.6 });
  scene('h-type', 1.45, 4.25, t => {
    sceneFade(S, t, 1.45, 4.25, { fin: 0.2, fout: 0.3, zin: 0.1, zout: 0.1 });
    Array.from(cap.children).forEach((el, i) => rise(el, p(t, 1.5 + i * 0.1, 0.5, E.outQuint), { y: 40, blur: 10 }));
    const ck = p(t, 1.6, 0.55, E.outBackSoft);
    css(comp, { opacity: clamp(ck * 1.5), transform: `translate3d(0, ${((1 - ck) * 90).toFixed(1)}px, 0) scale(${lerp(0.9, 1, ck).toFixed(4)})` });
    const n = typer.count(t);
    const caret = t < SEND ? (n < PROMPT.length || Math.floor(t * 4) % 2 === 0 ? '<i class="caret"></i>' : '<i class="caret" style="opacity:0"></i>') : '';
    html(input, t < typer.start ? '<span class="ph">Describe your script…</span>' + caret : esc(PROMPT.slice(0, n)) + caret);
    css(send, { transform: `scale(${t >= SEND - 0.05 && t < SEND + 0.14 ? 0.92 : 1})`, boxShadow: t > typer.end - 0.1 ? `0 0 ${(30 + 20 * Math.sin(t * 14)).toFixed(0)}px rgba(249,115,22,0.7)` : 'none' });
    const tk = p(t, SEND, 0.5, E.outCubic);
    css(tap, { left: `${(sp.cx - 75).toFixed(1)}px`, top: `${(sp.cy - 75).toFixed(1)}px`,
               opacity: t < SEND ? 0 : (0.9 * (1 - tk)).toFixed(3), transform: `scale(${lerp(0.3, 1.5, tk).toFixed(4)})` });
    const pk = p(t, SEND + 0.25, 0.5, E.outBack);
    css(plan, { opacity: clamp(pk * 1.5), transform: `translate3d(0, ${((1 - pk) * 40).toFixed(1)}px, 0) scale(${lerp(0.8, 1, pk).toFixed(4)})` });
  });
})();

// ── 4.0 · целият ресурс ──────────────────────────────────────────────────
(function build() {
  const S = $('#h-build'), cap = $('#h-build .cap'), card = $('#bd-card'), rowsEl = $('#bd-rows'), count = $('#bd-count');
  const stamp = $('#bd-stamp'), sub = $('#bd-sub'), bg = $('#bd-code');
  const FILES = [['fxmanifest.lua', 16], ['config.lua', 18], ['client.lua', 22], ['server.lua', 45],
                 ['html/index.html', 13], ['html/style.css', 5], ['html/app.js', 5], ['README.md', 9]];
  rowsEl.innerHTML = FILES.map(([n, l]) => `<div class="frow"><svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#fb923c" stroke-width="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/></svg><span>${n}</span><span class="ln">${l}</span><span class="ok">✓</span></div>`).join('');
  const rows = $$('.frow', rowsEl);
  const LUA = `local QBCore = exports['qb-core']:GetCoreObject()
local cooking = {}

RegisterNetEvent('druglab:server:startCook', function(stationId)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    local station = Config.Stations[stationId]
    if not Player or not station or cooking[src] then return end
    local ped = GetPlayerPed(src)
    if #(GetEntityCoords(ped) - station.coords) > 3.0 then return end
    for item, amount in pairs(Config.Recipe) do
        local has = Player.Functions.GetItemByName(item)
        if not has or has.amount < amount then return end
    end
    cooking[src] = true
    alertPolice(station.coords)
end)
`;
  bg.textContent = (LUA + '\n').repeat(4);
  const R0 = 4.45, STEP = 0.2;
  rows.forEach((_, i) => cue(R0 + i * STEP + 0.1, 'check'));
  cue(STAMP, 'stamp');
  cue(STAMP + 0.45, 'pop', { v: 0.7 });
  const card0 = rel(card, stage);
  burst(STAMP + 0.02, 540, card0.y + 385, 110, { seed: 21, power: 0.75, up: 0.6 });
  scene('h-build', 3.95, 8.65, t => {
    sceneFade(S, t, 3.95, 8.65, { fin: 0.25, fout: 0.3, zin: 0.08, zout: 0.1 });
    css(bg, { transform: `translate3d(0, ${(1500 - (t - 3.95) * 560).toFixed(1)}px, 0)` });
    Array.from(cap.children).forEach((el, i) => rise(el, p(t, 4.0 + i * 0.1, 0.5, E.outQuint), { y: 40, blur: 10 }));
    const ck = p(t, 4.15, 0.6, E.outQuint);
    css(card, { opacity: ck, transform: `translate3d(0, ${((1 - ck) * 100).toFixed(1)}px, 0) scale(${lerp(0.94, 1, ck).toFixed(4)})` });
    let n = 0;
    rows.forEach((el, i) => {
      const a = R0 + i * STEP, k = p(t, a, 0.28, E.outQuint);
      if (t >= a) n++;
      css(el, { opacity: k, transform: `translate3d(${((1 - k) * 80).toFixed(1)}px, 0, 0)`, background: t >= a && t < a + 0.3 ? `rgba(249,115,22,${(0.18 * (1 - (t - a) / 0.3)).toFixed(3)})` : 'transparent' });
      const ok = el.lastChild, c = p(t, a + 0.1, 0.3, E.outBack);
      css(ok, { opacity: clamp(c * 2), transform: `scale(${c.toFixed(4)})` });
    });
    text(count, `${n} / 8`);
    css(count, { transform: `scale(${(1 + 0.25 * Math.max(0, ...rows.map((_, i) => { const d = t - (R0 + i * STEP); return d >= 0 && d < 0.15 ? 1 - d / 0.15 : 0; }))).toFixed(4)})` });
    const s = p(t, STAMP, 0.4, E.outExpo);
    css(stamp, { opacity: t < STAMP ? 0 : clamp(s * 2),
      transform: `translate(-50%, -50%) scale(${lerp(2.4, 1, s).toFixed(4)}) rotate(${lerp(-14, -7, s).toFixed(2)}deg)`,
      top: `${(card0.y + 385).toFixed(0)}px` });
    rise(sub, p(t, STAMP + 0.45, 0.5, E.outQuint), { y: 26, blur: 6 });
  });
})();

// ── 8.5 · бърза серия ────────────────────────────────────────────────────
rapidCards('h-burst', CARDS, 8.35, 11.4);

// ── 11.8 · удар по наковалнята → rpforge.co ──────────────────────────────
ctaScene({ strike: STRIKE, duration: DURATION });

}

bootFilm(buildFilm);
