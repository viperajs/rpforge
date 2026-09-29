/* 4-секундна вертикална "бумпер" реклама (1080x1920): цената при големите
 * магазини срещу "направи си го сам" с RP Forge.
 *
 *   0.00  шест цени от популярен FiveM магазин → общо £270 за 6 скрипта
 *   1.75  оранжева лента → Studio €54.99 = 37 билда (≈ €1.47 всеки)
 *   3.10  удар по наковалнята → rpforge.co
 *
 * Честно сравнение: без име и лого на магазина (цените са от публичната му
 * страница, Sep 2026), и без "същите скриптове по-евтино" — готовият платен
 * скрипт и билдът ти не са едно и също, затова е "OR BUILD YOUR OWN".
 * Цената е редовната (backend/pricing.py: Studio 5499 ¢ / 150 кредита), не
 * промоционалната — промоцията изтича, клипът остава. Advanced билд = 4
 * кредита (backend/model_tiers.py): 150 / 4 = 37 билда, 54.99 × 4 / 150 = €1.47.
 */
'use strict';

const DURATION = 4;
FILM.duration = DURATION;
FILM.out = 'promo/shorts/rpforge-price-4s.mp4';
FILM.music = { start: 0, drumsFrom: 0, drumsTo: 2.95, full: [[0, 2.95]], light: [], gaps: [[2.95, 3.1]],
               arpFrom: 0, fills: false, transpose: 5, prog: [0, 2, 3, 1], fadeOut: 0.35 };

function buildFilm() {

const TAGS = [-0.04, 0.09, 0.22, 0.35, 0.48, 0.61];
const COUNT0 = 0.8, TOTAL = 1.2, WIPE = 1.75;
const PRICE = 1.85, N0 = 2.05, N37 = 2.5, STRIKE = 3.1;

shortBase({
  strikes: [
    ...TAGS.map(a => [Math.max(0, a), 0.15, 0.06]),
    [TOTAL, 0.6, 0.35], [PRICE, 0.2, 0.1], [N37, 0.5, 0.3], [STRIKE, 0.85, 1],
  ],
  duration: DURATION,
  fadeOut: [0.22, 0.2],
});

// оранжевата лента мете между проблема и решението — над двете сцени
const band = $('#p-band');
$('#world').appendChild(band);
always(t => {
  const on = t >= WIPE - 0.14 && t < WIPE + 0.14;
  css(band, { transform: `translate3d(${(on ? lerp(-700, W + 180, (t - WIPE + 0.14) / 0.28) : -2000).toFixed(1)}px, 0, 0) skewX(-18deg)` });
});

// ── 0.00 · големите магазини ─────────────────────────────────────────────
(function stores() {
  const S = $('#p-stores'), kick = $('#p-stores .pk'), tags = $$('#p-stores .ptag');
  const total = $('#p-stores .total'), tv = $('#p-total'), note = $('#p-stores .note');
  TAGS.forEach(a => cue(Math.max(0, a), 'pop', { v: 0.8 }));
  for (let k = 0; k < 5; k++) cue(COUNT0 + k * 0.08, 'tick', { v: 0.7 });
  cue(TOTAL, 'stamp');
  cue(WIPE, 'whoosh', { d: 0.25, v: 0.9 });
  scene('p-stores', 0, 1.82, t => {
    sceneFade(S, t, -1, 1.82, { fin: 0.01, fout: 0.18, zout: 0.12, blur: 14 });
    rise(kick, p(t, -0.12, 0.3, E.outQuint), { y: 20, blur: 6 });
    tags.forEach((el, i) => {
      const k = p(t, TAGS[i], 0.16, E.outExpo);
      css(el, { opacity: clamp(k * 3).toFixed(3), transform: `scale(${lerp(1.45, 1, k).toFixed(4)}) rotate(${((1 - k) * (i % 2 ? 6 : -6)).toFixed(2)}deg)`,
                filter: k >= 1 ? 'none' : `blur(${((1 - k) * 12).toFixed(2)}px)` });
    });
    rise(total, p(t, COUNT0 - 0.05, 0.25, E.outQuint), { y: 30, blur: 8 });
    text(tv, `£${countTo(0, 270, p(t, COUNT0, TOTAL - COUNT0, E.outCubic))}`);
    const s = p(t, TOTAL, 0.25, E.outBack);
    css(tv, { transform: `scale(${(t < TOTAL ? 1 : lerp(1.35, 1, s)).toFixed(4)})` });
    rise(note, p(t, 0.3, 0.4), { y: 10, blur: 3 });
  });
})();

// ── 1.75 · RP Forge ─────────────────────────────────────────────────────
(function forge() {
  const S = $('#p-forge'), kick = $('#p-forge .pk'), price = $('#p-forge .price'), arrow = $('#p-forge .arrow');
  const big = $('#p-37'), lbl = $('#p-forge .lbl'), each = $('#p-forge .each'), note = $('#p-forge .note');
  cue(PRICE, 'hit');
  for (let k = 0; k < 6; k++) cue(N0 + k * 0.075, 'tick', { v: 0.8 });
  cue(N37, 'success'); cue(N37 + 0.05, 'coin');
  cue(2.6, 'riser', { d: STRIKE - 2.6 });
  burst(N37 + 0.02, 540, rel(big).cy, 120, { seed: 51, power: 0.8, up: 0.7 });
  scene('p-forge', 1.72, 3.14, t => {
    sceneFade(S, t, 1.72, 3.14, { fin: 0.1, fout: 0.16, zin: 0.08, zout: 0.15, blur: 12 });
    rise(kick, p(t, 1.78, 0.25, E.outQuint), { y: 24, blur: 6 });
    const pk = p(t, PRICE, 0.2, E.outExpo);
    css(price, { opacity: clamp(pk * 3), transform: `scale(${lerp(1.5, 1, pk).toFixed(4)})`, filter: pk >= 1 ? 'none' : `blur(${((1 - pk) * 12).toFixed(2)}px)` });
    const ak = p(t, 1.98, 0.25, E.outBack);
    css(arrow, { opacity: clamp(ak), transform: `translate3d(0, ${((1 - ak) * -30 + Math.sin(t * 12) * 4 * ak).toFixed(1)}px, 0)` });
    const nk = p(t, N0, 0.12, E.outCubic);
    text(big, String(countTo(0, 37, p(t, N0, N37 - N0, E.outCubic))));
    const s = p(t, N37, 0.3, E.outBack);
    css(big, { opacity: nk, transform: `scale(${(t < N37 ? lerp(0.8, 1, nk) : lerp(1.3, 1, s)).toFixed(4)})` });
    rise(lbl, p(t, N37 + 0.02, 0.25, E.outQuint), { y: 24, blur: 6 });
    const ek = p(t, N37 + 0.12, 0.3, E.outBack);
    css(each, { opacity: clamp(ek * 1.5), transform: `scale(${lerp(0.7, 1, ek).toFixed(4)})` });
    rise(note, p(t, N37 + 0.15, 0.3), { y: 10, blur: 3 });
  });
})();

// ── 3.10 · удар → rpforge.co ─────────────────────────────────────────────
(function fin() {
  const S = $('#p-fin'), mark = $('#f-mark'), word = $('#f-word'), url = $('#f-url');
  cue(STRIKE, 'impact');
  cue(3.36, 'pop');
  burst(STRIKE, 540, rel(mark).cy, 220, { seed: 7, power: 1.0 });
  scene('p-fin', 3.06, DURATION, t => {
    sceneFade(S, t, 3.06, DURATION + 1, { fin: 0.01 });
    const k = p(t, STRIKE, 0.4, E.outExpo), cool = p(t, STRIKE, 0.8, E.outCubic);
    css(mark, {
      opacity: t < STRIKE ? 0 : 1,
      transform: `scale(${lerp(1.4, 1, k).toFixed(4)})`,
      filter: `brightness(${lerp(3.4, 1, cool).toFixed(3)}) saturate(${lerp(0.35, 1, cool).toFixed(3)}) drop-shadow(0 0 ${lerp(80, 30, cool).toFixed(1)}px rgba(249,115,22,${lerp(0.95, 0.5, cool).toFixed(3)}))`,
    });
    rise(word, p(t, 3.2, 0.3, E.outQuint), { y: 50, blur: 10 });
    const u = p(t, 3.34, 0.35, E.outBack), pulse = 0.5 + 0.5 * Math.sin((t - 3.34) * 9);
    css(url, { opacity: clamp(u * 1.5), transform: `translateX(-50%) scale(${lerp(0.7, 1, u).toFixed(4)})` });
    css(url.firstChild, { boxShadow: `0 16px 70px rgba(249,115,22,${(0.35 + pulse * 0.35).toFixed(3)})` });
  });
})();

}

bootFilm(buildFilm);
