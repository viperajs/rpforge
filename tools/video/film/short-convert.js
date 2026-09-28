/* Short #2 — конверторът (1080x1920, 15 s).
 *
 *   0.0  кука с glitch: "GOT A / QBCORE / SCRIPT / ON AN / ESX SERVER?"
 *   1.5  един файл, "Convert to ESX · 1 credit", лъч сканира кода и го
 *        пренаписва ред по ред (единичен файл = Standard = 1 кредит)
 *   8.0  пет карти: цял ресурс в .zip, едно минаване, едно таксуване, посоки, логиката остава
 *  11.8  удар по наковалнята → rpforge.co
 *
 * Тарифите: единичен файл → Standard (1), цял ресурс → Advanced (4), едно
 * таксуване за всички файлове — main._convert_tier / CLAUDE.md.
 */
'use strict';

const DURATION = 15;
FILM.duration = DURATION;
FILM.out = 'promo/shorts/rpforge-convert-15s.mp4';
FILM.music = { start: 1.5, drumsFrom: 1.5, drumsTo: 11.3, full: [[1.5, 11.3]], light: [], gaps: [[11.3, 11.8]],
               arpFrom: 0, fills: false, transpose: 2, prog: [0, 3, 2, 1] };

const QB = [
  "local QBCore = exports['qb-core']:GetCoreObject()",
  '',
  'local Player = QBCore.Functions.GetPlayer(src)',
  'if not Player then return end',
  '',
  'local job = Player.PlayerData.job.name',
  "if job == 'police' then return end",
  '',
  "Player.Functions.RemoveItem('drill', 1)",
  "Player.Functions.AddMoney('cash', 5000)",
];
const ESX = [
  "local ESX = exports['es_extended']:getSharedObject()",
  '',
  'local xPlayer = ESX.GetPlayerFromId(src)',
  'if not xPlayer then return end',
  '',
  'local job = xPlayer.job.name',
  "if job == 'police' then return end",
  '',
  "xPlayer.removeInventoryItem('drill', 1)",
  'xPlayer.addMoney(5000)',
];

function buildFilm() {

const HOOK = [-0.06, 0.25, 0.5, 0.82, 1.02];
const TAP = 3.0, SCAN0 = 3.3, SCAN1 = 5.5, DONE = 5.65;
const CARDS = [8.0, 8.5, 9.0, 9.5, 10.0];
const STRIKE = 11.8;

shortBase({
  strikes: [
    ...HOOK.map((a, i) => [Math.max(0, a), 0.24 + i * 0.06, 0.15]),
    [1.5, 0.3, 0.12], [DONE, 0.3, 0.2],
    ...CARDS.map(a => [a, 0.18, 0.08]),
    [STRIKE, 0.85, 1],
  ],
  duration: DURATION,
});

// ── 0.0 · кука ──────────────────────────────────────────────────────────
(function hook() {
  const S = $('#h-hook'), lines = $$('#h-hook .hk-line'), gl = $('#hk-glitch'), box = $('#h-hook .hook');
  HOOK.forEach(a => cue(Math.max(0, a), 'hit'));
  cue(HOOK[4] + 0.02, 'stamp');
  cue(0.1, 'riser', { d: 1.4 });
  cue(1.42, 'whoosh', { d: 0.2, v: 0.8 });
  scene('h-hook', 0, 1.7, t => {
    sceneFade(S, t, -1, 1.7, { fin: 0.01, fout: 0.3, zout: 0.25, blur: 16 });
    // glitch-ът удря при "ESX SERVER?" и пак на излизане
    const amt = Math.max(t >= HOOK[4] ? Math.exp(-(t - HOOK[4]) * 5) : 0,
                         inOut(t, 1.22, 1.32, 0.02, 0.06), inOut(t, 1.4, 1.7, 0.02, 0.2));
    const [dx, dy] = glitch(gl, t, amt);
    css(box, { transform: `scale(${(1 + p(t, 0, 1.5, E.linear) * 0.05).toFixed(4)})` });
    lines.forEach((el, i) => {
      const k = p(t, HOOK[i], 0.14, E.outExpo);
      const j = el === gl ? `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) ` : '';
      css(el, {
        opacity: clamp(k * 3).toFixed(3),
        transform: `${j}scale(${lerp(1.6, 1, k).toFixed(4)})`,
        filter: k >= 1 ? 'none' : `blur(${((1 - k) * 16).toFixed(2)}px)`,
      });
    });
  });
})();

// ── 1.5 · сканиране и пренаписване ──────────────────────────────────────
(function convert() {
  const S = $('#h-conv'), cap = $('#h-conv .cap'), h1 = $('#cv-h1'), h2 = $('#cv-h2'), kick = $('#h-conv .kick');
  const card = $('#cv-card'), body = $('#cv-body'), beam = $('#cv-beam'), chip = $('#cv-chip');
  const btn = $('#cv-btn'), tap = $('#cv-tap'), done = $('#cv-done');
  const changed = QB.map((l, i) => l !== ESX[i]);
  const hl = s => revealHTML(luaTokens(s), s.length, false, false);
  body.innerHTML = QB.map((s, i) => `<div class="cl"><div class="mk"${changed[i] ? '' : ' style="display:none"'}></div><span class="t">${hl(s)}</span></div>`).join('');
  const rows = $$('.cl', body);
  const top0 = rows[0].offsetTop, rowH = 58, bodyTop = body.offsetTop;
  const at = i => SCAN0 + ((i + 0.5) / QB.length) * (SCAN1 - SCAN0);
  const bp = rel(btn.firstChild);
  cue(TAP, 'click');
  QB.forEach((_, i) => { if (changed[i]) cue(at(i), 'tick', { v: 1 }); });
  cue(DONE, 'success');
  scene('h-conv', 1.45, 7.95, t => {
    sceneFade(S, t, 1.45, 7.95, { fin: 0.2, fout: 0.3, zin: 0.1, zout: 0.1 });
    rise(kick, p(t, 1.5, 0.5, E.outQuint), { y: 40, blur: 10 });
    const sw = p(t, DONE, 0.35, E.outCubic);
    rise(h1, p(t, 1.6, 0.5, E.outQuint) * (1 - sw), { y: 40, blur: 10 });
    rise(h2, sw, { y: 40, blur: 10 });
    const ck = p(t, 1.75, 0.6, E.outBackSoft);
    css(card, { opacity: clamp(ck * 1.5), transform: `translate3d(0, ${((1 - ck) * 100).toFixed(1)}px, 0) scale(${lerp(0.92, 1, ck).toFixed(4)})` });

    const bk = p(t, 2.3, 0.5, E.outBack) * (1 - p(t, TAP + 0.25, 0.3, E.inCubic));
    css(btn, { opacity: clamp(bk * 1.5), transform: `translateX(-50%) scale(${(lerp(0.8, 1, bk) * (t >= TAP - 0.05 && t < TAP + 0.14 ? 0.93 : 1)).toFixed(4)})` });
    css(btn.firstChild, { boxShadow: t > 2.6 && t < TAP + 0.3 ? `0 0 ${(34 + 18 * Math.sin(t * 14)).toFixed(0)}px rgba(249,115,22,0.75)` : '' });
    tapFx(tap, t, TAP, bp.cx, bp.cy);

    // лъчът: минава от първия до последния ред
    const scan = clamp((t - SCAN0) / (SCAN1 - SCAN0));
    const by = bodyTop + top0 + scan * QB.length * rowH;
    css(beam, { top: `${by.toFixed(1)}px`, opacity: t < SCAN0 - 0.05 || t > SCAN1 + 0.25 ? 0 : (1 - p(t, SCAN1, 0.25)).toFixed(3) });
    rows.forEach((el, i) => {
      const a = at(i), mk = el.firstChild, tx = el.lastChild;
      if (!changed[i]) { css(tx, { filter: t >= a && t < a + 0.25 ? 'brightness(1.8)' : 'none' }); return; }
      const m = p(t, a, 0.4, E.linear);
      html(tx, t < a ? hl(QB[i]) : m >= 1 ? hl(ESX[i]) : `<span style="color:#fdba74">${esc(scramble(QB[i], ESX[i], m, i + 3))}</span>`);
      const f = p(t, a, 0.2, E.outCubic);
      css(mk, { transform: `scaleX(${f.toFixed(4)})`, opacity: t < a ? 0 : (0.55 + 0.45 * (1 - p(t, a + 0.2, 0.6))).toFixed(3) });
    });

    // табелката на фреймуърка се обръща
    const fl = p(t, DONE - 0.1, 0.35, E.inOutCubic);
    css(chip.firstChild, { transform: `translate3d(0, ${(-fl * 60).toFixed(1)}px, 0)`, opacity: 1 - fl });
    css(chip.lastChild, { transform: `translate3d(0, ${((1 - fl) * 60).toFixed(1)}px, 0)`, opacity: fl });
    const dk = p(t, DONE + 0.15, 0.5, E.outBack);
    css(done, { opacity: clamp(dk * 1.5), transform: `translate3d(0, ${((1 - dk) * 40).toFixed(1)}px, 0) scale(${lerp(0.8, 1, dk).toFixed(4)})` });
  });
})();

rapidCards('h-burst', CARDS, 7.85, 11.4);
ctaScene({ strike: STRIKE, duration: DURATION });

}

bootFilm(buildFilm);
