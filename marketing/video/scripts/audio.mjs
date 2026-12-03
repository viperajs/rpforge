// The soundtrack, synthesised here from nothing but arithmetic: an original
// 128 BPM cue (32 beats = exactly 15 s, so it loops without a seam), every sound
// effect, the mix with the voice ducking the music, and the master at -14 LUFS.
// No samples, no loops, no third-party audio: the output is original work.
//
//   node scripts/audio.mjs
//
// Reads   public/audio/vo.wav, src/data/vo.json   (scripts/vo.mjs)
// Writes  public/audio/mix.wav                    48 kHz stereo, -14 LUFS
//         .work/music.wav, .work/sfx.wav          stems, for listening
//
// Deterministic: the noise comes from a seeded generator, so the same take
// gives the same file.
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { BPM, CUT, FPS, FRAMES, makeCues } from '../src/cues.mjs';
import { paths } from './lib/env.mjs';
import { readWav, writeWav } from './lib/wav.mjs';

const SR = 48000;
const SECONDS = FRAMES / FPS;
const N = SR * SECONDS;
const B = 60 / BPM;                       // one beat, seconds
const at = (beats) => beats * B;
const fr = (frame) => frame / FPS;
const TARGET_LUFS = -14;
const CEILING = 0.78;                     // sample peak; keeps the true peak under -1 dBTP

const voData = JSON.parse(readFileSync(join(paths.data, 'vo.json'), 'utf8'));
const { cue } = makeCues(voData.words);
const voFile = join(paths.audio, 'vo.wav');
if (!existsSync(voFile)) {
  console.error('audio: public/audio/vo.wav is missing — run scripts/vo.mjs first.');
  process.exit(1);
}

// ── Building blocks
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const midi = (n) => 440 * 2 ** ((n - 69) / 12);
const buf = (seconds) => new Float32Array(Math.ceil(seconds * SR));
const TAU = Math.PI * 2;

const newBus = () => [new Float32Array(N), new Float32Array(N)];
/** Adds a mono sound to a bus at t0 seconds; anything past the end wraps to
 * the start, which is what makes the loop seamless. */
function put(bus, t0, mono, gain = 1, pan = 0) {
  const gl = gain * Math.cos(((pan + 1) * Math.PI) / 4);
  const gr = gain * Math.sin(((pan + 1) * Math.PI) / 4);
  const i0 = Math.round(t0 * SR);
  for (let n = 0; n < mono.length; n++) {
    const i = (((i0 + n) % N) + N) % N;
    bus[0][i] += mono[n] * gl;
    bus[1][i] += mono[n] * gr;
  }
}

/** A state-variable filter over a buffer; `cutoff` may be a function of the sample index. */
function svf(x, cutoff, q, mode) {
  const out = new Float32Array(x.length);
  let low = 0;
  let band = 0;
  for (let n = 0; n < x.length; n++) {
    const fc = typeof cutoff === 'function' ? cutoff(n) : cutoff;
    const f = 2 * Math.sin(Math.PI * Math.min(fc, SR * 0.22) / SR);
    low += f * band;
    const high = x[n] - low - band / q;
    band += f * high;
    out[n] = mode === 'low' ? low : mode === 'high' ? high : band;
  }
  return out;
}
function noiseBuf(seconds, seed) {
  const r = rng(seed);
  const x = buf(seconds);
  for (let n = 0; n < x.length; n++) x[n] = r() * 2 - 1;
  return x;
}
const fadeEnds = (x, ms = 2) => {
  const k = Math.min(Math.floor((ms / 1000) * SR), x.length >> 1);
  for (let n = 0; n < k; n++) { x[n] *= n / k; x[x.length - 1 - n] *= n / k; }
  return x;
};

// ── Instruments
function kick(vel = 1) {
  const x = buf(0.34);
  let ph = 0;
  const r = rng(7);
  for (let n = 0; n < x.length; n++) {
    const t = n / SR;
    ph += (TAU * (47 + 135 * Math.exp(-t / 0.026))) / SR;
    x[n] = Math.tanh((Math.sin(ph) * Math.exp(-t / 0.12) + (r() * 2 - 1) * 0.35 * Math.exp(-t / 0.0016)) * 1.7) * vel;
  }
  return fadeEnds(x, 1);
}
function clap(seed = 3) {
  const x = svf(noiseBuf(0.3, seed), 1700, 1.1, 'band');
  for (let n = 0; n < x.length; n++) {
    const t = n / SR;
    let e = 0;
    for (const d of [0, 0.011, 0.022]) if (t >= d) e = Math.max(e, Math.exp(-(t - d) / 0.005));
    if (t >= 0.03) e = Math.max(e, 0.75 * Math.exp(-(t - 0.03) / 0.075));
    x[n] *= e * 1.6;
  }
  return fadeEnds(x, 1);
}
function hat(open = false, seed = 5) {
  const x = svf(noiseBuf(open ? 0.22 : 0.07, seed), 8200, 0.9, 'high');
  for (let n = 0; n < x.length; n++) x[n] *= Math.exp(-(n / SR) / (open ? 0.06 : 0.016));
  return fadeEnds(x, 0.5);
}
function crash(seed = 9) {
  const x = svf(noiseBuf(1.6, seed), 5200, 0.8, 'high');
  for (let n = 0; n < x.length; n++) x[n] *= Math.exp(-(n / SR) / 0.42);
  return fadeEnds(x, 2);
}
/** Bass with enough upper harmonics to speak on a phone. */
function bass(freq, dur) {
  const x = buf(dur + 0.08);
  for (let n = 0; n < x.length; n++) {
    const t = n / SR;
    const p = TAU * freq * t;
    const e = Math.min(1, t / 0.006) * (t < dur ? 1 : Math.exp(-(t - dur) / 0.03));
    x[n] = Math.tanh((Math.sin(p) + 0.5 * Math.sin(2 * p) + 0.28 * Math.sin(3 * p) + 0.12 * Math.sin(4 * p)) * 1.3) * e * Math.exp(-t / 0.5);
  }
  return fadeEnds(x, 1);
}
/** A plucked synth note: a saw and a pulse through a low-pass that closes. */
function pluck(freq, dur = 0.34, bright = 1) {
  const x = buf(dur);
  let ph = 0;
  for (let n = 0; n < x.length; n++) {
    ph += freq / SR;
    ph -= Math.floor(ph);
    x[n] = (2 * ph - 1) * 0.6 + (ph < 0.42 ? 0.4 : -0.4);
  }
  const y = svf(x, (n) => 500 + 5200 * bright * Math.exp(-(n / SR) / 0.07), 1.4, 'low');
  for (let n = 0; n < y.length; n++) y[n] *= Math.min(1, n / 60) * Math.exp(-(n / SR) / 0.13);
  return fadeEnds(y, 1);
}
/** A soft chord: detuned saws, low-passed, slow in and out. */
function pad(notes, dur, cutoff = 1100) {
  const x = buf(dur + 0.6);
  for (const note of notes) {
    for (const det of [-0.004, 0, 0.0045]) {
      const f = midi(note) * (1 + det);
      let ph = (note * 0.37 + det * 90) % 1;
      for (let n = 0; n < x.length; n++) {
        ph += f / SR;
        ph -= Math.floor(ph);
        x[n] += (2 * ph - 1) / (notes.length * 3);
      }
    }
  }
  const y = svf(x, cutoff, 0.8, 'low');
  for (let n = 0; n < y.length; n++) {
    const t = n / SR;
    y[n] *= Math.min(1, t / 0.22) * (t < dur ? 1 : Math.max(0, 1 - (t - dur) / 0.6));
  }
  return y;
}
function bell(freq, dur = 1.1) {
  const x = buf(dur);
  const parts = [[1, 1, 1], [2, 0.5, 0.6], [3.01, 0.26, 0.36], [4.24, 0.12, 0.2]];
  for (let n = 0; n < x.length; n++) {
    const t = n / SR;
    let s = 0;
    for (const [r, a, d] of parts) s += a * Math.sin(TAU * freq * r * t) * Math.exp(-t / (dur * 0.28 * d));
    x[n] = s * Math.min(1, t / 0.002) * 0.6;
  }
  return fadeEnds(x, 1);
}
/** Hammer on anvil: a handful of inharmonic partials and a thud under them. */
function clang(f0 = 560, seed = 21) {
  const x = buf(1.3);
  const parts = [[1, 1, 0.5], [1.83, 0.8, 0.4], [2.71, 0.62, 0.3], [3.92, 0.45, 0.22], [5.18, 0.3, 0.15], [6.57, 0.2, 0.1], [8.31, 0.12, 0.07]];
  const r = rng(seed);
  let ph = 0;
  for (let n = 0; n < x.length; n++) {
    const t = n / SR;
    let s = 0;
    for (const [ratio, a, d] of parts) s += a * Math.sin(TAU * f0 * ratio * t + ratio) * Math.exp(-t / d);
    ph += (TAU * (52 + 60 * Math.exp(-t / 0.03))) / SR;
    s = s * 0.3 + (r() * 2 - 1) * 0.7 * Math.exp(-t / 0.003) + Math.sin(ph) * 0.9 * Math.exp(-t / 0.09);
    x[n] = Math.tanh(s * 1.2);
  }
  return fadeEnds(x, 1);
}
function boom(dur = 1.1, seed = 31) {
  const x = buf(dur);
  const nz = svf(noiseBuf(dur, seed), 420, 0.8, 'low');
  let ph = 0;
  for (let n = 0; n < x.length; n++) {
    const t = n / SR;
    ph += (TAU * (40 + 85 * Math.exp(-t / 0.05))) / SR;
    x[n] = Math.tanh((Math.sin(ph) + 0.4 * Math.sin(2 * ph)) * Math.exp(-t / 0.28) * 1.5 + nz[n] * 1.6 * Math.exp(-t / 0.07));
  }
  return fadeEnds(x, 2);
}
/** Air moving: noise through a band-pass that sweeps f0 → f1 → f2. */
function whoosh(dur, f0, f1, f2, seed = 41) {
  const len = Math.ceil(dur * SR);
  const y = svf(noiseBuf(dur, seed), (n) => {
    const k = n / len;
    return k < 0.5 ? f0 + (f1 - f0) * (k * 2) ** 2 : f1 + (f2 - f1) * ((k - 0.5) * 2) ** 0.7;
  }, 2.2, 'band');
  for (let n = 0; n < y.length; n++) y[n] *= Math.sin((Math.PI * n) / len) ** 1.6 * 1.8;
  return y;
}
function riser(dur, seed = 51) {
  const len = Math.ceil(dur * SR);
  const y = svf(noiseBuf(dur, seed), (n) => 350 * 2 ** ((n / len) * 4.2), 3, 'band');
  let ph = 0;
  for (let n = 0; n < y.length; n++) {
    const k = n / len;
    ph += (110 * 2 ** (k * 2)) / SR;
    ph -= Math.floor(ph);
    y[n] = (y[n] * 1.5 + (2 * ph - 1) * 0.12) * k ** 2.2;
  }
  return fadeEnds(y, 4);
}
/** A key on a keyboard. */
function keyClick(seed) {
  const r = rng(seed);
  const x = buf(0.03);
  const f = 2300 + r() * 2200;
  for (let n = 0; n < x.length; n++) {
    const t = n / SR;
    x[n] = (r() * 2 - 1) * Math.exp(-t / 0.0009) + 0.5 * Math.sin(TAU * f * t) * Math.exp(-t / 0.004);
  }
  return x;
}
/** The console complaining: two squares a semitone apart, crushed. */
function buzz(dur = 0.12) {
  const x = buf(dur);
  let held = 0;
  for (let n = 0; n < x.length; n++) {
    const t = n / SR;
    if (n % 7 === 0) {
      held = Math.sign(Math.sin(TAU * 98 * t)) + Math.sign(Math.sin(TAU * 103.8 * t)) + 0.6 * Math.sign(Math.sin(TAU * 197.5 * t));
    }
    x[n] = held * 0.33 * Math.min(1, t / 0.003) * Math.exp(-t / (dur * 0.6));
  }
  return fadeEnds(svf(x, 3400, 0.9, 'low'), 2);
}
function blip(f0, f1, dur = 0.07) {
  const x = buf(dur);
  let ph = 0;
  for (let n = 0; n < x.length; n++) {
    const k = n / x.length;
    ph += (TAU * (f0 + (f1 - f0) * k)) / SR;
    x[n] = Math.sin(ph) * Math.sin(Math.PI * k) ** 0.8;
  }
  return x;
}
/** Metal turning into something else: rising partials with a shimmer. */
function shimmer(dur, seed = 61) {
  const r = rng(seed);
  const x = buf(dur);
  for (let v = 0; v < 6; v++) {
    const f0 = 520 + r() * 900;
    const rate = 9 + r() * 14;
    let ph = r() * TAU;
    for (let n = 0; n < x.length; n++) {
      const k = n / x.length;
      ph += (TAU * f0 * 2 ** (k * 1.1)) / SR;
      x[n] += Math.sin(ph) * (0.6 + 0.4 * Math.sin(TAU * rate * (n / SR))) * Math.sin(Math.PI * k) ** 1.3 / 6;
    }
  }
  return x;
}

// ── The cue
const music = newBus();       // ducked hard under the voice
const drums = newBus();
const sfx = newBus();         // ducked a little
const rev = newBus();         // reverb send
const dly = newBus();         // delay send

const CH = {                  // chord: [bass note, arp notes]
  Dm: [38, [62, 65, 69, 74, 77]],
  Bb: [46, [58, 62, 65, 70, 74]],
  C: [48, [60, 64, 67, 72, 76]],
  F: [41, [60, 65, 69, 72, 77]],
  Gm: [43, [58, 62, 67, 70, 74]],
};
const ARP = [0, 2, 3, 2, 4, 3, 2, 1];
const kicks = [];
function drumsFor(from, to, { clapOn = 1, hats = true } = {}) {
  for (let b = from; b < to; b++) {
    kicks.push(at(b));
    put(drums, at(b), kick(), 0.82);
    if ((b - from) % 2 === clapOn) {
      const c = clap(3 + b);
      put(drums, at(b), c, 0.34);
      put(rev, at(b), c, 0.12);
    }
    if (hats) {
      put(drums, at(b + 0.5), hat(false, 100 + b), 0.2, 0.25);
      put(drums, at(b + 0.25), hat(false, 200 + b), 0.07, -0.3);
      put(drums, at(b + 0.75), hat(false, 300 + b), 0.09, -0.3);
    }
  }
}
function harmony(name, from, to, { arp = 0.15, bassGain = 0.3, padGain = 0.085, bright = 1 } = {}) {
  const [root, notes] = CH[name];
  if (padGain) {
    const p = pad([notes[0], notes[1], notes[2]], at(to - from) - 0.05, 1000 + 500 * bright);
    put(music, at(from), p, padGain * 1.6, -0.2);
    put(rev, at(from), p, padGain * 0.5);
  }
  for (let s = 0; s < (to - from) * 4; s++) {
    const t = at(from + s / 4);
    if (bassGain && s % 2 === 0) put(music, t, bass(midi(root), B / 2 - 0.05), bassGain * (s % 4 === 2 ? 1 : 0.8));
    if (arp) {
      const note = notes[ARP[s % ARP.length]];
      const p = pluck(midi(note), 0.3, bright * (s % 4 === 0 ? 1 : 0.7));
      const pan = s % 2 ? 0.45 : -0.45;
      put(music, t, p, arp * (s % 4 === 0 ? 1 : 0.72), pan);
      put(dly, t, p, arp * 0.3, -pan);
    }
  }
}
const sound = (bus, t, x, gain, pan = 0, reverb = 0) => {
  put(bus, t, x, gain, pan);
  if (reverb) put(rev, t, x, gain * reverb, pan);
};

// Hook (beats 0–5): no groove yet. A low hum, a clock, the console's errors.
sound(sfx, 0, boom(1.0, 32), 0.5, 0, 0.2);
{
  const drone = pad([38, 45, 51], at(5) - 0.1, 520);       // D, A and the E-flat that grates
  put(music, 0, drone, 0.22);
  put(rev, 0, drone, 0.08);
  for (let s = 2; s < 20; s++) put(drums, at(s / 4), hat(false, 400 + s), 0.035 + 0.0055 * s, s % 2 ? 0.4 : -0.4);
  for (let s = 0; s < 10; s++) put(music, at(s / 2), bass(midi(38), 0.16), 0.14 + 0.012 * s);
}
[3, 14, 25, 36, 47, 58].forEach((f, i) => sound(sfx, fr(f), buzz(0.1 + (i % 2) * 0.04), 0.2, i % 2 ? 0.5 : -0.5, 0.15));
sound(sfx, fr(cue.mascotIn), whoosh(0.34, 300, 2600, 900, 42), 0.3, -0.3);
sound(sfx, fr(cue.mascotIn + 9), blip(320, 980, 0.09), 0.2, -0.3, 0.3);
sound(sfx, at(3.4), riser(at(1.6), 52), 0.34, 0, 0.2);
sound(sfx, fr(CUT.generate - 6), whoosh(0.42, 500, 5200, 1200, 43), 0.4, 0.2, 0.2);

// Generate (5–14): the groove arrives. B-flat, C, D minor: up and up.
drumsFor(5, 14);
put(drums, at(5), crash(10), 0.2);
harmony('Bb', 5, 9);
harmony('C', 9, 12);
harmony('Dm', 12, 14, { bright: 1.2 });
{
  const keys = 34;
  for (let k = 0; k < keys; k++) {
    const t = fr(cue.typeFrom + ((k + 0.5) / keys) * (cue.typeTo - cue.typeFrom));
    sound(sfx, t, keyClick(500 + k), 0.2 + 0.06 * ((k * 7) % 3), ((k * 37) % 9) / 9 - 0.5);
  }
}
sound(sfx, fr(cue.tap - 3), whoosh(0.14, 900, 4200, 2400, 44), 0.26, 0.3);
sound(sfx, fr(cue.tap), blip(700, 1500, 0.06), 0.34, 0.3, 0.3);
sound(sfx, fr(cue.tap), keyClick(900), 0.5, 0.3);
sound(sfx, fr(cue.tap + 1), whoosh(0.5, 700, 6200, 1800, 45), 0.42, 0, 0.3);
cue.lands.forEach((f, i) => sound(sfx, fr(f), pluck(midi(74 + (i % 3) * 3), 0.09, 0.6), 0.16, -0.5 + i * 0.1));
// Each file's check is a step up the scale: by "whole resource" it has climbed an octave and a half.
[74, 77, 81, 84, 86, 89, 93].forEach((note, i) => sound(sfx, fr(cue.dones[i]), bell(midi(note), 0.7), 0.15, -0.4 + i * 0.13, 0.5));
sound(sfx, fr(CUT.fix - 7), whoosh(0.4, 600, 5000, 900, 46), 0.42, -0.2, 0.2);

// Fix (14–20): the floor drops out. A pulse, a clock, a riser — then the hammer.
sound(sfx, fr(cue.slam), boom(0.9, 33), 0.62, 0, 0.25);
sound(sfx, fr(cue.slam), buzz(0.3), 0.36, 0, 0.3);
for (const b of [14, 15.5, 16, 17, 17.5]) { kicks.push(at(b)); put(drums, at(b), kick(0.9), 0.7); }
for (let s = 0; s < 16; s++) put(drums, at(14 + s / 4), hat(false, 600 + s), 0.04 + 0.008 * s, s % 2 ? 0.4 : -0.4);
for (let s = 0; s < 8; s++) put(music, at(14 + s / 2), bass(midi(s === 3 || s === 7 ? 39 : 38), 0.17), 0.26);
{
  const tense = pad([50, 57, 63], at(4) - 0.1, 700);
  put(music, at(14), tense, 0.13);
  put(rev, at(14), tense, 0.05);
}
sound(sfx, fr(CUT.fix + 12), clang(940, 22), 0.14, 0.45, 0.3);            // the broken file lands on the anvil
sound(sfx, fr(cue.grab), blip(500, 760, 0.05), 0.2, -0.3);
sound(sfx, fr(cue.grab + 2), whoosh(fr(cue.drop - cue.grab - 2), 500, 2600, 3400, 47), 0.26, -0.2);
sound(sfx, fr(cue.drop), keyClick(901), 0.5, 0);
sound(sfx, fr(cue.drop), blip(520, 1040, 0.08), 0.3, 0, 0.3);
sound(sfx, at(16.4), riser(at(1.6) - 0.02, 53), 0.4, 0, 0.2);
sound(sfx, fr(cue.hit - 4), whoosh(0.15, 700, 3600, 1400, 48), 0.36, 0.2);
sound(sfx, fr(cue.hit), clang(540, 23), 0.8, 0.15, 0.45);
sound(sfx, fr(cue.hit), boom(0.6, 34), 0.36, 0, 0.2);
drumsFor(18, 20, { clapOn: 1 });
put(drums, at(18), crash(11), 0.22);
harmony('F', 18, 19, { bright: 1.2 });
harmony('C', 19, 20, { bright: 1.2 });
sound(sfx, fr(cue.diff), blip(380, 300, 0.05), 0.2, -0.3);
sound(sfx, fr(cue.diff + 3), blip(620, 820, 0.05), 0.22, 0.3);
[81, 84, 89].forEach((note, i) => sound(sfx, fr(cue.fixed) + i * 0.055, bell(midi(note), 1.1), 0.2, -0.3 + i * 0.3, 0.6));

// Convert (20–26): G minor, B-flat, C — and the word is struck on beat 22.
drumsFor(20, 26, { clapOn: 1 });
harmony('Gm', 20, 22);
harmony('Bb', 22, 24, { bright: 1.15 });
harmony('C', 24, 26, { bright: 1.3 });
sound(sfx, fr(cue.word - 2), whoosh(0.2, 400, 2400, 700, 49), 0.34);
sound(sfx, fr(cue.word), boom(0.5, 35), 0.3, 0, 0.2);
sound(sfx, fr(cue.morph - 4), whoosh(0.15, 700, 3600, 1400, 50), 0.34, -0.2);
sound(sfx, fr(cue.morph), clang(640, 24), 0.5, -0.1, 0.45);
sound(sfx, fr(cue.morph + 1), shimmer(0.6, 62), 0.36, 0, 0.5);
[79, 84, 88].forEach((note, i) => sound(sfx, fr(cue.converted) + i * 0.055, bell(midi(note), 1.1), 0.2, 0.3 - i * 0.3, 0.6));
sound(sfx, at(24.4), riser(at(1.6) - 0.02, 54), 0.44, 0, 0.2);
sound(sfx, fr(cue.forge - 5), whoosh(0.18, 600, 3200, 1200, 55), 0.36, -0.3);

// End card (26–32): the big strike, F major, and a last bar that leans back
// towards D minor so the loop lands.
sound(sfx, fr(cue.forge), clang(500, 25), 1.0, 0, 0.5);
sound(sfx, fr(cue.forge), boom(1.2, 36), 0.6, 0, 0.25);
put(drums, at(26), crash(12), 0.3);
drumsFor(26, 30, { clapOn: 1 });
harmony('F', 26, 30, { bright: 1.3, padGain: 0.11 });
harmony('C', 30, 32, { arp: 0.09, bassGain: 0.16, padGain: 0.11, bright: 0.8 });
[77, 81, 84, 89].forEach((note, i) => sound(sfx, at(26.5 + i * 0.5), bell(midi(note), 1.4), 0.13, -0.35 + i * 0.23, 0.7));
// The address is typed: a key for every character, on the frame it appears.
cue.urlTyped.forEach((f, i) => sound(sfx, fr(f), keyClick(700 + i), 0.14, (i % 3) * 0.3 - 0.3));
sound(sfx, fr(cue.leave + 1), whoosh(0.3, 2400, 900, 250, 56), 0.28);
sound(sfx, at(30.4), riser(at(1.6) - 0.01, 57), 0.3, 0, 0.2);
sound(sfx, fr(437), whoosh(0.44, 500, 4600, 1000, 58), 0.4, 0, 0.2);

// ── Effects. Each runs twice round the loop; the second lap, which starts with
// the tail of the first, is the one that is kept.
function delayLoop(send) {
  const out = newBus();
  const d = Math.round(at(0.75) * SR);
  const line = [new Float32Array(d), new Float32Array(d)];
  let w = 0;
  for (let lap = 0; lap < 2; lap++) {
    for (let n = 0; n < N; n++) {
      const l = line[0][w];
      const r = line[1][w];
      line[0][w] = send[0][n] + r * 0.36;       // ping-pong
      line[1][w] = send[1][n] + l * 0.36;
      w = (w + 1) % d;
      if (lap) { out[0][n] = l; out[1][n] = r; }
    }
  }
  return out;
}
function reverbLoop(send) {
  const out = newBus();
  const combs = [1687, 1601, 2053, 2251, 1777, 1949];
  const alls = [347, 113, 37];
  for (let c = 0; c < 2; c++) {
    const cb = combs.map((len) => ({ buf: new Float32Array(len + c * 31), i: 0, lp: 0 }));
    const ap = alls.map((len) => ({ buf: new Float32Array(len + c * 11), i: 0 }));
    for (let lap = 0; lap < 2; lap++) {
      for (let n = 0; n < N; n++) {
        const x = send[c][n];
        let s = 0;
        for (const k of cb) {
          const y = k.buf[k.i];
          k.lp = y * 0.72 + k.lp * 0.28;
          k.buf[k.i] = x + k.lp * 0.83;
          k.i = (k.i + 1) % k.buf.length;
          s += y;
        }
        s /= cb.length;
        for (const k of ap) {
          const y = k.buf[k.i];
          k.buf[k.i] = s + y * 0.5;
          k.i = (k.i + 1) % k.buf.length;
          s = y - s * 0.5;
        }
        if (lap) out[c][n] = s;
      }
    }
  }
  return out;
}
const delayed = delayLoop(dly);
const wet = reverbLoop(rev);

// The kick pushes the harmony down for a moment (the pump).
const pump = new Float32Array(N).fill(1);
for (const t of kicks) {
  const i0 = Math.round(t * SR);
  for (let n = 0; n < 0.3 * SR; n++) {
    const i = (i0 + n) % N;
    pump[i] = Math.min(pump[i], 1 - 0.55 * Math.exp(-(n / SR) / 0.085));
  }
}

// ── The mix. The voice is the lead: it is levelled like a voice-over (a
// high-pass, a compressor, a little presence), and the music gives way while
// it speaks. Levels are set by measurement, so a new take sits the same.
mkdirSync(paths.work, { recursive: true });
const voProc = join(paths.work, 'vo-proc.wav');
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', voFile, '-af',
  'highpass=f=85,acompressor=threshold=0.05:ratio=4:attack=4:release=110:makeup=2.2,equalizer=f=3600:t=q:w=1.1:g=2.5,equalizer=f=240:t=q:w=1:g=-1.5',
  '-ar', String(SR), '-ac', '1', '-c:a', 'pcm_s16le', voProc]);
const vo = readWav(voProc).channels[0];
const duck = new Float32Array(N);
{
  let e = 0;
  const up = Math.exp(-1 / (0.012 * SR));
  const down = Math.exp(-1 / (0.2 * SR));
  const ahead = Math.round(0.035 * SR);
  for (let n = 0; n < N; n++) {
    const x = Math.abs(vo[Math.min(N - 1, n + ahead)] ?? 0);
    e = x > e ? x + (e - x) * up : x + (e - x) * down;
    duck[n] = Math.min(1, e / 0.09);
  }
}
/** A copy of `x` holding only 300 Hz – 4 kHz (two biquads), for measuring. */
function speechBand(x) {
  const biquad = (input, type, f) => {
    const w = (2 * Math.PI * f) / SR;
    const alpha = Math.sin(w) / (2 * Math.SQRT1_2);
    const c = Math.cos(w);
    const a0 = 1 + alpha;
    const b = type === 'hp' ? [(1 + c) / 2, -(1 + c), (1 + c) / 2] : [(1 - c) / 2, 1 - c, (1 - c) / 2];
    const out = new Float32Array(input.length);
    let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
    for (let n = 0; n < input.length; n++) {
      const y = (b[0] * input[n] + b[1] * x1 + b[2] * x2 - (-2 * c) * y1 - (1 - alpha) * y2) / a0;
      x2 = x1; x1 = input[n]; y2 = y1; y1 = y;
      out[n] = y;
    }
    return out;
  };
  return biquad(biquad(x, 'hp', 300), 'lp', 4000);
}
const rms = (ch, from = 0, to = ch.length) => { let q = 0; for (let n = from; n < to; n++) q += ch[n] * ch[n]; return Math.sqrt(q / Math.max(1, to - from)); };
const db = (x) => (20 * Math.log10(x + 1e-9)).toFixed(1);
const fromDb = (d) => 10 ** (d / 20);
// The voice while it speaks → -17 dBFS.
let voSum = 0;
let voLen = 0;
for (const l of voData.lines) {
  const a = Math.round(l.start * SR);
  const b = Math.round(l.end * SR);
  voSum += rms(vo, a, b) ** 2 * (b - a);
  voLen += b - a;
}
const VO_GAIN = fromDb(-17) / Math.sqrt(voSum / voLen);
// The band at full strength (the groove of the Generate scene) → -21 dBFS;
// under the voice it drops about 10 dB more.
const bed = newBus();
for (let c = 0; c < 2; c++) {
  for (let n = 0; n < N; n++) bed[c][n] = (music[c][n] + delayed[c][n] * 0.9) * pump[n] + drums[c][n] * 0.95 + wet[c][n] * 0.8;
}
const BED_GAIN = fromDb(-21) / rms(bed[0], Math.round(at(5) * SR), Math.round(at(14) * SR));
// Effects: the loudest moment (the hammer on the logo) peaks near -5 dBFS.
let sfxPeak = 0;
for (let n = 0; n < N; n++) sfxPeak = Math.max(sfxPeak, Math.abs(sfx[0][n]), Math.abs(sfx[1][n]));
const SFX_GAIN = fromDb(-5) / sfxPeak;
const DUCK_BED = 0.72;
const DUCK_SFX = 0.8;

const musicStem = newBus();
const sfxStem = newBus();
const mix = newBus();
for (let c = 0; c < 2; c++) {
  for (let n = 0; n < N; n++) {
    const d = duck[n];
    const m = bed[c][n] * BED_GAIN * (1 - DUCK_BED * d);
    const x = sfx[c][n] * SFX_GAIN * (1 - DUCK_SFX * d);
    musicStem[c][n] = m;
    sfxStem[c][n] = x;
    mix[c][n] = m + x + (vo[n] ?? 0) * VO_GAIN;
  }
}
writeWav(join(paths.work, 'music.wav'), musicStem, SR);
writeWav(join(paths.work, 'sfx.wav'), sfxStem, SR);

// ── The master: gain to the target loudness, a look-ahead limiter under the
// ceiling, measured with ffmpeg's EBU R128 meter until it reads -14 LUFS.
function measure(file) {
  const r = spawnSync('ffmpeg', ['-hide_banner', '-nostats', '-i', file, '-af', 'ebur128=peak=true', '-f', 'null', '-'], { encoding: 'utf8' });
  const tail = r.stderr.slice(r.stderr.lastIndexOf('Summary:'));
  return {
    lufs: Number(/I:\s+(-?[\d.]+) LUFS/.exec(tail)?.[1]),
    lra: Number(/LRA:\s+(-?[\d.]+) LU/.exec(tail)?.[1]),
    peak: Number(/Peak:\s+(-?[\d.]+) dBFS/.exec(tail)?.[1]),
  };
}
function limit(chs, gain) {
  const ahead = Math.round(0.004 * SR);
  const rel = Math.exp(-1 / (0.09 * SR));
  const out = chs.map(() => new Float32Array(N));
  let g = 1;
  for (let n = 0; n < N; n++) {
    let pk = 0;
    for (let k = 0; k <= ahead; k += 8) {
      const i = Math.min(N - 1, n + k);
      pk = Math.max(pk, Math.abs(chs[0][i] * gain), Math.abs(chs[1][i] * gain));
    }
    const want = pk > CEILING ? CEILING / pk : 1;
    g = want < g ? want : want + (g - want) * rel;
    for (let c = 0; c < 2; c++) out[c][n] = Math.max(-CEILING, Math.min(CEILING, chs[c][n] * gain * g));
  }
  return out;
}
const trial = join(paths.work, 'master-trial.wav');
let gain = 1;
let mastered = mix;
let read = null;
for (let pass = 0; pass < 6; pass++) {
  mastered = limit(mix, gain);
  writeWav(trial, mastered, SR);
  read = measure(trial);
  if (!Number.isFinite(read.lufs)) { console.error('audio: could not measure loudness (is ffmpeg installed?)'); process.exit(1); }
  if (Math.abs(read.lufs - TARGET_LUFS) < 0.05) break;
  gain *= 10 ** ((TARGET_LUFS - read.lufs) / 20);
}
const out = join(paths.audio, 'mix.wav');
writeWav(out, mastered, SR);
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', out, '-f', 'null', '-']);
for (const l of voData.lines) {
  const a = Math.round(l.start * SR);
  const b = Math.round(l.end * SR);
  const bg = new Float32Array(b - a);
  for (let n = a; n < b; n++) bg[n - a] = musicStem[0][n] + sfxStem[0][n];
  // …and the moment the voice has least room, where speech is understood
  // (300 Hz – 4 kHz): 150 ms windows while a syllable is being said.
  const voiceBand = speechBand(vo.subarray(a, b));
  const bgBand = speechBand(bg);
  const win = Math.round(0.15 * SR);
  let worst = Infinity;
  let worstAt = 0;
  for (let n = 0; n + win <= b - a; n += Math.round(win / 3)) {
    const v = rms(voiceBand, n, n + win) * VO_GAIN;
    if (v < fromDb(-27)) continue;          // a syllable, not a tail
    const margin = 20 * Math.log10(v / (rms(bgBand, n, n + win) + 1e-9));
    if (margin < worst) { worst = margin; worstAt = (a + n) / SR; }
  }
  console.log(`audio:   ${l.id.padEnd(9)} voice ${db(rms(vo, a, b) * VO_GAIN)} dBFS, under it ${db(rms(bg))} dBFS; least room in the speech band ${worst.toFixed(1)} dB at ${worstAt.toFixed(2)} s`);
}
console.log(`audio: wrote public/audio/mix.wav — ${read.lufs.toFixed(1)} LUFS integrated, true peak ${read.peak.toFixed(1)} dBFS, LRA ${read.lra.toFixed(1)} LU`);
