// Synthesises the whole soundtrack: a 120 BPM track in A minor plus every
// sound effect, placed from src/timeline.json, the same beat grid the scenes
// use. No samples and no library music, so there is nothing to clear for
// copyright. Deterministic: the same file comes out on every run.
//
//   node scripts/soundtrack.mjs  →  public/soundtrack.wav (48 kHz stereo,
//   loudness-normalised to -14 LUFS, true peak -1.5 dBTP, via ffmpeg)

import {execFileSync, spawnSync} from 'node:child_process';
import {readFileSync, unlinkSync, writeFileSync} from 'node:fs';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const T = JSON.parse(readFileSync(join(here, '..', 'src', 'timeline.json'), 'utf8'));
const E = T.events;
const M = T.music;

const SR = 48000;
const SPB = 60 / T.bpm;
const N = Math.round(T.beats * SPB * SR);
const at = (beat) => beat * SPB;
const PI2 = Math.PI * 2;
const {exp, sin, tanh, min} = Math;

// ── deterministic noise ────────────────────────────────────────────────────
let seed = 0x2f6b1c3d;
const rnd = () => {
  seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5;
  return ((seed >>> 0) / 4294967296) * 2 - 1;
};

// ── building blocks ────────────────────────────────────────────────────────
class Biquad {
  constructor(type, f, q) { this.x1 = this.x2 = this.y1 = this.y2 = 0; this.set(type, f, q); }
  set(type, f, q) {
    const w = (PI2 * min(f, SR * 0.45)) / SR, c = Math.cos(w), a = sin(w) / (2 * q);
    let b0, b1, b2;
    if (type === 'lp') { b0 = (1 - c) / 2; b1 = 1 - c; b2 = b0; }
    else if (type === 'hp') { b0 = (1 + c) / 2; b1 = -(1 + c); b2 = b0; }
    else { b0 = a; b1 = 0; b2 = -a; } // band-pass, constant 0 dB peak
    const a0 = 1 + a;
    this.b0 = b0 / a0; this.b1 = b1 / a0; this.b2 = b2 / a0; this.a1 = (-2 * c) / a0; this.a2 = (1 - a) / a0;
  }
  run(x) {
    const y = this.b0 * x + this.b1 * this.x1 + this.b2 * this.x2 - this.a1 * this.y1 - this.a2 * this.y2;
    this.x2 = this.x1; this.x1 = x; this.y2 = this.y1; this.y1 = y;
    return y;
  }
}

// Band-limited saw (polyBLEP), phase in [0, 1).
const blep = (p, dt) => {
  if (p < dt) { p /= dt; return p + p - p * p - 1; }
  if (p > 1 - dt) { p = (p - 1) / dt; return p * p + p + p + 1; }
  return 0;
};
const sawAt = (p, dt) => 2 * p - 1 - blep(p, dt);

const buf = (sec) => new Float32Array(Math.round(sec * SR));
/** Short fade on a voice's last samples so nothing ends with a click. */
const tidy = (out, fadeSec = 0.012) => {
  const n = Math.min(out.length, Math.round(fadeSec * SR));
  for (let i = 0; i < n; i++) out[out.length - 1 - i] *= i / n;
  return out;
};

// ── buses ──────────────────────────────────────────────────────────────────
const stereo = () => ({L: new Float32Array(N), R: new Float32Array(N)});
const BUS = {drums: stereo(), bass: stereo(), music: stereo(), sfx: stereo(), verb: stereo(), delay: stereo()};

function place(bus, t, mono, {gain = 1, pan = 0, verb = 0, delay = 0} = {}) {
  const s0 = Math.round(t * SR);
  const gl = gain * Math.cos(((pan + 1) * Math.PI) / 4) * Math.SQRT2;
  const gr = gain * sin(((pan + 1) * Math.PI) / 4) * Math.SQRT2;
  for (let i = 0; i < mono.length; i++) {
    const j = s0 + i;
    if (j < 0) continue;
    if (j >= N) break;
    const l = mono[i] * gl, r = mono[i] * gr;
    bus.L[j] += l; bus.R[j] += r;
    if (verb) { BUS.verb.L[j] += l * verb; BUS.verb.R[j] += r * verb; }
    if (delay) { BUS.delay.L[j] += l * delay; BUS.delay.R[j] += r * delay; }
  }
}

// ── drum voices ────────────────────────────────────────────────────────────
// Short sub tail plus a 160 Hz "knock", so the kick still reads on phone
// speakers that cannot reproduce anything near 50 Hz.
function kick() {
  const out = buf(0.4), hp = new Biquad('hp', 1800, 0.7);
  let ph = 0, pk = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    ph += (PI2 * (52 + 140 * exp(-t * 32) + 60 * exp(-t * 150))) / SR;
    pk += (PI2 * 165) / SR;
    const body = sin(ph) * (t < 0.0015 ? t / 0.0015 : 1) * exp(-t / 0.2);
    const knock = sin(pk) * exp(-t / 0.035) * 0.35;
    const click = hp.run(rnd()) * exp(-t / 0.003) * 0.7;
    out[i] = tanh(1.8 * (body + knock + click)) * 0.85;
  }
  return tidy(out, 0.04);
}

function clap() {
  const out = buf(0.4), bp = new Biquad('bp', 1350, 0.9), hp = new Biquad('hp', 650, 0.7);
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    let burst = 0;
    for (const o of [0, 0.011, 0.023]) if (t >= o) burst = Math.max(burst, exp(-(t - o) / 0.0055));
    const tail = t >= 0.023 ? exp(-(t - 0.023) / 0.12) : 0;
    out[i] = hp.run(bp.run(rnd())) * Math.max(burst * 0.95, tail * 0.55) * 2.2;
  }
  return tidy(out);
}

function hat(decay) {
  const out = buf(decay * 6), hp = new Biquad('hp', 7200, 0.8), bp = new Biquad('bp', 10500, 1.4);
  for (let i = 0; i < out.length; i++) {
    const n = rnd();
    out[i] = (hp.run(n) * 0.55 + bp.run(n) * 0.9) * exp(-(i / SR) / decay);
  }
  return tidy(out);
}

// ── tonal voices ───────────────────────────────────────────────────────────
function bassNote(f, dur) {
  const out = buf(dur + 0.04), lp = new Biquad('lp', 800, 1);
  let p1 = 0, p2 = 0, ps = 0;
  const d1 = f / SR, d2 = (f * 1.006) / SR;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    p1 = (p1 + d1) % 1; p2 = (p2 + d2) % 1; ps += (PI2 * f * 0.5) / SR;
    if (i % 32 === 0) lp.set('lp', 280 + 1700 * exp(-t / 0.07), 1.2);
    const saw = lp.run((sawAt(p1, d1) + sawAt(p2, d2)) * 0.5);
    const env = (t < 0.004 ? t / 0.004 : 1) * (t < dur ? 0.78 + 0.22 * exp(-t / 0.08) : 0.78 * exp(-(t - dur) / 0.01));
    // Mostly harmonics (audible on small speakers), a little sub underneath.
    out[i] = tanh(1.7 * (saw * 1.0 + 0.4 * sin(ps))) * env;
  }
  return tidy(out);
}

function pluck(f, decay = 0.12) {
  const out = buf(0.4), lp = new Biquad('lp', 3000, 0.9);
  let p = 0;
  const dt = f / SR;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    p = (p + dt) % 1;
    if (i % 32 === 0) lp.set('lp', 350 + 5200 * exp(-t / 0.035), 0.9);
    out[i] = lp.run(sawAt(p, dt)) * (t < 0.002 ? t / 0.002 : 1) * exp(-t / decay);
  }
  return tidy(out);
}

// Pad note: three detuned saws, one per pan position, through a low-pass whose
// cutoff follows the arrangement (closed in the intro and breakdown).
function padCutoff(t) {
  const b = t / SPB;
  if (b < 4) return 380 * Math.pow(4.2, b / 4);           // intro opens up into the drop
  if (b < 24) return 1700;
  if (b < 28) return 650 * Math.pow(3.4, (b - 24) / 4);   // breakdown, opening into the second drop
  if (b < 36) return 1900;
  return 2300;
}
function padVoices(f, start, dur, level) {
  for (const [cents, pan] of [[-9, -0.65], [0, 0], [9, 0.65]]) {
    const len = dur + 0.6;
    const out = buf(len), lp = new Biquad('lp', 1000, 0.7);
    const ff = f * Math.pow(2, cents / 1200), dt = ff / SR;
    let p = (cents + 9) / 37; // fixed, different start phases
    for (let i = 0; i < out.length; i++) {
      const t = i / SR;
      p = (p + dt) % 1;
      if (i % 64 === 0) lp.set('lp', padCutoff(start + t), 0.7);
      const env = (t < 0.07 ? t / 0.07 : 1) * (t < dur ? 1 : exp(-(t - dur) / 0.22));
      out[i] = lp.run(sawAt(p, dt)) * env;
    }
    place(BUS.music, start, tidy(out, 0.05), {gain: level, pan, verb: 0.35});
  }
}

// ── sound effects ──────────────────────────────────────────────────────────
function riser(d) {
  const out = buf(d), bp = new Biquad('bp', 300, 1.6);
  let ph = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR, p = t / d;
    if (i % 32 === 0) bp.set('bp', 300 * Math.pow(28, p), 1.4);
    ph += (PI2 * 220 * Math.pow(4, p)) / SR;
    out[i] = (bp.run(rnd()) * 1.3 + 0.22 * sin(ph)) * Math.pow(p, 1.6);
  }
  return out;
}

function impact(big) {
  const out = buf(big ? 2.6 : 1.5), lp = new Biquad('lp', 900, 0.7), hp = new Biquad('hp', 5200, 0.7);
  let ph = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    ph += (PI2 * (31 + 75 * exp(-t * 9))) / SR;
    const boom = sin(ph) * exp(-t / (big ? 0.75 : 0.42));
    const thud = lp.run(rnd()) * exp(-t / 0.06) * 0.9;
    const crash = hp.run(rnd()) * exp(-t / (big ? 1.0 : 0.45)) * 0.32;
    out[i] = tanh(1.4 * (boom + thud)) * 0.9 + crash;
  }
  return tidy(out, 0.08);
}

/** Air moving past: band-passed noise sweeping up, loudest at `peak` (fraction). */
function whoosh(d = 0.42, peak = 0.72) {
  const L = buf(d), R = buf(d), bp = new Biquad('bp', 600, 1.1);
  for (let i = 0; i < L.length; i++) {
    const p = i / SR / d;
    if (i % 32 === 0) bp.set('bp', 500 + 4200 * p * p, 1.1);
    const env = p < peak ? Math.pow(p / peak, 2.2) : exp(-(p - peak) * 16);
    const x = bp.run(rnd()) * env * 1.6;
    const pan = -0.7 + 1.4 * p;
    L[i] = x * Math.cos(((pan + 1) * Math.PI) / 4);
    R[i] = x * sin(((pan + 1) * Math.PI) / 4);
  }
  return [L, R];
}

/** A word slamming in: a short low hit with a mid-range knock and a snap. */
function thump() {
  const out = buf(0.45), lp = new Biquad('lp', 3200, 0.7);
  let ph = 0, pk = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    ph += (PI2 * (62 + 120 * exp(-t * 26))) / SR;
    pk += (PI2 * 210) / SR;
    out[i] = tanh(1.6 * (sin(ph) * exp(-t / 0.13) + 0.4 * sin(pk) * exp(-t / 0.04)
      + lp.run(rnd()) * exp(-t / 0.014) * 0.8)) * 0.9;
  }
  return tidy(out);
}

function tick(f) {
  const out = buf(0.2);
  let p = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    p += (PI2 * f) / SR;
    out[i] = (sin(p) + 0.28 * sin(2 * p)) * (t < 0.001 ? t / 0.001 : 1) * exp(-t / 0.045) + rnd() * exp(-t / 0.0015) * 0.25;
  }
  return tidy(out);
}

/** A rule firing: low thud + click + a pitched blip. */
function stamp(f) {
  const out = buf(0.32), lp = new Biquad('lp', 2600, 0.7);
  let p = 0, q = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    p += (PI2 * (70 + 95 * exp(-t * 40))) / SR;
    q += (PI2 * f) / SR;
    out[i] = 0.75 * sin(p) * exp(-t / 0.07) + 0.35 * lp.run(rnd()) * exp(-t / 0.01)
      + 0.24 * (sin(q) + 0.3 * sin(3 * q)) * exp(-t / 0.07);
  }
  return tidy(out);
}

function pop(f = 520) {
  const out = buf(0.14);
  let p = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    p += (PI2 * (f + 900 * min(1, t / 0.04))) / SR;
    out[i] = sin(p) * (t < 0.002 ? t / 0.002 : 1) * exp(-t / 0.035);
  }
  return tidy(out);
}

/** Two dissonant buzzes: the critical finding. */
function alarm() {
  const out = buf(0.6), lp = new Biquad('lp', 1900, 1.3);
  let a = 0, b = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    const tt = t < 0.24 ? t : t - 0.26;
    const gate = t >= 0.24 && t < 0.26 ? 0 : 1;
    const da = 233.08 / SR, db = 246.94 / SR;
    a = (a + da) % 1; b = (b + db) % 1;
    const sq = sawAt(a, da) - sawAt((a + 0.5) % 1, da) + sawAt(b, db) - sawAt((b + 0.5) % 1, db);
    const env = gate * (tt < 0.004 ? tt / 0.004 : 1) * exp(-tt / 0.1);
    out[i] = lp.run(sq * 0.4) * env;
  }
  return tidy(out);
}

/** Tape-rewind glitch: the draft is sent back. */
function rewind() {
  const out = buf(0.5), bp = new Biquad('bp', 2000, 2);
  let p = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR, u = t / 0.5;
    const f = 1400 * (1 - u) + 180 * u;
    const step = Math.floor(t / 0.028) % 2;
    p += (PI2 * f * (step ? 1 : 1.5)) / SR;
    if (i % 32 === 0) bp.set('bp', 300 + 3200 * (1 - u), 2);
    out[i] = (0.5 * Math.sign(sin(p)) * 0.4 + bp.run(rnd()) * 0.9) * sin(Math.PI * u) * 0.8;
  }
  return tidy(out);
}

function key() {
  const out = buf(0.035), hp = new Biquad('hp', 2500, 0.8);
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    out[i] = hp.run(rnd()) * exp(-t / 0.004) * 0.9 + sin((PI2 * 2600 * i) / SR) * exp(-t / 0.002) * 0.25;
  }
  return out;
}

function chime(notes, gap = 0.06) {
  const out = buf(1.6);
  notes.forEach((f, k) => {
    let p = 0;
    for (let i = Math.round(k * gap * SR); i < out.length; i++) {
      const t = i / SR - k * gap;
      p += (PI2 * f) / SR;
      out[i] += 0.3 * (sin(p) + 0.18 * sin(2 * p) + 0.06 * sin(3 * p)) * (t < 0.003 ? t / 0.003 : 1) * exp(-t / 0.42);
    }
  });
  return tidy(out, 0.1);
}

/** Digital stutter for a glitch cut: sample-and-hold square bursts. */
function glitchHit() {
  const out = buf(0.22), hp = new Biquad('hp', 400, 0.7);
  let p = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    const slot = Math.floor(t / 0.018);
    const f = 220 + 1900 * ((slot * 7919) % 13) / 13;
    const gate = (slot * 31) % 5 === 3 ? 0 : 1;
    p = (p + f / SR) % 1;
    out[i] = hp.run((p < 0.5 ? 1 : -1) * 0.5 + rnd() * 0.35) * gate * exp(-t / 0.09);
  }
  return tidy(out);
}

/** High glassy sparkles: short sine pings at fixed, pentatonic pitches. */
function sparkle(len = 0.9) {
  const out = buf(len + 0.3);
  const notes = [2093, 2637, 3136, 3520, 4186, 2349, 2794, 3951];
  notes.forEach((f, k) => {
    const t0 = (k / notes.length) * len * (0.6 + 0.4 * ((k * 5) % 3) / 2);
    let p = 0;
    for (let i = Math.round(t0 * SR); i < out.length; i++) {
      const t = i / SR - t0;
      p += (PI2 * f) / SR;
      out[i] += 0.18 * sin(p) * (t < 0.002 ? t / 0.002 : 1) * exp(-t / 0.12);
    }
  });
  return tidy(out, 0.05);
}

// ── effects ────────────────────────────────────────────────────────────────
function freeverb(input, offset, room = 0.86, damp = 0.28) {
  const k = SR / 44100;
  const combs = [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617].map((d) => ({b: new Float32Array(Math.round(d * k) + offset), i: 0, s: 0}));
  const aps = [556, 441, 341, 225].map((d) => ({b: new Float32Array(Math.round(d * k) + offset), i: 0}));
  const out = new Float32Array(N);
  for (let n = 0; n < N; n++) {
    const x = input[n] * 0.015;
    let acc = 0;
    for (const c of combs) {
      const y = c.b[c.i];
      c.s = y * (1 - damp) + c.s * damp;
      c.b[c.i] = x + c.s * room;
      if (++c.i >= c.b.length) c.i = 0;
      acc += y;
    }
    for (const a of aps) {
      const bo = a.b[a.i];
      a.b[a.i] = acc + bo * 0.5;
      if (++a.i >= a.b.length) a.i = 0;
      acc = bo - acc;
    }
    out[n] = acc * 3;
  }
  return out;
}

function pingPong(inL, inR, time = 0.375, fb = 0.36) {
  const d = Math.round(time * SR);
  const yl = new Float32Array(N), yr = new Float32Array(N);
  const lpl = new Biquad('lp', 3600, 0.7), lpr = new Biquad('lp', 3600, 0.7);
  for (let n = d; n < N; n++) {
    yl[n] = lpl.run((inL[n - d] + inR[n - d]) * 0.5 + fb * yr[n - d]);
    yr[n] = lpr.run(yl[n - d]);
  }
  return [yl, yr];
}

// ── arrangement ────────────────────────────────────────────────────────────
const CHORDS = {
  //       pad notes (Hz)                        bass root   arp notes
  Am: {pad: [220.0, 261.63, 329.63, 392.0], bass: 110.0, arp: [440.0, 523.25, 659.25, 783.99]},
  F: {pad: [174.61, 220.0, 261.63, 329.63], bass: 87.31, arp: [349.23, 440.0, 523.25, 659.25]},
  C: {pad: [196.0, 261.63, 329.63, 493.88], bass: 65.41 * 2, arp: [523.25, 659.25, 783.99, 987.77]},
  G: {pad: [196.0, 246.94, 293.66, 392.0], bass: 98.0, arp: [392.0, 493.88, 587.33, 783.99]},
};
const ARP = [0, 2, 1, 3, 2, 0, 3, 1, 0, 2, 1, 3, 2, 3, 1, 2];
const PENTA = [880, 1046.5, 1174.66, 1318.51, 1567.98, 1760, 2093];

const inGroove = (b) => M.groove.some(([a, z]) => b >= a && b < z);
const KICK = kick(), CLAP = clap(), OHAT = hat(0.07), CHAT = hat(0.022), KEY = key();
const kicks = [];

for (let bar = 0; bar < T.beats / 4; bar++) {
  const ch = CHORDS[M.chords[bar]];
  const b0 = bar * 4;
  const last = bar === T.beats / 4 - 1;

  // Pad: held for the bar; the last bar rings out to the end.
  const padLevel = bar === 0 ? 0.055 : bar === 6 ? 0.065 : last ? 0.07 : 0.055;
  for (const f of ch.pad) padVoices(f, at(b0), last ? at(4) - 0.35 : at(4), padLevel);

  // Arpeggio, 16ths. Louder where it carries the section (intro, breakdown).
  const arpLevel = bar === 0 ? 0.11 : bar === 6 ? 0.1 : last ? 0.08 : 0.055;
  const arpSteps = last ? 8 : 16;
  for (let s = 0; s < arpSteps; s++) {
    place(BUS.music, at(b0 + s / 4), pluck(ch.arp[ARP[s]]), {gain: arpLevel, pan: s % 2 ? 0.35 : -0.35, verb: 0.2, delay: 0.32});
  }

  for (let beat = b0; beat < b0 + 4; beat++) {
    if (inGroove(beat)) {
      kicks.push(at(beat));
      place(BUS.drums, at(beat), KICK, {gain: 0.95});
      if (beat % 4 === 1 || beat % 4 === 3) place(BUS.drums, at(beat), CLAP, {gain: 0.42, verb: 0.25});
      place(BUS.drums, at(beat + 0.5), OHAT, {gain: 0.27, pan: 0.25});
      // 16th closed hats: light in the first sections, fuller from the rule list on.
      const busy = bar === 4 || bar === 5 || bar === 7 || bar === 8;
      place(BUS.drums, at(beat + 0.25), CHAT, {gain: busy ? 0.13 : 0.07, pan: -0.3});
      place(BUS.drums, at(beat + 0.75), CHAT, {gain: busy ? 0.16 : 0.09, pan: -0.3});
      // Offbeat bass, house-style: the kick owns the downbeat.
      place(BUS.bass, at(beat + 0.5), bassNote(ch.bass, 0.19), {gain: 0.4});
    }
  }
  // The breakdown (bar 6) has no bass at all: pad, arpeggio and the riser carry it.
}

// Drops: impact + kick on the downbeat; the last one is the end card.
for (const b of M.drops) {
  const big = b === T.beats - 4;
  place(BUS.sfx, at(b), impact(big), {gain: big ? 0.75 : 0.6, verb: 0.3});
  if (big) { kicks.push(at(b)); place(BUS.drums, at(b), KICK, {gain: 0.95}); place(BUS.bass, at(b), bassNote(CHORDS.Am.bass, 1.4), {gain: 0.36}); }
}
for (const [a, z] of M.risers) place(BUS.sfx, at(a), riser(at(z - a)), {gain: 0.42, verb: 0.2});
// Snare roll into the second drop: 16ths, then 32nds, getting louder.
for (let k = 0; k < 8; k++) place(BUS.drums, at(26 + k / 4), CLAP, {gain: 0.1 + 0.03 * k, verb: 0.2});
for (let k = 0; k < 8; k++) place(BUS.drums, at(27 + k / 8), CLAP, {gain: 0.32 + 0.03 * k, verb: 0.2});
// Short fills into the next section.
for (const f of M.fills) for (let k = 0; k < 4; k++) place(BUS.drums, at(f + k / 8), CLAP, {gain: 0.16 + 0.06 * k, verb: 0.2});

// ── sound effects on the picture's events ──────────────────────────────────
const whooshInto = (beat, gain = 0.34) => {
  const [L, R] = whoosh(0.42, 0.72);
  const t = at(beat) - 0.42 * 0.72;
  place(BUS.sfx, t, L, {gain, pan: -1, verb: 0.15});
  place(BUS.sfx, t, R, {gain, pan: 1, verb: 0.15});
};
for (const b of [8, 12, 16, 24, 32]) whooshInto(b);

E.hookLines.forEach((b) => place(BUS.sfx, at(b), thump(), {gain: 0.55, verb: 0.12}));
E.pillars.forEach((b, i) => place(BUS.sfx, at(b), stamp(PENTA[i * 2]), {gain: 0.42, verb: 0.15, delay: 0.12}));
E.compileTicks.forEach((b, i) => place(BUS.sfx, at(b), tick(PENTA[i]), {gain: 0.32, pan: -0.2 + 0.13 * i, delay: 0.15}));
E.compileChips.forEach((b, i) => place(BUS.sfx, at(b), pop(560 + 120 * i), {gain: 0.16}));
place(BUS.sfx, at(E.scanSource), riser(0.3), {gain: 0.16});
place(BUS.sfx, at(E.scanFlag), pop(380), {gain: 0.2});
place(BUS.sfx, at(E.scanFinding), alarm(), {gain: 0.5, verb: 0.12});
E.catches.forEach((b, i) => place(BUS.sfx, at(b), stamp(PENTA[i % PENTA.length]), {gain: 0.36, pan: i % 2 ? 0.2 : -0.2, delay: 0.1}));
place(BUS.sfx, at(E.catchesMore), pop(640), {gain: 0.18});
place(BUS.sfx, at(E.sendPanel), pop(420), {gain: 0.2});
place(BUS.sfx, at(E.sendBack), rewind(), {gain: 0.38, verb: 0.2});
// Typing while the fix is written: a fixed, uneven rhythm.
for (let k = 0; k < 22; k++) {
  if ([3, 7, 12, 17].includes(k)) continue;
  place(BUS.sfx, at(E.fixing) + k * 0.068 + ((k * 37) % 11) * 0.004, KEY, {gain: 0.32, pan: ((k * 53) % 9) / 9 - 0.45});
}
place(BUS.sfx, at(E.fixed), chime([523.25, 659.25, 783.99, 1046.5]), {gain: 0.5, verb: 0.35, delay: 0.25});
place(BUS.sfx, at(E.fixedSub), pop(600), {gain: 0.16});
place(BUS.sfx, at(E.reportPanel), pop(500), {gain: 0.18});
E.reportPlaces.forEach((b, i) => place(BUS.sfx, at(b), tick(PENTA[i + 3]), {gain: 0.3, delay: 0.15}));
place(BUS.sfx, at(E.endUrl), chime([880, 1046.5, 1318.51, 1760], 0.05), {gain: 0.4, verb: 0.45, delay: 0.3});
place(BUS.sfx, at(E.endLine), pop(560), {gain: 0.14});
// Attention layer (src/Effects.tsx): glitch cuts, sparks on the drops, the end-card shine.
E.glitchCuts.forEach((b, i) => place(BUS.sfx, at(b) - 0.06, glitchHit(), {gain: 0.2, pan: i % 2 ? 0.3 : -0.3}));
for (const b of M.drops) place(BUS.sfx, at(b) + 0.02, sparkle(), {gain: 0.34, verb: 0.4, delay: 0.25});
place(BUS.sfx, at(E.endSweep), riser(0.5), {gain: 0.12, verb: 0.3});

// ── mix ────────────────────────────────────────────────────────────────────
// Sidechain: bass and music duck under every kick.
const duck = new Float32Array(N).fill(1);
for (const tk of kicks) {
  const s0 = Math.round(tk * SR);
  for (let i = 0; i < Math.round(0.42 * SR) && s0 + i < N; i++) {
    const t = i / SR;
    const e = t < 0.004 ? t / 0.004 : exp(-(t - 0.004) / 0.09);
    duck[s0 + i] = min(duck[s0 + i], 1 - 0.72 * e);
  }
}

const verbL = freeverb(BUS.verb.L, 0), verbR = freeverb(BUS.verb.R, 23);
const [dlyL, dlyR] = pingPong(BUS.delay.L, BUS.delay.R);

const outL = new Float32Array(N), outR = new Float32Array(N);
// Master high-pass at 30 Hz: nothing below it is audible on the devices this
// plays on, and it would only eat headroom.
const masterHp = {L: new Biquad('hp', 30, 0.7), R: new Biquad('hp', 30, 0.7)};
let peak = 0;
for (let n = 0; n < N; n++) {
  const dm = 1 - (1 - duck[n]) * 0.7;
  const t = n / SR;
  const fadeOut = t > T.beats * SPB - 0.7 ? Math.max(0, (T.beats * SPB - t) / 0.7) : 1;
  const fadeIn = min(1, t / 0.004);
  for (const [o, ch] of [[outL, 'L'], [outR, 'R']]) {
    const v = BUS.drums[ch][n] + BUS.bass[ch][n] * duck[n] + BUS.music[ch][n] * dm + BUS.sfx[ch][n]
      + (ch === 'L' ? verbL[n] + dlyL[n] * 0.5 : verbR[n] + dlyR[n] * 0.5) * dm;
    o[n] = tanh(masterHp[ch].run(v) * 0.9) * fadeOut * fadeIn;
    peak = Math.max(peak, Math.abs(o[n]));
  }
}

// 32-bit float WAV, then ffmpeg's two-pass loudnorm for a social-ready level.
const raw = join(here, '..', 'public', 'soundtrack.raw.wav');
const dest = join(here, '..', 'public', 'soundtrack.wav');
const data = Buffer.alloc(N * 8);
for (let n = 0; n < N; n++) { data.writeFloatLE(outL[n] / peak * 0.9, n * 8); data.writeFloatLE(outR[n] / peak * 0.9, n * 8 + 4); }
const head = Buffer.alloc(44);
head.write('RIFF', 0); head.writeUInt32LE(36 + data.length, 4); head.write('WAVEfmt ', 8);
head.writeUInt32LE(16, 16); head.writeUInt16LE(3, 20); head.writeUInt16LE(2, 22); head.writeUInt32LE(SR, 24);
head.writeUInt32LE(SR * 8, 28); head.writeUInt16LE(8, 32); head.writeUInt16LE(32, 34);
head.write('data', 36); head.writeUInt32LE(data.length, 40);
writeFileSync(raw, Buffer.concat([head, data]));

const TARGET = 'I=-14:TP=-1.5:LRA=11';
// Pass 1 measures (ffmpeg prints the JSON on stderr), pass 2 applies it linearly.
const probe = spawnSync('ffmpeg', ['-hide_banner', '-nostats', '-i', raw, '-af', `loudnorm=${TARGET}:print_format=json`, '-f', 'null', '-'], {encoding: 'utf8'});
const m = JSON.parse(probe.stderr.slice(probe.stderr.lastIndexOf('{'), probe.stderr.lastIndexOf('}') + 1));
execFileSync('ffmpeg', ['-y', '-hide_banner', '-loglevel', 'error', '-i', raw, '-af',
  `loudnorm=${TARGET}:measured_I=${m.input_i}:measured_TP=${m.input_tp}:measured_LRA=${m.input_lra}:measured_thresh=${m.input_thresh}:offset=${m.target_offset}:linear=true,aresample=${SR}`,
  '-ar', String(SR), '-c:a', 'pcm_s16le', dest]);
unlinkSync(raw);
console.log(`soundtrack.wav: ${(N / SR).toFixed(2)} s, input ${m.input_i} LUFS / ${m.input_tp} dBTP → -14 LUFS`);
