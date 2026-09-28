/* Общите ефекти на филмите: фон с жарава, искри, зърно, светкавица, разклащане.
 * Всичко е чиста функция на времето, като останалото (виж lib.js).
 *
 * Използват ги и film.html (1920x1080), и short.html (1080x1920) — затова
 * позициите на светлините се подават отвън, а не са закковани тук.
 */
'use strict';

/**
 * Фонът: мрежа от точки, три бавно плаващи оранжеви светлини, изгряваща жарава.
 * glows: [[t => [cx, cy], w, h], …] — по един за .g1, .g2, .g3.
 */
function fxBackground(glows, { embers = 80 } = {}) {
  const grid = $('#bg .grid'), gl = [$('#bg .g1'), $('#bg .g2'), $('#bg .g3')];
  const cv = $('#embers'), ctx = cv.getContext('2d');
  const r = rng(11), EMB = [];
  for (let i = 0; i < embers; i++) {
    EMB.push({ x: r() * W, y: r() * (H + 100), v: 18 + r() * 46, s: 0.8 + r() * 2.2,
               a: 0.25 + r() * 0.55, f: 0.8 + r() * 2.4, ph: r() * 6.28, amp: 10 + r() * 40 });
  }
  always(t => {
    css(grid, { transform: `translate3d(${-((t * 7) % 34).toFixed(2)}px, ${-((t * 4) % 34).toFixed(2)}px, 0)` });
    const place = (el, cx, cy, w, h) => css(el, { transform: `translate3d(${(cx - w / 2).toFixed(1)}px, ${(cy - h / 2).toFixed(1)}px, 0)` });
    glows.forEach(([fn, w, h], i) => { const [cx, cy] = fn(t); place(gl[i], cx, cy, w, h); });

    ctx.clearRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'lighter';
    for (const e of EMB) {
      const y = H + 50 - ((e.y + e.v * t) % (H + 100));
      const x = e.x + Math.sin(t * 0.6 + e.ph) * e.amp;
      const fl = 0.55 + 0.45 * Math.sin(t * e.f * 2 + e.ph);
      const a = e.a * fl * clamp(y / 300) * 0.8;
      ctx.fillStyle = `rgba(249,115,22,${(a * 0.18).toFixed(3)})`;
      ctx.beginPath(); ctx.arc(x, y, e.s * 4, 0, 6.283); ctx.fill();
      ctx.fillStyle = `rgba(253,186,116,${a.toFixed(3)})`;
      ctx.beginPath(); ctx.arc(x, y, e.s, 0, 6.283); ctx.fill();
    }
    ctx.globalCompositeOperation = 'source-over';
  });
}

/** Искри от "удар по наковалнята". Всяка частица е аналитична функция на възрастта си. */
const BURSTS = [];
function burst(t, x, y, n, { seed = 1, power = 1, up = 0.75 } = {}) {
  const r = rng(seed), parts = [];
  for (let i = 0; i < n; i++) {
    const down = r() > up;
    const ang = down ? Math.PI * (0.1 + r() * 0.8) : -Math.PI * (0.02 + r() * 0.96);
    const v = (380 + Math.pow(r(), 1.6) * 1500) * power;
    parts.push({ dx: Math.cos(ang) * v, dy: Math.sin(ang) * v, life: 0.45 + r() * 1.25, w: 1 + r() * 2.4 });
  }
  BURSTS.push({ t, x, y, parts });
}
function fxSparks() {
  const cv = $('#fx'), ctx = cv.getContext('2d');
  const K = 3.2, G = 1400;
  const pos = (pt, a) => { const d = (1 - Math.exp(-K * a)) / K; return [pt.dx * d, pt.dy * d + 0.5 * G * a * a]; };
  always(t => {
    ctx.clearRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'lighter';
    ctx.lineCap = 'round';
    for (const b of BURSTS) {
      const age0 = t - b.t;
      if (age0 < 0 || age0 > 2) continue;
      for (const pt of b.parts) {
        if (age0 > pt.life) continue;
        const u = age0 / pt.life;
        const [x1, y1] = pos(pt, age0), [x0, y0] = pos(pt, Math.max(0, age0 - 0.03));
        const col = u < 0.18 ? '255,247,237' : u < 0.45 ? '253,186,116' : u < 0.75 ? '249,115,22' : '239,68,68';
        ctx.strokeStyle = `rgba(${col},${(1 - u * u).toFixed(3)})`;
        ctx.lineWidth = pt.w * (1 - u * 0.7);
        ctx.beginPath(); ctx.moveTo(b.x + x0, b.y + y0); ctx.lineTo(b.x + x1, b.y + y1); ctx.stroke();
      }
    }
    ctx.globalCompositeOperation = 'source-over';
  });
}

/**
 * Зърно, светкавица, разклащане и затъмнение в началото/края.
 * strikes: [[t, сила, светкавица=1], …] — удари, които светват и разтърсват кадъра.
 */
function fxGrade({ strikes, duration, fadeIn = 0.35, fadeOut = [1.2, 1.1] }) {
  const n = document.createElement('canvas'); n.width = n.height = 256;
  const c = n.getContext('2d'), img = c.createImageData(256, 256), r = rng(5);
  for (let i = 0; i < img.data.length; i += 4) { const v = (r() * 255) | 0; img.data[i] = img.data[i + 1] = img.data[i + 2] = v; img.data[i + 3] = 255; }
  c.putImageData(img, 0, 0);
  const grain = $('#grain');
  grain.style.backgroundImage = `url(${n.toDataURL()})`;
  const flash = $('#flash'), black = $('#black'), world = $('#world');
  always(t => {
    // зърното се сменя 12 пъти в секунда: достатъчно за "филм", без да изяжда битрейта
    const f = Math.floor(t * 12);
    const h1 = ((Math.sin(f * 12.9898) * 43758.5453) % 1 + 1) % 1, h2 = ((Math.sin(f * 78.233) * 12543.123) % 1 + 1) % 1;
    css(grain, { transform: `translate3d(${(h1 * 128) | 0}px, ${(h2 * 128) | 0}px, 0)` });
    let fl = 0, sh = 0;
    for (const [s, a, fs = 1] of strikes) {
      if (t >= s) { fl = Math.max(fl, a * fs * Math.exp(-(t - s) * 7)); sh = Math.max(sh, 16 * a * Math.exp(-(t - s) * 9)); }
    }
    css(flash, { opacity: fl.toFixed(3) });
    css(world, { transform: sh > 0.2 ? `translate3d(${(sh * Math.sin(t * 97)).toFixed(2)}px, ${(sh * Math.cos(t * 83)).toFixed(2)}px, 0)` : 'none' });
    css(black, { opacity: (fadeIn ? 1 - p(t, 0, fadeIn, E.linear) : 0) + p(t, duration - fadeOut[0], fadeOut[1], E.inOutCubic) });
  });
}
