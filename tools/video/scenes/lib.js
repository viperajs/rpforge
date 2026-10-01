/**
 * Общи помощници за сцените, рендерирани от ../frames.js.
 *
 * Всичко тук е чиста функция — никакъв Math.random, никакви таймери — защото
 * кадърът трябва да зависи само от t.
 */
const $ = id => document.getElementById(id);
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const prog = (t, a, b) => clamp((t - a) / (b - a));
const lerp = (a, b, p) => a + (b - a) * p;
const easeOutCubic = p => 1 - Math.pow(1 - p, 3);
const easeInCubic = p => p * p * p;
const easeOutExpo = p => (p >= 1 ? 1 : 1 - Math.pow(2, -10 * p));
const easeInOut = p => (p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
const easeOutBack = (p, s = 1.9) => 1 + (s + 1) * Math.pow(p - 1, 3) + s * Math.pow(p - 1, 2);
// Deterministic noise: same t, same shake — frames must not depend on Math.random.
const hash = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const noise = (t, seed) => { const i = Math.floor(t), f = t - i, u = f * f * (3 - 2 * f);
  return lerp(hash(i + seed * 57), hash(i + 1 + seed * 57), u) * 2 - 1; };
const esc = s => s.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
const style = (el, o) => Object.assign(el.style, o);
// A scene is shown for [a, b); its own entry/exit animations happen inside that window.
const show = (el, t, a, b) => { const on = t >= a && t < b; el.style.display = on ? 'block' : 'none'; return on; };
