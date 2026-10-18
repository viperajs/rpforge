/**
 * Shared tokens for every scene: colours (from frontend-react/src/index.css),
 * eases, a closed-form spring, and the helpers that place things on screen.
 * Pure functions only — every value is a function of the frame number.
 */
(function (root) {
  const C = {
    bg: '#07070b', surface: '#0d0d13', surface2: '#13131a', surface3: '#1c1c26', composer: '#101017',
    line: 'rgba(255,255,255,0.07)', lineStrong: 'rgba(255,255,255,0.12)',
    text: '#f0f0f5', muted: '#a1a1aa', subtle: '#71717a',
    accent: '#f97316', accentHi: '#fb923c', accent2: '#ef4444', ok: '#34d399', okSoft: '#6ee7b7',
  };
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const lerp = (a, b, p) => a + (b - a) * p;
  // Progress of frame f through [a, b].
  const prog = (f, a, b) => clamp((f - a) / (b - a));
  const E = {
    outExpo: p => (p >= 1 ? 1 : 1 - Math.pow(2, -10 * p)),
    outCubic: p => 1 - Math.pow(1 - p, 3),
    outQuint: p => 1 - Math.pow(1 - p, 5),
    inCubic: p => p * p * p,
    inQuart: p => p * p * p * p,
    inOut: p => (p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2),
    inOutQuint: p => (p < .5 ? 16 * p ** 5 : 1 - Math.pow(-2 * p + 2, 5) / 2),
    outBack: (p, s = 1.7) => 1 + (s + 1) * Math.pow(p - 1, 3) + s * Math.pow(p - 1, 2),
  };
  // Underdamped spring from 0 to 1, `df` frames after it starts. freq in Hz, zeta = damping ratio.
  function spring(df, freq = 2.2, zeta = 0.55) {
    if (df <= 0) return 0;
    const t = df / 60, w = 2 * Math.PI * freq, wd = w * Math.sqrt(1 - zeta * zeta);
    return 1 - Math.exp(-zeta * w * t) * (Math.cos(wd * t) + (zeta * w / wd) * Math.sin(wd * t));
  }
  // Deterministic value noise in [-1, 1].
  const hash = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
  const noise = (t, s = 0) => { const i = Math.floor(t), f = t - i, u = f * f * (3 - 2 * f);
    return lerp(hash(i + s * 57), hash(i + 1 + s * 57), u) * 2 - 1; };
  // Rect helpers: {x, y, w, h} in screen pixels.
  const R = {
    of: el => { const b = el.getBoundingClientRect(); return { x: b.left, y: b.top, w: b.width, h: b.height }; },
    lerp: (a, b, p) => ({ x: lerp(a.x, b.x, p), y: lerp(a.y, b.y, p), w: lerp(a.w, b.w, p), h: lerp(a.h, b.h, p) }),
    cx: r => r.x + r.w / 2, cy: r => r.y + r.h / 2,
  };
  root.TOK = { C, clamp, lerp, prog, E, spring, noise, R };
})(this);
