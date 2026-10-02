/* Общото за вертикалните 15-секундни клипове (short*.html).
 *
 * Всеки клип има своя кука и своя среда, но един и същ скелет: фон и зърно
 * за 1080x1920, лента за напредък горе, бърза серия карти в ритъм и удар по
 * наковалнята в края, който води към rpforge.co. Тук е скелетът; клиповете
 * подават само времената и съдържанието.
 */
'use strict';

function rel(el, root = $('#stage')) {
  const a = el.getBoundingClientRect(), b = root.getBoundingClientRect();
  return { x: a.left - b.left, y: a.top - b.top, w: a.width, h: a.height,
           cx: a.left - b.left + a.width / 2, cy: a.top - b.top + a.height / 2 };
}

/** Фон, искри, зърно, светкавици и лентата за напредък — за вертикален кадър. */
function shortBase({ strikes, duration, fadeOut = [0.5, 0.45] }) {
  fxBackground([
    [t => [540 + 280 * Math.sin(t * 0.4), 380 + 160 * Math.cos(t * 0.33)], 1500, 1100],
    [t => [700 + 200 * Math.cos(t * 0.3), 1550 + 140 * Math.sin(t * 0.37)], 1200, 1000],
    [t => [300 + 250 * Math.sin(t * 0.25 + 1), 1000 + 260 * Math.cos(t * 0.29)], 900, 900],
  ]);
  fxSparks();
  fxGrade({ strikes, duration, fadeIn: 0, fadeOut });
  always(t => css($('#progress i'), { transform: `scaleX(${clamp(t / duration).toFixed(4)})` }));
}

/**
 * Бърза серия: по една карта на удар, оранжева лента мете кадъра на всеки
 * разрез. `at` — моментите на картите; последната стои до края на сцената.
 */
function rapidCards(id, at, start, end) {
  const S = document.getElementById(id), cards = $$('.bcard', S), band = $('.band', S);
  at.forEach(a => { cue(a, 'whoosh', { d: 0.22, v: 0.55 }); cue(a + 0.02, 'pop', { v: 0.9 }); });
  scene(id, start, end, t => {
    sceneFade(S, t, start, end, { fin: 0.15, fout: 0.28, zin: 0.02, zout: 0.15 });
    cards.forEach((el, i) => {
      const a = at[i], b = i < at.length - 1 ? at[i + 1] : 99;
      const on = t >= a && t < b;
      show(el, on);
      if (!on) return;
      const k = p(t, a, 0.24, E.outExpo);
      const big = el.lastChild, kick = el.firstChild;
      css(big, { transform: `scale(${(lerp(1.4, 1, k) * (1 + (t - a) * 0.05)).toFixed(4)})`, opacity: clamp(k * 2).toFixed(3),
                 filter: k >= 1 ? 'none' : `blur(${((1 - k) * 14).toFixed(2)}px)` });
      rise(kick, p(t, a + 0.04, 0.25, E.outQuint), { y: 20, blur: 4 });
    });
    let bx = -2000;
    for (const a of at) if (t >= a - 0.13 && t < a + 0.13) bx = lerp(-700, W + 180, (t - a + 0.13) / 0.26);
    css(band, { transform: `translate3d(${bx.toFixed(1)}px, 0, 0) skewX(-18deg)` });
  });
}

/** Финалът: засилване, удар по наковалнята с искри, RP FORGE, rpforge.co. */
function ctaScene({ strike, duration }) {
  const S = $('#h-cta'), mark = $('#ct-mark'), letters = $$('#ct-word span'), tag = $('#ct-tag'), url = $('#ct-url'), sub = $('#ct-sub');
  const T = d => +(strike + d).toFixed(4);
  cue(T(-0.6), 'riser', { d: strike - T(-0.6) });
  cue(strike, 'impact');
  cue(T(1.15), 'pop');
  const mk = rel(mark);
  burst(strike, 540, mk.cy, 240, { seed: 7, power: 1.0 });
  scene('h-cta', T(-0.5), duration, t => {
    sceneFade(S, t, T(-0.5), duration + 1, { fin: 0.01 });
    const k = p(t, strike, 0.5, E.outExpo), cool = p(t, strike, 1.5, E.outCubic);
    css(mark, {
      opacity: t < strike ? 0 : 1,
      transform: `translate3d(0, ${(Math.sin((t - strike) * 1.6) * 5).toFixed(2)}px, 0) scale(${lerp(1.35, 1, k).toFixed(4)})`,
      filter: `brightness(${lerp(3.4, 1, cool).toFixed(3)}) saturate(${lerp(0.35, 1, cool).toFixed(3)}) drop-shadow(0 0 ${lerp(80, 30, cool).toFixed(1)}px rgba(249,115,22,${lerp(0.95, 0.5, cool).toFixed(3)}))`,
    });
    letters.forEach((el, i) => {
      const kk = p(t, T(0.35) + i * 0.045, 0.6, E.outQuint);
      css(el, { opacity: kk, transform: `translate3d(0, ${((1 - kk) * 80).toFixed(1)}px, 0)`, filter: kk >= 1 ? 'none' : `blur(${((1 - kk) * 10).toFixed(2)}px)` });
    });
    rise(tag, p(t, T(0.8), 0.6, E.outQuint), { y: 24, blur: 8 });
    const u = p(t, T(1.15), 0.6, E.outBack), pulse = 0.5 + 0.5 * Math.sin((t - T(1.15)) * 5);
    css(url, { opacity: clamp(u * 1.5), transform: `translateX(-50%) scale(${lerp(0.75, 1, u).toFixed(4)})` });
    css(url.firstChild, { boxShadow: `0 16px 70px rgba(249,115,22,${(0.35 + pulse * 0.35).toFixed(3)}), 0 0 0 ${(pulse * 12).toFixed(1)}px rgba(249,115,22,${(0.14 * (1 - pulse)).toFixed(3)})` });
    rise(sub, p(t, T(1.55), 0.6, E.outQuint), { y: 20, blur: 6 });
  });
}

/** Шрифтове и картинки → сценарий → първи кадър → готово за render.js. */
function bootFilm(build) {
  Promise.all([...document.fonts].map(f => f.load().catch(() => {})))
    .then(() => document.fonts.ready)
    .then(() => Promise.all($$('img').map(i => i.decode().catch(() => {}))))
    .then(() => {
      build();
      CUES.sort((a, b) => a.t - b.t);
      seek(0);
      FILM.ready = true;
    });
}

/** Детерминиран "шум" по номер на кадър — за трептене, което се повтаря бит по бит. */
const fhash = (f, s = 0) => ((Math.sin(f * 12.9898 + s * 78.233) * 43758.5453) % 1 + 1) % 1;

/**
 * Glitch: RGB разместване (червено/циан) и подскачане, amt 0..1. Връща
 * отместването, за да го вгради извикващият в своя transform.
 */
function glitch(el, t, amt) {
  if (amt < 0.01) { css(el, { textShadow: 'none' }); return [0, 0]; }
  const f = Math.floor(t * 30);
  const sx = 6 + 16 * amt * fhash(f, 3);
  css(el, { textShadow: `${sx.toFixed(1)}px 0 rgba(255,45,85,0.9), ${(-sx).toFixed(1)}px 0 rgba(34,211,238,0.9)` });
  return [(fhash(f, 1) - 0.5) * 40 * amt, (fhash(f, 2) - 0.5) * 14 * amt];
}

/** Докосване с пръст: кръг, който се разширява и гасне от момента `at`. */
function tapFx(el, t, at, cx, cy) {
  const k = p(t, at, 0.5, E.outCubic);
  css(el, { left: `${(cx - 75).toFixed(1)}px`, top: `${(cy - 75).toFixed(1)}px`,
            opacity: t < at ? 0 : (0.9 * (1 - k)).toFixed(3), transform: `scale(${lerp(0.3, 1.5, k).toFixed(4)})` });
}

/**
 * Караоке надпис: думите светват, когато се изговарят. `lines` е масив от
 * изречения [{ from, to, words: [[дума, начало], …] }] — началата идват от
 * разпознаване на говора (faster-whisper) върху самия запис на гласа, не от
 * преценка, затова не се разминават.
 */
function Karaoke(el, lines) {
  el.innerHTML = lines.map(l => `<div class="kl">${l.words.map(([w]) => `<span>${esc(w)}</span>`).join(' ')}</div>`).join('');
  const rows = $$('.kl', el);
  return t => {
    lines.forEach((l, i) => {
      const row = rows[i], vis = inOut(t, l.from, l.to, 0.15, 0.18);
      css(row, { opacity: vis.toFixed(3), transform: `translate3d(0, ${((1 - p(t, l.from, 0.25, E.outQuint)) * 24).toFixed(1)}px, 0)` });
      if (vis <= 0) return;
      Array.from(row.children).forEach((sp, j) => {
        const t0 = l.words[j][1], t1 = j + 1 < l.words.length ? l.words[j + 1][1] : l.to;
        const now = t >= t0 && t < t1, past = t >= t1;
        css(sp, { color: now ? '#fb923c' : past ? '#f7f7fa' : 'rgba(247,247,250,0.2)',
                  transform: `scale(${(now ? lerp(1.14, 1.04, p(t, t0, 0.18, E.outCubic)) : 1).toFixed(4)})` });
      });
    });
  };
}
