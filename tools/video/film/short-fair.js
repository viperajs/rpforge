/* Short #4 — "не се таксува" (1080x1920, 15 s).
 *
 *   0.0  кука: "AI WROTE / BROKEN / CODE? / YOU PAY / 0"
 *   1.5  истинският механизъм на кредитите: при старт се взима задръжка (−4),
 *        отрязан билд я връща (+4), валидиран билд я задържа (charged)
 *   8.0  пет карти: безплатни планове, провалени билдове, деплой; кредитите не изтичат; без абонамент
 *  11.8  удар по наковалнята → rpforge.co
 *
 * Механизмът е този от main.py: _reserve_credits взима цената наведнъж,
 * _save_generation я връща при провал, а отрязан/непълен ресурс
 * (ai_generator._incomplete_reasons → UnusableOutputError) никога не се таксува.
 */
'use strict';

const DURATION = 15;
FILM.duration = DURATION;
FILM.out = 'promo/shorts/rpforge-not-charged-15s.mp4';
FILM.music = { start: 1.5, drumsFrom: 1.5, drumsTo: 11.3, full: [[1.5, 11.3]], light: [], gaps: [[11.3, 11.8]],
               arpFrom: 0, fills: false, transpose: 3, prog: [0, 2, 1, 3] };

function buildFilm() {

const HOOK = [-0.06, 0.25, 0.5, 0.85, 1.05];
const B1 = 1.9, FAIL = 3.35, BACK = 3.75, B2 = 4.35, OK = 5.95;
const CARDS = [8.0, 8.5, 9.0, 9.5, 10.0];
const STRIKE = 11.8;

shortBase({
  strikes: [
    ...HOOK.slice(0, 4).map((a, i) => [Math.max(0, a), 0.24 + i * 0.05, 0.15]),
    [HOOK[4], 0.7, 0.45], [1.5, 0.3, 0.12], [FAIL, 0.35, 0.1], [OK, 0.35, 0.25],
    ...CARDS.map(a => [a, 0.18, 0.08]),
    [STRIKE, 0.85, 1],
  ],
  duration: DURATION,
});

// ── 0.0 · кука ──────────────────────────────────────────────────────────
(function hook() {
  const S = $('#h-hook'), lines = $$('#h-hook .hk-line'), bad = $('#hk-bad'), box = $('#h-hook .hook');
  HOOK.slice(0, 4).forEach(a => cue(Math.max(0, a), 'hit'));
  cue(HOOK[4], 'stamp'); cue(HOOK[4], 'hit');
  cue(0.1, 'riser', { d: 1.4 });
  scene('h-hook', 0, 1.7, t => {
    sceneFade(S, t, -1, 1.7, { fin: 0.01, fout: 0.3, zout: 0.25, blur: 16 });
    css(box, { transform: `scale(${(1 + p(t, 0, 1.5, E.linear) * 0.04).toFixed(4)})` });
    const [dx, dy] = glitch(bad, t, t >= HOOK[1] ? 0.35 + 0.65 * Math.exp(-(t - HOOK[1]) * 6) : 0);
    lines.forEach((el, i) => {
      const k = p(t, HOOK[i], i === 4 ? 0.2 : 0.14, E.outExpo);
      const j = el === bad ? `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) ` : '';
      css(el, {
        opacity: clamp(k * 3).toFixed(3),
        transform: `${j}scale(${lerp(i === 4 ? 2.4 : 1.6, 1, k).toFixed(4)})`,
        filter: k >= 1 ? '' : `blur(${((1 - k) * 16).toFixed(2)}px)`,
      });
    });
  });
})();

// ── 1.5 · задръжка → връщане → таксуване ────────────────────────────────
(function fair() {
  const S = $('#h-fair'), kick = $('#h-fair .kick'), h1 = $('#fr-h1'), h2 = $('#fr-h2');
  const bal = $('#fr-bal'), num = $('#fr-num'), hold = $('#fr-hold'), back = $('#fr-back'), paid = $('#fr-paid');
  const bk = $('#fr-bk'), a1 = $('#fr-a1'), a2 = $('#fr-a2'), file = $('#fr-file'), pct = $('#fr-pct'), fill = $('#fr-fill');
  const bad = $('#fr-bad'), good = $('#fr-good');
  const FILES = ['fxmanifest.lua', 'config.lua', 'client.lua', 'server.lua', 'html/index.html', 'html/app.js', 'README.md'];
  cue(B1, 'pop', { v: 0.6 }); cue(FAIL, 'stamp'); cue(BACK, 'coin');
  cue(B2, 'pop', { v: 0.6 }); cue(OK, 'success'); cue(OK, 'check');
  const gp = rel(good);
  burst(OK + 0.02, 540, gp.cy, 90, { seed: 41, power: 0.6, up: 0.7 });
  scene('h-fair', 1.45, 7.95, t => {
    sceneFade(S, t, 1.45, 7.95, { fin: 0.2, fout: 0.3, zin: 0.1, zout: 0.1 });
    rise(kick, p(t, 1.5, 0.5, E.outQuint), { y: 40, blur: 10 });
    const sw = p(t, OK, 0.35, E.outCubic);
    rise(h1, p(t, 1.6, 0.5, E.outQuint) * (1 - sw), { y: 40, blur: 10 });
    rise(h2, sw, { y: 40, blur: 10 });
    const ck = p(t, 1.65, 0.6, E.outBackSoft), kk = p(t, 1.8, 0.6, E.outBackSoft);
    css(bal, { opacity: clamp(ck * 1.5), transform: `translate3d(0, ${((1 - ck) * 60).toFixed(1)}px, 0) scale(${lerp(0.92, 1, ck).toFixed(4)})` });
    css(bk, { opacity: clamp(kk * 1.5), transform: `translate3d(0, ${((1 - kk) * 100).toFixed(1)}px, 0) scale(${lerp(0.92, 1, kk).toFixed(4)})` });

    // баланс: 46 → 42 (задръжка) → 46 (върнато) → 42 (задръжка) → остава (таксувано)
    const v = t < B1 ? 46 : t < BACK ? countTo(46, 42, p(t, B1, 0.35)) : t < B2 ? countTo(42, 46, p(t, BACK, 0.35)) : countTo(46, 42, p(t, B2, 0.35));
    text(num, String(v));
    const bump = Math.max(...[B1, BACK, B2].map(a => (t >= a && t < a + 0.3 ? 1 - (t - a) / 0.3 : 0)));
    css(num, { transform: `scale(${(1 + bump * 0.12).toFixed(4)})`, color: t >= BACK && t < BACK + 0.6 ? '#86efac' : '#fff' });
    const chip = (el, s, e) => { const k = p(t, s, 0.25, E.outBack) * (1 - p(t, e, 0.15)); css(el, { opacity: clamp(k * 1.5), transform: `scale(${lerp(0.7, 1, clamp(k)).toFixed(4)})` }); };
    // една и съща табелка "on hold" за двете задръжки
    chip(hold, ...(t < B2 ? [B1, BACK] : [B2, OK]));
    chip(back, BACK, B2);
    chip(paid, OK, 99);

    // опит 1 → отрязан; опит 2 → валидиран
    const second = t >= B2;
    css(a1, { opacity: 1 - p(t, B2, 0.2) }); css(a2, { opacity: p(t, B2, 0.2) });
    const prog = second ? p(t, B2 + 0.1, OK - B2 - 0.2, E.inOutCubic) : 0.87 * p(t, B1, FAIL - B1, E.outCubic);
    const failed = !second && t >= FAIL;
    css(fill, { transform: `scaleX(${prog.toFixed(4)})`, background: failed ? 'linear-gradient(90deg,#b91c1c,#ef4444)' : second && t >= OK ? 'linear-gradient(90deg,#16a34a,#4ade80)' : '' });
    text(pct, failed ? 'stopped' : `${Math.round(prog * 100)}%`);
    css(pct, { color: failed ? '#f87171' : second && t >= OK ? '#86efac' : '#d4d4d8' });
    const fi = Math.min(FILES.length - 1, Math.floor(prog * FILES.length));
    text(file, failed ? 'server.lua ✕' : second && t >= OK ? 'All files written' : `Writing ${FILES[second ? fi : Math.min(3, fi)]}…`);
    const bd = p(t, FAIL + 0.05, 0.3, E.outBack) * (1 - p(t, B2 - 0.1, 0.2));
    const [gx] = glitch(bad.firstChild, t, t >= FAIL && t < FAIL + 0.35 ? 1 - (t - FAIL) / 0.35 : 0);
    css(bad, { opacity: clamp(bd * 1.5), transform: `translate3d(${gx.toFixed(1)}px, 0, 0) scale(${lerp(0.85, 1, clamp(bd)).toFixed(4)})` });
    const gd = p(t, OK, 0.35, E.outBack);
    css(good, { opacity: clamp(gd * 1.5), transform: `scale(${lerp(0.85, 1, clamp(gd)).toFixed(4)})` });
  });
})();

rapidCards('h-burst', CARDS, 7.85, 11.4);
ctaScene({ strike: STRIKE, duration: DURATION });

}

bootFilm(buildFilm);
