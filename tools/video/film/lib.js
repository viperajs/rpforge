/* Двигателят на филма: време → кадър.
 *
 * ПРАВИЛОТО: всичко на екрана е чиста функция на `t`. Нито CSS анимации, нито
 * transitions, нито requestAnimationFrame, нито Math.random(). seek(t) трябва
 * да дава един и същ кадър независимо дали идваме от t-1/60 или от нулата —
 * render.js прескача кадри при --from/--stills, а рендерът е по-бавен от
 * реалното време, така че всичко "по часовник" би се разминало.
 */
'use strict';

// Размерът на кадъра се задава от страницата (short.html е вертикален), иначе 16:9.
const [W, H] = window.FILM_SIZE || [1920, 1080];

const E = {
  linear: x => x,
  inCubic: x => x * x * x,
  outCubic: x => 1 - Math.pow(1 - x, 3),
  inOutCubic: x => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
  outQuint: x => 1 - Math.pow(1 - x, 5),
  inOutQuint: x => (x < 0.5 ? 16 * x ** 5 : 1 - Math.pow(-2 * x + 2, 5) / 2),
  outExpo: x => (x >= 1 ? 1 : 1 - Math.pow(2, -10 * x)),
  inExpo: x => (x <= 0 ? 0 : Math.pow(2, 10 * x - 10)),
  outBack: x => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); },
  outBackSoft: x => { const c1 = 0.9, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); },
};

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, k) => a + (b - a) * k;
/** Прогрес 0..1 на интервала [s, s+d] с easing. */
const p = (t, s, d, e = E.outCubic) => e(clamp((t - s) / d));
/** Появяване и изчезване в едно: 0 → 1 → 0. */
const inOut = (t, s, e, fin = 0.4, fout = 0.4, ei = E.outCubic, eo = E.inCubic) =>
  p(t, s, fin, ei) * (1 - p(t, e - fout, fout, eo));

/** Детерминиран PRNG (mulberry32). Math.random() е забранен — кадрите трябва да се повтарят. */
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let x = a;
    x = Math.imul(x ^ (x >>> 15), x | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
}

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/** Задава само стойностите, които реално са се сменили — DOM записите са скъпи. */
function css(el, props) {
  const st = el.style;
  for (const k in props) {
    const v = String(props[k]);
    if (st[k] !== v) st[k] = v;
  }
}
function html(el, s) { if (el._html !== s) { el.innerHTML = s; el._html = s; } }
function text(el, s) { if (el._text !== s) { el.textContent = s; el._text = s; } }
function show(el, on) { const d = on ? '' : 'none'; if (el.style.display !== d) el.style.display = d; }

/** Стандартен "поява" стил: избледняване + плъзгане + размазване. */
function rise(el, k, { y = 26, blur = 6, scale = 0 } = {}) {
  css(el, {
    opacity: k,
    transform: `translate3d(0, ${(1 - k) * y}px, 0)` + (scale ? ` scale(${lerp(1 - scale, 1, k)})` : ''),
    filter: k >= 1 ? 'none' : `blur(${(1 - k) * blur}px)`,
  });
}

// ── звукови сигнали ───────────────────────────────────────────────────────────
// Сцените ги записват при дефинирането си; render.js ги изважда и score.js
// синтезира звука точно върху тях.
const CUES = [];
function cue(t, type, opts = {}) { CUES.push({ t: +t.toFixed(4), type, ...opts }); }

// ── сцени ─────────────────────────────────────────────────────────────────────
const SCENES = [];
const ALWAYS = [];
function scene(id, start, end, update) {
  const el = document.getElementById(id);
  if (!el) throw new Error('няма сцена #' + id);
  SCENES.push({ id, el, start, end, update });
}
function always(fn) { ALWAYS.push(fn); }

/** Общ преход на сцена: влиза (мащаб + размазване) и излиза (към камерата). */
function sceneFade(el, t, s, e, { fin = 0.55, fout = 0.5, zin = 0.05, zout = 0.06, blur = 10 } = {}) {
  const a = p(t, s, fin, E.outCubic);
  const b = p(t, e - fout, fout, E.inCubic);
  const sc = lerp(1 - zin, 1, a) * lerp(1, 1 + zout, b);
  css(el, {
    opacity: a * (1 - b),
    transform: `scale(${sc.toFixed(5)})`,
    filter: a >= 1 && b <= 0 ? 'none' : `blur(${((1 - a) + b) * blur}px)`,
  });
}

function seek(t) {
  for (const fn of ALWAYS) fn(t);
  for (const s of SCENES) {
    const on = t >= s.start && t < s.end;
    show(s.el, on);
    if (on) s.update(t);
  }
}

// ── курсор ────────────────────────────────────────────────────────────────────
const CURSOR_SVG = `<svg width="30" height="30" viewBox="0 0 24 24"><path d="M4 2.5l15.5 9.2-6.9 1.4 3.9 7.3-2.9 1.5-3.9-7.3L4.9 19z" fill="#fff" stroke="#0b0b11" stroke-width="1.4" stroke-linejoin="round"/></svg>`;

/**
 * keys: [[t, x, y], …] — позиции в координатите на родителя.
 * clicks: [t, …] — кликове (вълничка + звук).
 */
function Cursor(parent, keys, clicks = []) {
  const el = document.createElement('div');
  el.className = 'cursor';
  el.innerHTML = `<div class="ripple"></div>${CURSOR_SVG}`;
  parent.appendChild(el);
  const ripple = el.firstChild, svg = el.lastChild;
  clicks.forEach(c => cue(c, 'click'));
  return t => {
    const first = keys[0], last = keys[keys.length - 1];
    const vis = p(t, first[0] - 0.35, 0.3) * (1 - p(t, last[0] + 0.4, 0.3));
    let x = first[1], y = first[2];
    for (let i = 0; i < keys.length - 1; i++) {
      const [t0, x0, y0] = keys[i], [t1, x1, y1] = keys[i + 1];
      if (t >= t0 && t <= t1) {
        const k = E.inOutCubic((t - t0) / (t1 - t0));
        // лека дъга — ръката не мести мишката по линийка
        x = lerp(x0, x1, k); y = lerp(y0, y1, k) - Math.sin(k * Math.PI) * Math.min(40, Math.abs(x1 - x0) * 0.08);
      } else if (t > t1) { x = x1; y = y1; }
    }
    let press = 0, rip = -1;
    for (const c of clicks) {
      if (t >= c - 0.08 && t < c + 0.12) press = Math.max(press, 1 - Math.abs(t - c) / 0.12);
      if (t >= c && t < c + 0.55) rip = (t - c) / 0.55;
    }
    css(el, { opacity: vis, transform: `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)` });
    css(svg, { transform: `scale(${1 - press * 0.16})` });
    css(ripple, rip < 0 ? { opacity: 0 } : { opacity: (1 - rip) * 0.7, transform: `translate(-50%,-50%) scale(${0.2 + E.outCubic(rip) * 1.6})` });
  };
}

// ── писане и стрийм ───────────────────────────────────────────────────────────
/** Човешко писане: неравномерен ритъм, по-дълги паузи на интервал/запетая. */
function Typer(str, start, cps, seed, { sound = true } = {}) {
  const r = rng(seed), times = [];
  let acc = start;
  for (let i = 0; i < str.length; i++) {
    const ch = str[i];
    acc += (1 / cps) * (0.5 + r() * 0.95) * (ch === ' ' ? 1.25 : /[,.]/.test(ch) ? 1.8 : 1);
    times.push(acc);
    if (sound && i % 2 === 0) cue(acc, 'key', { v: 0.6 + r() * 0.4 });
  }
  const count = t => {
    let lo = 0, hi = times.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (times[m] <= t) lo = m + 1; else hi = m; }
    return lo;
  };
  return { str, start, end: times[times.length - 1] || start, count };
}

/** LLM стрийм: идва на парчета (токени), не буква по буква. */
function Stream(str, start, dur, seed) {
  const r = rng(seed), cuts = [0];
  let i = 0;
  while (i < str.length) { i = Math.min(str.length, i + 2 + Math.floor(r() * 7)); cuts.push(i); }
  const n = cuts.length - 1;
  return {
    str, start, end: start + dur,
    count: t => cuts[Math.round(clamp((t - start) / dur) * n)],
  };
}

// ── оцветяване на код ─────────────────────────────────────────────────────────
const LUA_KW = new Set('local function end if then else elseif return not and or for in do while nil true false break repeat until'.split(' '));
const LUA_GLB = new Set(['QBCore', 'ESX', 'Config', 'exports', 'source', 'Player', 'xPlayer', 'lib']);

function luaTokens(src) {
  const out = [];
  let i = 0;
  const push = (s, c) => out.push({ s, c });
  while (i < src.length) {
    const ch = src[i];
    if (src.startsWith('--', i)) { let j = src.indexOf('\n', i); if (j < 0) j = src.length; push(src.slice(i, j), 'com'); i = j; continue; }
    if (ch === '"' || ch === "'") {
      let j = i + 1;
      while (j < src.length && src[j] !== ch && src[j] !== '\n') { if (src[j] === '\\') j++; j++; }
      j++; push(src.slice(i, j), 'str'); i = j; continue;
    }
    if (/[0-9]/.test(ch)) { let j = i; while (j < src.length && /[0-9.]/.test(src[j])) j++; push(src.slice(i, j), 'num'); i = j; continue; }
    if (/[A-Za-z_]/.test(ch)) {
      let j = i; while (j < src.length && /[A-Za-z0-9_]/.test(src[j])) j++;
      const w = src.slice(i, j);
      const c = LUA_KW.has(w) ? 'kw' : LUA_GLB.has(w) ? 'glb' : src[j] === '(' ? 'fn' : 'id';
      push(w, c); i = j; continue;
    }
    if (ch === ' ' || ch === '\n') { let j = i; while (j < src.length && (src[j] === ' ' || src[j] === '\n')) j++; push(src.slice(i, j), 'ws'); i = j; continue; }
    push(ch, 'pun'); i++;
  }
  return out;
}

function markupTokens(src) {
  const out = [];
  const re = /(<\/?[a-zA-Z0-9-]+)|(\s[a-zA-Z-]+=)|("[^"\n]*")|(\/\/[^\n]*|\/\*.*?\*\/)|([{}();:])|([^<"{}();:\s/]+|\s+|\/)/g;
  let m;
  while ((m = re.exec(src))) {
    if (m[1]) out.push({ s: m[1], c: 'kw' });
    else if (m[2]) out.push({ s: m[2], c: 'fn' });
    else if (m[3]) out.push({ s: m[3], c: 'str' });
    else if (m[4]) out.push({ s: m[4], c: 'com' });
    else if (m[5]) out.push({ s: m[5], c: 'pun' });
    else out.push({ s: m[6], c: /^\s+$/.test(m[6]) ? 'ws' : 'id' });
  }
  return out;
}

/** Първите n знака от токените като HTML; остатъкът (ако ghost) е невидим, но държи мястото. */
function revealHTML(tokens, n, ghost = false, caret = true) {
  let out = '', k = 0, cut = false;
  for (const tk of tokens) {
    const len = tk.s.length;
    if (!cut && k + len <= n) {
      out += tk.c === 'ws' || tk.c === 'id' ? esc(tk.s) : `<span class="${tk.c}">${esc(tk.s)}</span>`;
    } else if (!cut) {
      const a = tk.s.slice(0, Math.max(0, n - k)), b = tk.s.slice(Math.max(0, n - k));
      if (a) out += tk.c === 'ws' || tk.c === 'id' ? esc(a) : `<span class="${tk.c}">${esc(a)}</span>`;
      if (caret) out += '<i class="caret"></i>';
      cut = true;
      if (!ghost) break;
      out += `<span class="ghost">${esc(b)}`;
    } else {
      out += esc(tk.s);
    }
    k += len;
  }
  if (cut && ghost) out += '</span>';
  return out;
}

function lineCount(s, n) { let c = 1; for (let i = 0; i < n && i < s.length; i++) if (s[i] === '\n') c++; return c; }

/**
 * Прозорец с код: номера на редове, стрийм с каретка и плавно превъртане, което
 * държи каретката видима. `lines` = колко реда побира.
 */
function CodePane(el, { lineH = 27, lines = 16 } = {}) {
  el.innerHTML = '<div class="gutter"></div><pre class="code"></pre>';
  const gut = el.firstChild, pre = el.lastChild;
  return (src, tokens, n, { caret = true } = {}) => {
    n = Math.min(n, src.length);
    html(pre, revealHTML(tokens, n, false, caret));
    const ln = lineCount(src, n);
    let g = ''; for (let i = 1; i <= ln; i++) g += i + '\n';
    text(gut, g);
    // плавно: дробна позиция в реда
    const lineStart = src.lastIndexOf('\n', n - 1) + 1;
    let lineEnd = src.indexOf('\n', lineStart); if (lineEnd < 0) lineEnd = src.length;
    const frac = lineEnd > lineStart ? (n - lineStart) / (lineEnd - lineStart) : 1;
    const pos = ln - 1 + frac;
    const off = Math.max(0, pos - (lines - 2)) * lineH;
    css(pre, { transform: `translate3d(0, ${-off.toFixed(1)}px, 0)` });
    css(gut, { transform: `translate3d(0, ${-off.toFixed(1)}px, 0)` });
  };
}

/** Брояч, който "превърта" числото. */
function countTo(a, b, k) { return Math.round(lerp(a, b, k)); }

/** Разбъркани букви, които се подреждат отляво надясно (за морфинга в конвертора). */
const GLYPHS = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_:.()[]{}=';
function scramble(from, to, k, seed) {
  const len = Math.max(from.length, to.length);
  let out = '';
  for (let i = 0; i < len; i++) {
    const edge = i / len;
    const settle = clamp((k * 1.35 - edge * 0.35 - 0) / 1);
    if (settle >= edge + 0.25 || k >= 1) out += to[i] || '';
    else if (settle > edge * 0.5) {
      const h = Math.floor(((Math.sin((i + 1) * 12.9898 + seed * 78.233 + Math.floor(k * 30) * 3.1) * 43758.5453) % 1 + 1) % 1 * GLYPHS.length);
      out += (to[i] || from[i]) === ' ' ? ' ' : GLYPHS[h];
    } else out += from[i] || '';
  }
  return out.replace(/\s+$/, '');
}

window.FILM = { W, H, fps: 60, duration: 0, cues: CUES };
window.seek = seek;
