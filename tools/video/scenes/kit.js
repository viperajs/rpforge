/**
 * What every presenter scene shares: timing helpers, word entrances, the
 * character's mouth and eyes, speech bubbles and particles. Load it after
 * lib.js and the scene's vo.js, below the scene's markup (it reads the DOM:
 * the .w elements and the character's #eyeL / #eyeR).
 *
 * The scene still owns the character's SVG, where it stands and what its
 * hands do, BLINKS (blink times) and SPEECH (the caption chunks).
 */
const WORDS = VO.words, wt = i => WORDS[i].a;

const E = { io: easeInOut, out: easeOutCubic, in: easeInCubic, expo: easeOutExpo, back: easeOutBack, lin: p => p };
// Keyframes: [time, value, ease of the move that ends here].
function kf(t, pts) {
  if (t <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) if (t < pts[i][0]) {
    const [t0, v0] = pts[i - 1], [t1, v1, e = 'io'] = pts[i];
    return lerp(v0, v1, E[e]((t - t0) / (t1 - t0)));
  }
  return pts[pts.length - 1][1];
}
const pop = (t, t0, d = .3, s = 1.9) => (t < t0 ? 0 : easeOutBack(clamp((t - t0) / d), s));
const bump = (t, t0, rate = 8) => (t < t0 ? 0 : Math.exp(-(t - t0) * rate));     // 1 at t0, then decays
const arc = (t, a, b) => Math.sin(Math.PI * prog(t, a, b));                       // 0 → 1 → 0 over [a, b]

// ---------- entrances: every .w element comes in at its word ----------
const ENT = [...document.querySelectorAll('.w')].map(el => ({ el, fx: el.dataset.fx,
  t0: (el.dataset.t ? +el.dataset.t : wt(+el.dataset.w)) + (+el.dataset.d || 0) }));
function entrances(t) {
  for (const { el, t0, fx } of ENT) {
    const x = t - t0;
    if (x < 0) { el.style.opacity = 0; continue; }
    let tr;
    if (fx === 'slam') tr = `scale(${lerp(2.7, 1, easeOutExpo(clamp(x / .3)))})`;
    else if (fx === 'rise') { const p = easeOutExpo(clamp(x / .42)); tr = `translateY(${lerp(96, 0, p)}px) rotate(${lerp(7, 0, p)}deg)`; }
    else if (fx === 'stamp') tr = `rotate(-6deg) scale(${lerp(2.6, 1, easeOutBack(clamp(x / .26), 2.6))})`;
    else tr = `scale(${lerp(.3, 1, easeOutBack(clamp(x / .3)))})`;
    el.style.opacity = clamp(x / .06); el.style.transform = tr;
  }
}

const STAR = (() => { let d = ''; for (let i = 0; i < 10; i++) { const r = i % 2 ? 14 : 33, a = -Math.PI / 2 + i * Math.PI / 5;
  d += (i ? 'L' : 'M') + (r * Math.cos(a)).toFixed(1) + ' ' + (r * Math.sin(a)).toFixed(1); } return d + 'Z'; })();
for (const id of ['eyeL', 'eyeR']) $(id).querySelector('.star').setAttribute('d', STAR);
const EYES = ['eyeL', 'eyeR'].map((id, i) => ({ g: $(id), cap: $(id).querySelector('.cap'), arc: $(id).querySelector('.arc'),
  star: $(id).querySelector('.star'), cx: i ? 252 : 148 }));

// Mouth shapes by letter: [width, opening], both 0..1.
const SHAPES = { a: [.95, 1], e: [1, .55], i: [1, .42], o: [.58, .95], u: [.46, .6], y: [.9, .4], w: [.42, .5], m: [.82, 0], b: [.82, 0], p: [.82, 0],
  f: [.86, .16], v: [.86, .16], r: [.62, .42], l: [.8, .5], s: [.9, .22], t: [.85, .25], d: [.85, .3], n: [.8, .25], k: [.8, .35], g: [.8, .35],
  c: [.85, .3], h: [.8, .5], j: [.7, .35] };
const CHARS = VO.chars;
function shapeAt(t) {
  for (const [c, a, b] of CHARS) if (t >= a && t < b + .02) return SHAPES[c.toLowerCase()] || (/[a-z0-9]/i.test(c) ? [.78, .3] : null);
  return null;
}
const envAt = t => { const x = Math.max(0, t) * VO.envRate, i = Math.floor(x); return lerp(VO.env[i] || 0, VO.env[i + 1] || 0, x - i); };
function mouthAt(t) {                       // the shape a little ahead of the sound, smoothed over ~90 ms
  let w = 0, o = 0, talk = 0; const N = 5;
  for (let k = 0; k < N; k++) { const s = shapeAt(t + .03 + (k - 2) * .022);
    if (s) { w += s[0]; o += s[1]; talk++; } else w += .7; }
  return { w: w / N, o: o / N * clamp(.3 + envAt(t + .01) * 1.5), talk: talk / N };
}
const blinkAt = t => { for (const b of BLINKS) if (t >= b && t < b + .14) return 1 - .92 * Math.sin(Math.PI * (t - b) / .14); return 1; };

function speech(t, bot) {
  for (const sp of SPEECH) {
    const el = sp.el;
    if (!bot || t < sp.a || t >= sp.b) { el.style.display = 'none'; continue; }
    el.style.display = 'block';
    const inP = pop(t, sp.a, .26, 2.2), outP = 1 - prog(t, sp.b - .1, sp.b), sc = inP * outP;
    const float = Math.sin(t * 2 * Math.PI / 1.7 + .6) * 5;
    if (sp.side === 'R') { style(el, { left: '436px', right: '', top: 1262 + float + 'px', transformOrigin: '0 60%', transform: `scale(${sc})` });
      style(sp.tail, { left: '-12px', top: '64px', bottom: '' }); }
    else if (sp.side === 'L') { style(el, { left: '96px', right: '', top: 1200 + float + 'px', transformOrigin: '100% 60%', transform: `scale(${sc})` });
      style(sp.tail, { left: '', right: '-12px', top: '64px', bottom: '' }); }
    else { style(el, { left: '50%', right: '', top: 1118 + float + 'px', transformOrigin: '50% 100%', transform: `translateX(-50%) scale(${sc})` });
      style(sp.tail, { left: 'calc(50% - 19px)', top: '', bottom: '-12px' }); }
    for (const [i, tk] of sp.toks.entries()) {
      const a = wt(tk.w), next = sp.toks[i + 1] ? wt(sp.toks[i + 1].w) : WORDS[tk.w].b + .25;
      if (t < a) { tk.el.style.color = ''; tk.el.style.transform = ''; continue; }
      tk.el.style.transform = `scale(${lerp(1.28, 1, easeOutCubic(clamp((t - a) / .2)))})`;
      tk.el.style.color = t < next ? '#ea580c' : '#0d0d13';
    }
  }
}

function embers(ctx, t, rgb) {
  for (let i = 0; i < 54; i++) {
    const sp = 60 + 150 * hash(i + 3), life = (t * sp + hash(i + 11) * 2100) % 2100;
    const x = hash(i) * 1080 + 46 * Math.sin(t * (.5 + hash(i + 5)) + i), y = 1960 - life;
    const r = 1.5 + 3.5 * hash(i + 7), a = (.25 + .5 * hash(i + 9)) * (.6 + .4 * Math.sin(t * 7 + i * 2)) * clamp(life / 300) * clamp((2100 - life) / 700);
    ctx.fillStyle = `rgba(${rgb},${a.toFixed(3)})`; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
  }
}
// A burst of sparks: each one a short streak along its path, pulled down by gravity.
function sparks(ctx, t, t0, x, y, n, seed, o = {}) {
  const x0 = t - t0; if (x0 < 0 || x0 > (o.life || 1.1) * 1.3) return;
  const { speed = 1100, grav = 1500, life = 1.1, a0 = 0, a1 = Math.PI * 2, rgb = '253,186,116', w = 4 } = o;
  const at = (i, tau) => { const ang = a0 + (a1 - a0) * hash(seed + i * 3.1), v = speed * (.35 + .65 * hash(seed + i * 7.7)), d = (1 - Math.exp(-tau * 2.6)) / 2.6;
    return [x + Math.cos(ang) * v * d, y + Math.sin(ang) * v * d + grav * tau * tau / 2]; };
  ctx.lineCap = 'round';
  for (let i = 0; i < n; i++) {
    const L = life * (.5 + .5 * hash(seed + i * 1.3)); if (x0 > L) continue;
    const [px, py] = at(i, x0), [qx, qy] = at(i, Math.max(0, x0 - .035)), f = 1 - x0 / L;
    ctx.strokeStyle = `rgba(${rgb},${f.toFixed(3)})`; ctx.lineWidth = w * (.4 + .6 * f) * (.6 + .8 * hash(seed + i));
    ctx.beginPath(); ctx.moveTo(qx, qy); ctx.lineTo(px, py); ctx.stroke();
  }
}
function ring(ctx, t, t0, x, y, r1, d, rgb, w = 10) {
  const p = prog(t, t0, t0 + d); if (p <= 0 || p >= 1) return;
  ctx.strokeStyle = `rgba(${rgb},${(1 - p).toFixed(3)})`; ctx.lineWidth = w * (1 - p) + 1;
  ctx.beginPath(); ctx.arc(x, y, r1 * easeOutExpo(p), 0, 7); ctx.stroke();
}
function coins(ctx, t, t0, x, y, n, seed) {
  const x0 = t - t0; if (x0 < 0 || x0 > 1.6) return;
  for (let i = 0; i < n; i++) {
    const ang = -Math.PI / 2 + (hash(seed + i * 2.3) - .5) * 2.2, v = 520 + 620 * hash(seed + i * 5.1);
    const px = x + Math.cos(ang) * v * x0, py = y + Math.sin(ang) * v * x0 + 1500 * x0 * x0 / 2, a = clamp((1.5 - x0) / .4);
    const r = 13 + 9 * hash(seed + i), squash = Math.abs(Math.cos(x0 * (8 + 6 * hash(seed + i * 9)) + i));
    ctx.fillStyle = `rgba(245,158,11,${a})`; ctx.beginPath(); ctx.ellipse(px, py, r * Math.max(.18, squash), r, 0, 0, 7); ctx.fill();
    ctx.fillStyle = `rgba(254,243,199,${a})`; ctx.beginPath(); ctx.ellipse(px, py, r * .55 * Math.max(.18, squash), r * .55, 0, 0, 7); ctx.fill();
  }
}
