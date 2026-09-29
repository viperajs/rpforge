#!/usr/bin/env node
/**
 * Саундтракът, синтезиран от нулата: музикална подложка + звукови ефекти точно
 * върху сигналите (cue), които сцените записват в film.html.
 *
 *   node film/score.js cues.json out.wav [от_сек] [до_сек]
 *
 * ЗАЩО СИНТЕЗ: в тази среда няма модел за музика (Higgsfield прави само реч —
 * виж promo/HOW-TO-ADD-SOUND.md), а чужда музика носи Content ID риск. Това е
 * наше, детерминирано и синхронизирано до семпъл с картината.
 *
 * 120 BPM (такт = 2 s) — разрезите между сцените падат на удар. Ла минор,
 * Am–F–C–G. Изходът е 32-bit float WAV; render.js го нормализира до -14 LUFS.
 */
'use strict';
const fs = require('fs');

const SR = 48000;
const [cuesPath, outPath, fromArg = '0', toArg] = process.argv.slice(2);
if (!cuesPath || !outPath) { console.error('употреба: score.js cues.json out.wav [от] [до]'); process.exit(1); }
const { duration, cues, music } = JSON.parse(fs.readFileSync(cuesPath, 'utf8'));
// Музикалната структура идва от филма (FILM.music). Без нея — тази на дългия филм.
const MUSIC = Object.assign({
  start: 1.0,            // кога влиза подложката (обикновено с първия удар)
  drumsFrom: 10, drumsTo: 93.5,
  full: [[22, 46], [54, 76], [86, 93.5]],   // пълни барабани + арпеджио
  light: [[10, 22], [46, 54], [76, 86]],    // по-леко
  gaps: [[93.5, 94.3]],  // тишина за засилването преди финалния удар
  arpFrom: 12,           // в леките секции арпеджиото влиза оттук нататък
  fills: true,           // пълнеж на барабаните преди всяка пълна секция
  transpose: 0,          // полутонове спрямо ла минор — различните клипове звучат различно
  prog: [0, 1, 2, 3],    // редът на акордите Am F C G
  fadeOut: 1.4,          // секунди затихване в края (4-секундният клип иска по-малко)
}, music || {});
const N = Math.ceil(duration * SR) + SR;
const BEAT = 0.5, BAR = 2;

// шини: музика, ефекти, реверб
const mus = [new Float32Array(N), new Float32Array(N)];
const sfx = [new Float32Array(N), new Float32Array(N)];
const rev = [new Float32Array(N), new Float32Array(N)];
const duck = new Float32Array(N).fill(1); // "помпане" от бас барабана

function rnd(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let x = a; x = Math.imul(x ^ (x >>> 15), x | 1); x ^= x + Math.imul(x ^ (x >>> 7), x | 61); return ((x ^ (x >>> 14)) >>> 0) / 4294967296; }; }
const noise = (() => { const r = rnd(99); return () => r() * 2 - 1; })();
const mtof = m => 440 * Math.pow(2, (m - 69) / 12);
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

/** RBJ biquad; коефициентите могат да се сменят в движение (за swell/whoosh). */
class Biquad {
  constructor(type, f, q = 0.707) { this.type = type; this.x1 = this.x2 = this.y1 = this.y2 = 0; this.set(f, q); }
  set(f, q = this.q) {
    this.q = q; f = clamp(f, 10, SR * 0.45);
    const w = 2 * Math.PI * f / SR, c = Math.cos(w), s = Math.sin(w), al = s / (2 * q);
    let b0, b1, b2; const a0 = 1 + al, a1 = -2 * c, a2 = 1 - al;
    if (this.type === 'lp') { b0 = (1 - c) / 2; b1 = 1 - c; b2 = (1 - c) / 2; }
    else if (this.type === 'hp') { b0 = (1 + c) / 2; b1 = -(1 + c); b2 = (1 + c) / 2; }
    else { b0 = al; b1 = 0; b2 = -al; } // bp
    this.b0 = b0 / a0; this.b1 = b1 / a0; this.b2 = b2 / a0; this.a1 = a1 / a0; this.a2 = a2 / a0;
  }
  run(x) {
    const y = this.b0 * x + this.b1 * this.x1 + this.b2 * this.x2 - this.a1 * this.y1 - this.a2 * this.y2;
    this.x2 = this.x1; this.x1 = x; this.y2 = this.y1; this.y1 = y; return y;
  }
}

function blep(t, dt) {
  if (t < dt) { t /= dt; return t + t - t * t - 1; }
  if (t > 1 - dt) { t = (t - 1) / dt; return t * t + t + t + 1; }
  return 0;
}
/** Трион без алиасинг (polyBLEP). */
function Saw(f, ph = 0) { let p = ph; const dt = f / SR; return () => { p += dt; if (p >= 1) p -= 1; return 2 * p - 1 - blep(p, dt); }; }

/** Добавя моно сигнал в шина с панорама и изпращане към реверба. */
function put(bus, i0, sig, gain, pan = 0, send = 0) {
  const gl = gain * Math.cos((pan + 1) * Math.PI / 4), gr = gain * Math.sin((pan + 1) * Math.PI / 4);
  for (let k = 0; k < sig.length; k++) {
    const i = i0 + k; if (i < 0 || i >= N) continue;
    const v = sig[k];
    bus[0][i] += v * gl; bus[1][i] += v * gr;
    if (send) { rev[0][i] += v * gl * send; rev[1][i] += v * gr * send; }
  }
}
const at = t => Math.round(t * SR);
const len = s => Math.round(s * SR);

// ══════════════════════════════════════════════════════════════════════════
// МУЗИКА
// ══════════════════════════════════════════════════════════════════════════
const CHORDS = [ // Am F C G — тризвучие + бас
  { pad: [57, 60, 64], bass: 33 },
  { pad: [53, 57, 60], bass: 29 },
  { pad: [55, 60, 64], bass: 36 },
  { pad: [55, 59, 62], bass: 31 },
];
const KEYED = CHORDS.map(c => ({ pad: c.pad.map(m => m + MUSIC.transpose), bass: c.bass + MUSIC.transpose }));
const chordAt = t => KEYED[MUSIC.prog[Math.floor(t / BAR) % MUSIC.prog.length]];

// кога какво свири
const FULL = MUSIC.full;
const LIGHT = MUSIC.light;
const inAny = (t, rs) => rs.some(([a, b]) => t >= a && t < b);
const MUSIC_END = duration - 0.2;
// тишина за "засилването" преди финалния удар — музиката се връща с него
const GAPS = MUSIC.gaps;

function pad() {
  // всеки такт — един акорд, с дълга атака и отзвук, които се застъпват
  for (let bar = 0; bar * BAR < MUSIC_END; bar++) {
    const t0 = bar * BAR;
    let start = Math.max(t0, MUSIC.start), end = t0 + BAR;
    for (const [a, b] of GAPS) if (start < b && end > a) { if (start >= a) start = b; else end = a; }
    const dur = end - start;
    if (dur <= 0) continue;
    const ch = chordAt(t0), L = len(dur + 1.6);
    const lvl = t0 < MUSIC.drumsFrom ? 0.75 : inAny(t0, FULL) ? 0.9 : 1;
    ch.pad.forEach((m, vi) => {
      [-1, 1].forEach((side, si) => {
        const o1 = Saw(mtof(m) * Math.pow(2, side * 7 / 1200), vi * 0.13 + si * 0.37);
        const o2 = Saw(mtof(m - 12) * Math.pow(2, -side * 4 / 1200), vi * 0.29);
        const lp = new Biquad('lp', 900, 0.8);
        const sig = new Float32Array(L);
        for (let k = 0; k < L; k++) {
          const tt = k / SR;
          if (k % 64 === 0) lp.set(700 + 500 * Math.sin((start + tt) * 0.9 + vi) + (t0 >= MUSIC.drumsFrom ? 350 : 0));
          const env = Math.min(1, tt / 0.45) * (tt > dur ? Math.exp(-(tt - dur) * 3.2) : 1);
          sig[k] = lp.run(o1() * 0.6 + o2() * 0.4) * env;
        }
        put(mus, at(start), sig, 0.05 * lvl, side * 0.55, 0.45);
      });
    });
  }
}

function bass() {
  // осмини на основния тон; извън барабаните — дълги ноти
  for (let t = MUSIC.start; t < MUSIC_END; t += BEAT / 2) {
    if (inAny(t, GAPS) || GAPS.some(([, b]) => t >= b - 0.3 && t < b + 1)) continue;
    const drums = inAny(t, FULL) || inAny(t, LIGHT);
    const onBeat = Math.abs(t / BEAT - Math.round(t / BEAT)) < 1e-6;
    if (!drums && !(onBeat && Math.abs(t / BAR - Math.round(t / BAR)) < 1e-6)) continue;
    const ch = chordAt(t), f = mtof(ch.bass + 12);
    const dur = drums ? BEAT / 2 * 0.92 : BAR;
    const L = len(dur + 0.08), sig = new Float32Array(L);
    const o = Saw(f), lp = new Biquad('lp', drums ? 520 : 300, 1.1);
    let ph = 0;
    for (let k = 0; k < L; k++) {
      const tt = k / SR; ph += f / SR;
      const env = Math.min(1, tt / 0.008) * (tt > dur ? Math.exp(-(tt - dur) * 60) : drums ? Math.exp(-tt * 3) : 1 - tt / (dur + 0.1));
      sig[k] = (Math.sin(2 * Math.PI * ph) * 0.8 + lp.run(o()) * 0.5) * env;
    }
    const lvl = t < MUSIC.drumsFrom ? 0.55 : inAny(t, FULL) ? 1 : 0.8;
    put(mus, at(t), sig, 0.16 * lvl, 0, 0);
  }
}

function kick(t, gain) {
  const L = len(0.42), sig = new Float32Array(L);
  let ph = 0;
  for (let k = 0; k < L; k++) {
    const tt = k / SR, f = 44 + 110 * Math.exp(-tt * 38);
    ph += f / SR;
    sig[k] = Math.sin(2 * Math.PI * ph) * Math.exp(-tt * 7) + (tt < 0.004 ? noise() * 0.4 * (1 - tt / 0.004) : 0);
  }
  put(mus, at(t), sig, gain, 0, 0);
  // странична верига: подложката и басът се свиват под барабана
  for (let k = 0; k < len(0.3); k++) { const i = at(t) + k; if (i < N) duck[i] = Math.min(duck[i], 1 - 0.55 * Math.exp(-(k / SR) * 12)); }
}
function clap(t, gain) {
  const L = len(0.3), sig = new Float32Array(L), bp = new Biquad('bp', 1500, 0.9);
  for (let k = 0; k < L; k++) {
    const tt = k / SR;
    const env = [0, 0.011, 0.022].reduce((a, o) => a + (tt >= o ? Math.exp(-(tt - o) * (o === 0.022 ? 22 : 90)) : 0), 0);
    sig[k] = bp.run(noise()) * env;
  }
  put(mus, at(t), sig, gain, 0.05, 0.35);
}
function hat(t, gain, open = false) {
  const L = len(open ? 0.18 : 0.06), sig = new Float32Array(L), hp = new Biquad('hp', 7500, 0.7);
  for (let k = 0; k < L; k++) sig[k] = hp.run(noise()) * Math.exp(-(k / SR) * (open ? 18 : 70));
  put(mus, at(t), sig, gain, 0.25, 0.05);
}
function drums() {
  for (let t = MUSIC.drumsFrom; t < MUSIC.drumsTo - 1e-6; t += BEAT / 2) {
    const full = inAny(t, FULL), light = inAny(t, LIGHT);
    if (!full && !light) continue;
    const beat = Math.round(t / BEAT), eighth = Math.abs(t / BEAT - beat) > 1e-6;
    if (!eighth) {
      if (full || beat % 2 === 0) kick(t, full ? 0.42 : 0.36);
      if (full && beat % 2 === 1) clap(t, 0.2);
      if (!full && beat % 2 === 1) hat(t, 0.05, true);
    } else hat(t, full ? 0.07 : 0.05);
  }
  // пълнеж на барабаните преди всеки вход в "пълна" секция
  if (MUSIC.fills) for (const [a] of FULL) for (let k = 0; k < 4; k++) clap(a - 0.5 + k * 0.125, 0.06 + k * 0.03);
}

function arp() {
  // шестнайсетини от акорда, октава нагоре, с пинг-понг ехо
  const dl = [new Float32Array(N), new Float32Array(N)];
  const pat = [0, 1, 2, 3, 2, 1, 0, 2];
  for (let t = MUSIC.drumsFrom; t < MUSIC.drumsTo - 1e-6; t += BEAT / 4) {
    if (!inAny(t, FULL) && !(inAny(t, LIGHT) && t >= MUSIC.arpFrom)) continue;
    const i = Math.round(t / (BEAT / 4)), ch = chordAt(t);
    const notes = [...ch.pad.map(m => m + 12), ch.pad[0] + 24];
    const f = mtof(notes[pat[i % 8]]);
    const L = len(0.22), sig = new Float32Array(L), lp = new Biquad('lp', 2600, 1.2);
    let ph = 0;
    for (let k = 0; k < L; k++) {
      const tt = k / SR; ph += f / SR;
      const tri = 1 - 4 * Math.abs((ph % 1) - 0.5);
      sig[k] = lp.run(tri * 0.8 + (2 * (ph % 1) - 1) * 0.2) * Math.exp(-tt * 16) * Math.min(1, tt / 0.002);
    }
    const g = inAny(t, FULL) ? 0.05 : 0.035;
    put([dl[0], dl[1]], at(t), sig, g, (i % 2 ? 0.3 : -0.3), 0.35);
  }
  const D = len(0.375);
  for (let i = 0; i < N; i++) {
    const a = dl[0][i], b = dl[1][i];
    mus[0][i] += a; mus[1][i] += b;
    if (i + D < N) { dl[1][i + D] += a * 0.38; dl[0][i + D] += b * 0.38; }
  }
}

// ══════════════════════════════════════════════════════════════════════════
// ЗВУКОВИ ЕФЕКТИ
// ══════════════════════════════════════════════════════════════════════════
function tone(f0, f1, dur, decay, { type = 'sine', attack = 0.003 } = {}) {
  const L = len(dur), sig = new Float32Array(L); let ph = 0;
  for (let k = 0; k < L; k++) {
    const tt = k / SR, f = f0 + (f1 - f0) * Math.min(1, tt / dur);
    ph += f / SR;
    const w = type === 'tri' ? 1 - 4 * Math.abs((ph % 1) - 0.5) : Math.sin(2 * Math.PI * ph);
    sig[k] = w * Math.exp(-tt * decay) * Math.min(1, tt / attack);
  }
  return sig;
}
function noiseBurst(dur, decay, filt) {
  const L = len(dur), sig = new Float32Array(L);
  for (let k = 0; k < L; k++) sig[k] = filt.run(noise()) * Math.exp(-(k / SR) * decay);
  return sig;
}

const SFX = {
  key(c) { put(sfx, at(c.t), noiseBurst(0.03, 180, new Biquad('bp', 3200 + (c.v || 1) * 1200, 1.4)), 0.07 * (c.v || 1), 0.1); },
  click(c) {
    put(sfx, at(c.t), noiseBurst(0.02, 260, new Biquad('bp', 2400, 1.1)), 0.34, 0.05);
    put(sfx, at(c.t + 0.045), noiseBurst(0.02, 300, new Biquad('bp', 2000, 1.1)), 0.18, 0.05);
  },
  pop(c) { put(sfx, at(c.t), tone(620, 1180, 0.11, 34), 0.16 * (c.v || 1), 0, 0.25); },
  tick(c) { put(sfx, at(c.t), tone(1750, 1650, 0.05, 90), 0.08 * (c.v || 1), 0.15, 0.2); },
  check(c) {
    put(sfx, at(c.t), tone(880, 880, 0.14, 26, { type: 'tri' }), 0.14, -0.1, 0.3);
    put(sfx, at(c.t + 0.07), tone(1318.5, 1318.5, 0.22, 18, { type: 'tri' }), 0.13, 0.1, 0.3);
  },
  success(c) {
    [880, 1108.7, 1318.5, 1760].forEach((f, i) => put(sfx, at(c.t + i * 0.06), tone(f, f, 0.6, 7, { type: 'tri' }), 0.09 * (c.v || 1), (i - 1.5) * 0.25, 0.5));
  },
  coin(c) {
    put(sfx, at(c.t), tone(1975.5, 1975.5, 0.12, 30), 0.09, 0.2, 0.3);
    put(sfx, at(c.t + 0.08), tone(2637, 2637, 0.5, 9), 0.08, 0.2, 0.4);
  },
  stamp(c) {
    put(sfx, at(c.t), tone(160, 50, 0.35, 12), 0.32, 0, 0.2);
    put(sfx, at(c.t), noiseBurst(0.25, 22, new Biquad('lp', 1800, 0.8)), 0.3, 0, 0.35);
  },
  whoosh(c) {
    const d = c.d || 0.5, L = len(d + 0.3), sig = new Float32Array(L), bp = new Biquad('bp', 400, 1.6);
    for (let k = 0; k < L; k++) {
      const tt = k / SR, u = tt / d;
      if (k % 32 === 0) bp.set(300 + 5000 * Math.pow(Math.min(u, 1), 2) * (u > 1 ? Math.exp(-(tt - d) * 8) : 1) + 200);
      const env = u < 1 ? Math.pow(u, 2.2) : Math.exp(-(tt - d) * 14);
      sig[k] = bp.run(noise()) * env;
    }
    const s = at(c.t - d * 0.72);
    put(sfx, s, sig, 0.3 * (c.v || 1), -0.35, 0.3);
    put(sfx, s + 90, sig, 0.3 * (c.v || 1), 0.35, 0.3);
  },
  hit(c) {
    kick(c.t, 0.55);
    put(sfx, at(c.t), noiseBurst(0.25, 18, new Biquad('bp', 1100, 0.7)), 0.25, 0, 0.5);
    put(sfx, at(c.t), tone(110, 55, 0.6, 5), 0.25, 0, 0.3);
  },
  impact(c) {
    put(sfx, at(c.t), tone(95, 28, 2.4, 1.7), 0.5, 0, 0.3);
    put(sfx, at(c.t), noiseBurst(1.6, 3.8, new Biquad('lp', 2600, 0.7)), 0.22, 0, 0.7);
    put(sfx, at(c.t), noiseBurst(0.08, 50, new Biquad('hp', 3000, 0.7)), 0.3, 0, 0.3);
    // металният звън на наковалнята
    [523.3, 1244.5, 2093, 3322].forEach((f, i) => put(sfx, at(c.t), tone(f, f * 0.998, 2.2, 2.2 + i * 0.9, { type: 'sine' }), [0.12, 0.08, 0.06, 0.035][i], (i % 2 ? 0.3 : -0.3), 0.6));
  },
  riser(c) {
    const d = c.d, L = len(d), sig = new Float32Array(L), bp = new Biquad('bp', 300, 2);
    let ph = 0;
    for (let k = 0; k < L; k++) {
      const tt = k / SR, u = tt / d;
      if (k % 32 === 0) bp.set(250 + 6000 * u * u);
      ph += (180 + 700 * u * u) / SR;
      sig[k] = (bp.run(noise()) * 0.8 + Math.sin(2 * Math.PI * ph) * 0.25) * Math.pow(u, 2.5);
    }
    put(sfx, at(c.t), sig, 0.4, 0, 0.4);
  },
};

// ══════════════════════════════════════════════════════════════════════════
// РЕВЕРБ (Freeverb) и смесване
// ══════════════════════════════════════════════════════════════════════════
function freeverb(inL, inR) {
  const sc = SR / 44100, COMB = [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617], AP = [556, 441, 341, 225];
  const fb = 0.86, damp = 0.25;
  const out = [new Float32Array(N), new Float32Array(N)];
  [inL, inR].forEach((inp, ch) => {
    const spread = ch ? 23 : 0;
    const combs = COMB.map(d => ({ b: new Float32Array(Math.round((d + spread) * sc)), i: 0, f: 0 }));
    const aps = AP.map(d => ({ b: new Float32Array(Math.round((d + spread) * sc)), i: 0 }));
    const o = out[ch];
    for (let n = 0; n < N; n++) {
      const x = inp[n] * 0.015;
      let y = 0;
      for (const c of combs) {
        const v = c.b[c.i]; c.f = v * (1 - damp) + c.f * damp;
        c.b[c.i] = x + c.f * fb; if (++c.i >= c.b.length) c.i = 0; y += v;
      }
      for (const a of aps) {
        const v = a.b[a.i]; a.b[a.i] = y + v * 0.5; y = v - y; if (++a.i >= a.b.length) a.i = 0;
      }
      o[n] = y;
    }
  });
  return out;
}

pad(); bass(); drums(); arp();
for (const c of cues) { const fn = SFX[c.type]; if (fn) fn(c); }

const wet = freeverb(rev[0], rev[1]);
const from = Math.max(0, Math.round(+fromArg * SR));
const to = Math.min(Math.round((toArg ? +toArg : duration) * SR), N);
const M = to - from;
const outL = new Float32Array(M), outR = new Float32Array(M);
let peak = 0;
for (let k = 0; k < M; k++) {
  const i = from + k, t = i / SR;
  const fadeIn = clamp(t / 0.05, 0, 1), fadeOut = clamp((duration - t) / MUSIC.fadeOut, 0, 1);
  const d = duck[i];
  let l = mus[0][i] * d + sfx[0][i] + wet[0][i] * 1.1;
  let r = mus[1][i] * d + sfx[1][i] + wet[1][i] * 1.1;
  l = Math.tanh(l * 1.1) * fadeIn * fadeOut; r = Math.tanh(r * 1.1) * fadeIn * fadeOut;
  outL[k] = l; outR[k] = r;
  peak = Math.max(peak, Math.abs(l), Math.abs(r));
}
const g = peak > 0 ? 0.89 / peak : 1;

// 32-bit float WAV, стерео
const buf = Buffer.alloc(44 + M * 8);
buf.write('RIFF', 0); buf.writeUInt32LE(36 + M * 8, 4); buf.write('WAVE', 8);
buf.write('fmt ', 12); buf.writeUInt32LE(16, 16); buf.writeUInt16LE(3, 20); buf.writeUInt16LE(2, 22);
buf.writeUInt32LE(SR, 24); buf.writeUInt32LE(SR * 8, 28); buf.writeUInt16LE(8, 32); buf.writeUInt16LE(32, 34);
buf.write('data', 36); buf.writeUInt32LE(M * 8, 40);
for (let k = 0; k < M; k++) { buf.writeFloatLE(outL[k] * g, 44 + k * 8); buf.writeFloatLE(outR[k] * g, 48 + k * 8); }
fs.writeFileSync(outPath, buf);
console.log(`звук: ${outPath}  ${(M / SR).toFixed(1)}s  ${cues.length} сигнала`);
