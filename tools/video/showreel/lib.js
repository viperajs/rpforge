/**
 * Helpers shared by the showreel's modules. Everything is a pure function of
 * its arguments: no Math.random, no timers — a frame depends on t alone, so
 * the renderer can split the frames across workers and get the same video.
 */
// The frame. A 9:16 episode calls setFormat(1080, 1920) when it loads.
let W = 1920, H = 1080;
function setFormat(w, h) { W = w; H = h; }
const TAU = Math.PI * 2;

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, p) => a + (b - a) * p;
const prog = (t, a, b) => clamp((t - a) / (b - a));
const smooth = p => p * p * (3 - 2 * p);
const mix3 = (a, b, p) => a.map((v, i) => lerp(v, b[i], p));

// Easing — the house curves. Expo out for anything that "lands", back for
// things that should overshoot and settle, quint in-out for camera moves.
const E = {
  outCubic: p => 1 - (1 - p) ** 3,
  inCubic: p => p ** 3,
  outQuart: p => 1 - (1 - p) ** 4,
  outQuint: p => 1 - (1 - p) ** 5,
  inQuart: p => p ** 4,
  outExpo: p => (p >= 1 ? 1 : 1 - 2 ** (-10 * p)),
  inExpo: p => (p <= 0 ? 0 : 2 ** (10 * p - 10)),
  inOutCubic: p => (p < .5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2),
  inOutQuint: p => (p < .5 ? 16 * p ** 5 : 1 - (-2 * p + 2) ** 5 / 2),
  inOutExpo: p => (p <= 0 ? 0 : p >= 1 ? 1 : p < .5 ? 2 ** (20 * p - 10) / 2 : (2 - 2 ** (-20 * p + 10)) / 2),
  outBack: (p, s = 1.7) => 1 + (s + 1) * (p - 1) ** 3 + s * (p - 1) ** 2,
  // Damped spring that reaches 1 and rings a little — for slams.
  spring: (p, k = 7, d = 5.5) => (p <= 0 ? 0 : 1 - Math.exp(-d * p) * Math.cos(k * p)),
};
// tw(t, a, b, ease) = eased progress of t through [a, b].
const tw = (t, a, b, ease = E.outCubic) => ease(prog(t, a, b));

// Deterministic randomness.
function rng(seed) {
  let s = seed >>> 0;
  return () => { s = (s + 0x6D2B79F5) >>> 0; let x = s;
    x = Math.imul(x ^ (x >>> 15), x | 1); x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296; };
}
const hash = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const noise = (t, seed = 0) => { const i = Math.floor(t), f = t - i, u = f * f * (3 - 2 * f);
  return lerp(hash(i + seed * 57.3), hash(i + 1 + seed * 57.3), u) * 2 - 1; };
// Two octaves — for handheld drift.
const fbm = (t, seed = 0) => noise(t, seed) * .7 + noise(t * 2.3, seed + 9) * .3;

// ---------- 2D drawing helpers ----------
function rrect(c, x, y, w, h, r) {
  r = Math.min(r, w / 2, h / 2);
  c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}
const font = (weight, size, fam = 'Outfit') =>
  `${weight} ${size}px ${fam === 'mono' ? '"JetBrains Mono"' : fam === 'ui' ? 'Inter' : 'Outfit'}, sans-serif`;
function canvas(w, h) { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; }

// Text with tracking (letter-spacing) — canvas has it natively in Chromium.
function text(c, s, x, y, { f, fill = '#fff', align = 'left', base = 'alphabetic', track = 0, alpha = 1 } = {}) {
  c.save(); c.font = f; c.letterSpacing = track + 'px'; c.textAlign = align; c.textBaseline = base;
  c.globalAlpha *= alpha; c.fillStyle = fill; c.fillText(s, x, y); c.restore();
}
function measure(c, s, f, track = 0) { c.save(); c.font = f; c.letterSpacing = track + 'px';
  const w = c.measureText(s).width; c.restore(); return w; }

// Per-letter reveal: each glyph rises out of a mask line with a stagger.
// Returns the total width so callers can place things after it.
function riseText(c, s, x, y, t, t0, { f, fill = '#fff', track = 0, stagger = .028, dur = .42, rise = 1.1, ease = E.outExpo, align = 'left' } = {}) {
  c.save(); c.font = f; c.letterSpacing = track + 'px';
  const total = c.measureText(s).width;
  let cx = align === 'center' ? x - total / 2 : align === 'right' ? x - total : x;
  const m = c.measureText('M'); const capH = m.actualBoundingBoxAscent;
  c.beginPath(); c.rect(cx - 40, y - capH * 1.35, total + 80, capH * 1.35 + capH * .45); c.clip();
  c.fillStyle = fill; c.textBaseline = 'alphabetic';
  const base = c.globalAlpha;            // fades set by the caller still apply
  for (let i = 0; i < s.length; i++) {
    // Each glyph where the whole word puts it — kerned, so a word drawn a
    // letter at a time is as wide as measureText says (and as wordLine lays
    // it out). measureText already includes letterSpacing in Chromium.
    const ch = s[i], gx = cx + (i ? c.measureText(s.slice(0, i)).width : 0);
    const p = tw(t, t0 + i * stagger, t0 + i * stagger + dur, ease);
    if (p > 0) { c.globalAlpha = base * clamp(p * 1.6); c.fillText(ch, gx, y + (1 - p) * capH * rise); }
  }
  c.restore(); return total;
}

// Scramble/decode text: characters settle left to right from random glyphs.
const GLYPHS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#$%&*+=<>/\\{}[]';
function scramble(s, p, seed = 1) {
  let out = '';
  const q = p * 1.2;                     // so the last characters settle by p = 1
  for (let i = 0; i < s.length; i++) {
    const at = i / Math.max(1, s.length);
    if (q >= at + .2 || s[i] === ' ') out += s[i];
    else if (q > at - .05) out += GLYPHS[Math.floor(hash(i * 13.7 + seed + Math.floor(p * 40)) * GLYPHS.length)];
    else out += ' ';
  }
  return out;
}

// A line of words, each with its own start time and colour, laid out as one
// centred (or left-aligned) line — every word rises in on its own cue.
function wordLine(c, words, x, y, t, { f, track = 0, align = 'center', gap = .28, ...o } = {}) {
  c.save(); c.font = f; c.letterSpacing = track + 'px';
  const sp = c.measureText(' ').width * (1 + gap);
  const ws = words.map(w => c.measureText(w.s).width);
  const total = ws.reduce((a, b) => a + b, 0) + sp * (words.length - 1);
  c.restore();
  let cx = align === 'center' ? x - total / 2 : align === 'right' ? x - total : x;
  words.forEach((w, i) => { riseText(c, w.s, cx, y, t, w.t, { f, track, fill: w.fill || '#ececf2', ...o }); cx += ws[i] + sp; });
  return total;
}
