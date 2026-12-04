// The soundtrack: the voice, an original 150 BPM cue synthesised here from
// arithmetic, a hit on every cut, the clips' own effects under it where they
// are worth keeping, and the master at -14 LUFS.
//
//   node unaware-hook-01/audio.mjs
//
// Reads   edit.mjs (the cuts, the frames words pop on, where the voice speaks),
//         the three clips, the voice take (assets/…/voice/, made by voice.mjs)
// Writes  .work/…/master.wav   48 kHz stereo, the film's audio
//         .work/…/music.wav    the cue alone, before the clips' sound and the voice
//         .work/…/audio.json   what was decided and measured
//
// In the music and the designed effects no sample, loop or third-party
// recording is used: every sound is an oscillator, seeded noise, an envelope
// and a filter. The voice is the one recording. The same edit and take give
// the same file. The instruments are the ones written for the "unaware" 15 s short
// (feature/unaware-short-15s); the cue is new.
import { existsSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { BEAT, BPM, CLIPS, FPS, VOICE, timeline } from './edit.mjs';
import { ensureDirs, ffmpeg, ffprobe, loudness, paths, requireClips } from './lib/env.mjs';
import { takeAudio } from './lib/take.mjs';
import { readWav, writeWav } from './lib/wav.mjs';

const SR = 48000;
const tl = timeline();
const N = Math.round((tl.frames / FPS) * SR);
const B = 60 / BPM;
const fr = (frame) => frame / FPS;
const TARGET_LUFS = -14;
const CEILING = 0.7;                      // sample peak; keeps the true peak under -1 dBTP after the AAC encode, which adds up to 1 dB to a voice
const TAU = Math.PI * 2;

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
const buf = (seconds) => new Float32Array(Math.max(1, Math.ceil(seconds * SR)));
const newBus = () => [new Float32Array(N), new Float32Array(N)];
/** Adds a mono sound to a bus at t0 seconds. What runs past the end wraps to
 * the start (and a sound placed before 0 wraps to the end): the film loops. */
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
/** A state-variable filter; `cutoff` may be a function of the sample index. */
function svf(x, cutoff, q, mode) {
  const out = new Float32Array(x.length);
  let low = 0;
  let band = 0;
  for (let n = 0; n < x.length; n++) {
    const fc = typeof cutoff === 'function' ? cutoff(n) : cutoff;
    const f = 2 * Math.sin((Math.PI * Math.min(fc, SR * 0.22)) / SR);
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
      x[n] += (Math.sin(ph) * (0.6 + 0.4 * Math.sin(TAU * rate * (n / SR))) * Math.sin(Math.PI * k) ** 1.3) / 6;
    }
  }
  return x;
}

// ── The cue. Four stretches, one per segment of the edit; each is written in
// beats from its own cut, so moving a cut in edit.mjs moves the music with it.
const music = newBus();       // harmony: pumped by the kick
const drums = newBus();
const sfx = newBus();
const rev = newBus();         // reverb send
const dly = newBus();         // delay send
const kicks = [];

const CH = {                  // chord: [bass note, arp notes]
  Dm: [38, [62, 65, 69, 74, 77]],
  Bb: [46, [58, 62, 65, 70, 74]],
  C: [48, [60, 64, 67, 72, 76]],
  F: [41, [60, 65, 69, 72, 77]],
  Gm: [43, [58, 62, 67, 70, 74]],
};
const ARP = [0, 2, 3, 2, 4, 3, 2, 1];
const sound = (bus, t, x, gain, pan = 0, reverb = 0) => {
  put(bus, t, x, gain, pan);
  if (reverb) put(rev, t, x, gain * reverb, pan);
};

/** One stretch of the film: `at(beats)` is seconds from the film's start. */
function stretch(seg) {
  const t0 = fr(seg.from);
  const beats = (seg.to - seg.from) / BEAT;
  return { t0, beats, end: fr(seg.to), at: (b) => t0 + b * B };
}
function groove(s, from, to, { openHats = false, clapOn = 1 } = {}) {
  for (let b = from; b < to - 0.01; b++) {
    kicks.push(s.at(b));
    put(drums, s.at(b), kick(), 0.82);
    if ((b - from) % 2 === clapOn) {
      const c = clap(3 + b);
      put(drums, s.at(b), c, 0.34);
      put(rev, s.at(b), c, 0.12);
    }
    if (b + 0.5 < to) put(drums, s.at(b + 0.5), hat(openHats, 100 + b), openHats ? 0.15 : 0.2, 0.25);
    if (b + 0.25 < to) put(drums, s.at(b + 0.25), hat(false, 200 + b), 0.07, -0.3);
    if (b + 0.75 < to) put(drums, s.at(b + 0.75), hat(false, 300 + b), 0.09, -0.3);
  }
}
function harmony(s, name, from, to, { arp = 0.15, bassGain = 0.3, padGain = 0.085, bright = 1 } = {}) {
  if (to - from < 0.25) return;
  const [root, notes] = CH[name];
  if (padGain) {
    const p = pad([notes[0], notes[1], notes[2]], (to - from) * B - 0.05, 1000 + 500 * bright);
    put(music, s.at(from), p, padGain * 1.6, -0.2);
    put(rev, s.at(from), p, padGain * 0.5);
  }
  for (let q = 0; q < Math.round((to - from) * 4); q++) {
    const t = s.at(from + q / 4);
    if (bassGain && q % 2 === 0) put(music, t, bass(midi(root), B / 2 - 0.05), bassGain * (q % 4 === 2 ? 1 : 0.8));
    if (arp) {
      const note = notes[ARP[q % ARP.length]];
      const p = pluck(midi(note), 0.3, bright * (q % 4 === 0 ? 1 : 0.7));
      const pan = q % 2 ? 0.45 : -0.45;
      put(music, t, p, arp * (q % 4 === 0 ? 1 : 0.72), pan);
      put(dly, t, p, arp * 0.3, -pan);
    }
  }
}
/** What leads into a cut: air rising for the last beats, a whoosh over the last
 * frames. Quieter than the hit it leads to — the cut has to be the loud moment. */
function leadIn(cut, seed, { beats = 4, gain = 0.2, roll = false } = {}) {
  const dur = Math.max(0.2, Math.min(beats * B, cut) - 0.02);
  sound(sfx, cut - dur - 0.01, riser(dur, seed), gain, 0, 0.2);
  sound(sfx, cut - 0.22, whoosh(0.4, 600, 5000, 1000, seed + 100), 0.2, seed % 2 ? 0.2 : -0.2, 0.2);
  if (roll) {
    // A roll that tightens: eighths, then sixteenths, louder into the cut.
    const hits = [2, 1.5, 1, 0.75, 0.5, 0.25];
    hits.forEach((b, i) => { const c = clap(700 + seed + i); put(drums, cut - b * B, c, 0.14 + 0.045 * i); put(rev, cut - b * B, c, 0.05); });
  }
}
/** The hit on a cut: the hammer, the thud under it, a cymbal over it. */
function strike(t, { f0 = 540, gain = 0.9, seed = 23, boomGain = 0.6, crashGain = 0.3 } = {}) {
  sound(sfx, t, clang(f0, seed), gain, 0.1, 0.45);
  sound(sfx, t, boom(gain > 0.9 ? 1.2 : 0.7, seed + 10), boomGain, 0, 0.2);
  put(drums, t, crash(seed + 20), crashGain);
}

const [A, Bs, C, E] = tl.segments.map(stretch);

// A — the problem. No groove yet: a low hum with the note that grates, a clock
// that tightens, a kick that lands off the beat.
strike(A.t0, { f0: 500, gain: 0.8, seed: 20, boomGain: 0.6, crashGain: 0.2 });
{
  const drone = pad([38, 45, 51], A.beats * B - 0.1, 520);            // D, A and the E-flat above
  put(music, A.t0, drone, 0.22);
  put(rev, A.t0, drone, 0.08);
  const steps = Math.round(A.beats * 4);
  for (let q = 2; q < steps; q++) put(drums, A.at(q / 4), hat(false, 400 + q), 0.035 + (0.11 * q) / steps, q % 2 ? 0.4 : -0.4);
  for (let q = 0; q < Math.round(A.beats * 2); q++) {
    put(music, A.at(q / 2), bass(midi(q % 8 === 7 ? 39 : 38), 0.16), 0.16 + (0.14 * q) / (A.beats * 2));
  }
  for (let b = 0; b < A.beats - 0.01; b += 4) {
    for (const off of [0, 2.5]) {
      if (b + off >= A.beats - 0.01 || (b === 0 && off === 0)) continue;
      kicks.push(A.at(b + off));
      put(drums, A.at(b + off), kick(0.9), 0.7);
    }
    if (b + 2 < A.beats) { const c = clap(40 + b); put(drums, A.at(b + 2), c, 0.26); put(rev, A.at(b + 2), c, 0.16); }
  }
}
leadIn(A.end, 52);

// B — the fix. The groove arrives on the cut and the harmony climbs.
strike(Bs.t0, { f0: 540, seed: 23 });
groove(Bs, 0, Bs.beats);
{
  // The harmony lifts where the hammer lands — the word the edit tags `strike`
  // — when that is on a beat with room either side; else half way.
  const hammer = tl.segments[1].words.find((w) => w.sfx === 'strike');
  const onBeat = hammer && hammer.at % BEAT === 0 && hammer.at / BEAT >= 2 && hammer.at / BEAT <= Bs.beats - 2;
  const turn = onBeat ? hammer.at / BEAT : Math.floor(Bs.beats / 2);
  harmony(Bs, 'Bb', 0, turn);
  harmony(Bs, 'C', turn, Bs.beats, { bright: 1.2 });
}
leadIn(Bs.end, 53);

// C — a new script. Brighter, open hats, and a roll into the logo.
strike(C.t0, { f0: 600, seed: 24 });
groove(C, 0, C.beats, { openHats: true });
{
  const third = Math.floor(C.beats / 3);
  harmony(C, 'Gm', 0, third, { bright: 1.1 });
  harmony(C, 'Bb', third, 2 * third, { bright: 1.2 });
  harmony(C, 'C', 2 * third, C.beats, { bright: 1.35 });
}
leadIn(C.end, 54, { gain: 0.23, roll: true });

// End card — the big strike, F major, bells climbing, and air back into the loop.
strike(E.t0, { f0: 500, gain: 1.0, seed: 25, boomGain: 0.7, crashGain: 0.34 });
groove(E, 0, Math.floor(E.beats), { clapOn: 1 });
harmony(E, 'F', 0, E.beats, { bright: 1.3, padGain: 0.11 });
[77, 81, 84, 89].forEach((note, i) => {
  if (0.5 + i * 0.5 < E.beats - 0.5) sound(sfx, E.at(0.5 + i * 0.5), bell(midi(note), 1.2), 0.13, -0.35 + i * 0.23, 0.7);
});
leadIn(E.end, 57, { beats: Math.min(2, E.beats - 0.5), gain: 0.15 });

// Words. Every word that pops is a key; the ones the edit tags get a sound of their own.
const tagged = {
  error: (t) => sound(sfx, t, buzz(0.14), 0.3, -0.35, 0.2),
  again: (t) => sound(sfx, t, buzz(0.3), 0.4, 0.2, 0.3),
  thud: (t) => sound(sfx, t, boom(0.6, 33), 0.4, 0, 0.2),
  paste: (t) => { sound(sfx, t, blip(520, 1040, 0.08), 0.3, 0, 0.3); sound(sfx, t - 0.1, whoosh(0.14, 900, 4200, 2400, 44), 0.22, 0.3); },
  strike: (t) => {
    sound(sfx, t, clang(640, 26), 0.6, -0.1, 0.45);
    [81, 84, 89].forEach((note, i) => sound(sfx, t + 0.06 + i * 0.055, bell(midi(note), 1.1), 0.2, -0.3 + i * 0.3, 0.6));
  },
  whip: (t) => sound(sfx, t - 0.12, whoosh(0.26, 500, 4600, 1400, 46), 0.3, -0.2, 0.2),
  chime: (t) => {
    sound(sfx, t, shimmer(0.6, 62), 0.34, 0, 0.5);
    [79, 84, 88, 91].forEach((note, i) => sound(sfx, t + i * 0.055, bell(midi(note), 1.1), 0.19, 0.3 - i * 0.2, 0.6));
  },
};
tl.segments.forEach((seg, si) => {
  if (seg.kind !== 'clip') return;
  seg.words.forEach((w, wi) => {
    const t = fr(seg.from + w.at);
    sound(sfx, t, keyClick(500 + si * 40 + wi), (w.accent ? 0.5 : 0.34) * VOICE.clicks, ((wi * 37) % 9) / 9 - 0.5);
    if (w.sfx) {
      if (!tagged[w.sfx]) throw new Error(`audio: edit.mjs tags "${w.text}" with an unknown sound "${w.sfx}"`);
      tagged[w.sfx](t);
    }
  });
  // Sounds tied to the picture: a cut inside the clip, a gesture.
  for (const mark of seg.marks) {
    if (!tagged[mark.sfx]) throw new Error(`audio: edit.mjs marks frame ${mark.at} of ${seg.clip.file} with an unknown sound "${mark.sfx}"`);
    tagged[mark.sfx](fr(seg.from + mark.at));
  }
});

// ── Effects. Each runs twice round the loop; the second lap, which starts with
// the tail of the first, is the one that is kept.
function delayLoop(send) {
  const out = newBus();
  const d = Math.round(0.75 * B * SR);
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

// ── The mix. Levels are set by measurement, so a different cut sits the same:
// the band at full strength (stretch B) at -17 dBFS, the loudest effect (the
// hammer on the logo) peaking near -4 dBFS.
const rms = (ch, from = 0, to = ch.length) => { let q = 0; for (let n = from; n < to; n++) q += ch[n] * ch[n]; return Math.sqrt(q / Math.max(1, to - from)); };
const db = (x) => 20 * Math.log10(x + 1e-9);
const fromDb = (d) => 10 ** (d / 20);
const smp = (t) => Math.max(0, Math.min(N, Math.round(t * SR)));

const bed = newBus();
for (let c = 0; c < 2; c++) {
  for (let n = 0; n < N; n++) bed[c][n] = (music[c][n] + delayed[c][n] * 0.9) * pump[n] + drums[c][n] * 0.95 + wet[c][n] * 0.8;
}
const BED_GAIN = fromDb(-17) / rms(bed[0], smp(Bs.t0), smp(Bs.end));
let sfxPeak = 0;
for (let n = 0; n < N; n++) sfxPeak = Math.max(sfxPeak, Math.abs(sfx[0][n]), Math.abs(sfx[1][n]));
const SFX_GAIN = fromDb(-4) / sfxPeak;

// The band, and everything that is an effect (the designed ones, then the
// clips' own): two buses, because the voice pushes each down by its own amount.
const band = newBus();
const effects = newBus();
for (let c = 0; c < 2; c++) for (let n = 0; n < N; n++) { band[c][n] = bed[c][n] * BED_GAIN; effects[c][n] = sfx[c][n] * SFX_GAIN; }
const cue = newBus();
for (let c = 0; c < 2; c++) for (let n = 0; n < N; n++) cue[c][n] = band[c][n] + effects[c][n];
ensureDirs();
writeWav(paths.music, cue.map((ch) => ch.map((v) => v * 0.7)), SR);

// ── The clips' own sound. Kept only when it is effects: hits and sparks have
// transients and no pitch; a voice (or a tune) is pitched for most of its
// length; hiss is neither and never peaks. Anything else stays muted.
function judge(mono) {
  const level = rms(mono);
  let peak = 0;
  for (let n = 0; n < mono.length; n++) peak = Math.max(peak, Math.abs(mono[n]));
  const stats = { rmsDb: +db(level).toFixed(1), crestDb: +(db(peak) - db(level)).toFixed(1), pitched: 0, active: 0 };
  if (level < fromDb(-55)) return { keep: false, why: 'it is silent', stats };
  // 16 kHz, 40 ms windows every 20 ms. A window is "pitched" when it repeats
  // itself at the period of a voice or a tune (75–400 Hz) and at no shorter
  // one: ringing metal repeats too, but faster, and so at every multiple.
  const low = svf(svf(mono, 3400, 0.7, 'low'), 3400, 0.7, 'low');
  const x = new Float32Array(Math.floor(low.length / 3));
  for (let n = 0; n < x.length; n++) x[n] = low[n * 3];
  const win = 640;
  const hop = 320;
  const floor = Math.max(fromDb(-48), level * fromDb(-18));
  let active = 0;
  let pitched = 0;
  let windows = 0;
  const corr = (s, lag) => {
    let num = 0;
    let d1 = 0;
    let d2 = 0;
    for (let n = 0; n + lag < win; n++) { num += x[s + n] * x[s + n + lag]; d1 += x[s + n] ** 2; d2 += x[s + n + lag] ** 2; }
    return num / (Math.sqrt(d1 * d2) + 1e-12);
  };
  for (let s = 0; s + win <= x.length; s += hop) {
    windows++;
    let e = 0;
    for (let n = 0; n < win; n++) e += x[s + n] * x[s + n];
    if (Math.sqrt(e / win) < floor) continue;
    active++;
    let best = 0;
    for (let lag = 40; lag <= 213; lag++) best = Math.max(best, corr(s, lag));
    if (best <= 0.62) continue;
    let shorter = 0;
    for (let lag = 6; lag < 40; lag++) shorter = Math.max(shorter, corr(s, lag));
    if (shorter < 0.9 * best) pitched++;
  }
  stats.active = +(active / Math.max(1, windows)).toFixed(2);
  stats.pitched = +(pitched / Math.max(1, active)).toFixed(2);
  if (stats.pitched >= 0.3) return { keep: false, why: `${Math.round(stats.pitched * 100)}% of it is pitched — a voice or a tune, not effects`, stats };
  if (stats.crestDb < 11) return { keep: false, why: `it never peaks (crest ${stats.crestDb} dB) — steady noise, not hits`, stats };
  return { keep: true, why: `transients, ${Math.round(stats.pitched * 100)}% pitched, crest ${stats.crestDb} dB`, stats };
}

requireClips();
const decisions = [];
tl.segments.forEach((seg, i) => {
  if (seg.kind !== 'clip') return;
  const clip = CLIPS[i];
  const file = paths.clip(i);
  const hasAudio = ffprobe(file).streams.some((s) => s.codec_type === 'audio');
  const entry = { clip: clip.file, setting: clip.audio, kept: false, why: '' };
  decisions.push(entry);
  if (!hasAudio) { entry.why = 'the clip has no sound'; return; }
  if (clip.audio === 'mute') { entry.why = 'muted in edit.mjs'; return; }
  const wav = join(paths.work, `clip${i + 1}.wav`);
  ffmpeg(['-i', file, '-vn', '-af', `atrim=start=${clip.in / FPS}:duration=${clip.frames / FPS},asetpts=PTS-STARTPTS`, '-ar', String(SR), '-ac', '2', '-c:a', 'pcm_s16le', wav]);
  const { channels } = readWav(wav);
  const mono = new Float32Array(channels[0].length);
  for (let n = 0; n < mono.length; n++) mono[n] = (channels[0][n] + (channels[1] ?? channels[0])[n]) / 2;
  const verdict = judge(mono);
  entry.stats = verdict.stats;
  entry.judged = verdict.why;
  if (clip.audio === 'auto' && !verdict.keep) { entry.why = verdict.why; return; }
  // Under the music: no lows (the kick and bass own them), at clip.gainDb
  // against the band in this stretch, never turned up by more than 12 dB.
  const from = smp(fr(seg.from));
  const to = smp(fr(seg.to));
  const bedLevel = rms(cue[0], from, to);
  const shaped = channels.slice(0, 2).map((ch) => fadeEnds(svf(ch, 140, 0.7, 'high'), 10));
  const own = Math.max(rms(shaped[0]), 1e-6);
  const gain = Math.min(fromDb(12), (bedLevel * fromDb(clip.gainDb)) / own);
  for (let c = 0; c < 2; c++) {
    const src = shaped[c] ?? shaped[0];
    for (let n = 0; n < src.length && from + n < to; n++) effects[c][from + n] += src[n] * gain;
  }
  entry.kept = true;
  entry.why = clip.audio === 'keep' ? `kept in edit.mjs (${verdict.why})` : verdict.why;
  entry.gainDb = +db(gain).toFixed(1);
});

// ── The voice. One take (voice.mjs), cleaned and evened out, cut into the
// sentences the edit places, each put where its anchored word meets the picture.
if (!existsSync(takeAudio)) { console.error(`audio: ${takeAudio} is missing — run voice.mjs`); process.exit(1); }
const voiceWav = join(paths.work, 'voice.wav');
// No rumble, the quiet ends of sentences brought up toward the rest (a voice
// falls 6–9 dB on its last word), a little presence to stand over the band.
ffmpeg(['-i', takeAudio, '-af', 'highpass=f=85,acompressor=threshold=-32dB:ratio=3.5:attack=5:release=140:knee=6,equalizer=f=3200:t=q:w=1.1:g=2.5', '-ar', String(SR), '-ac', '1', '-c:a', 'pcm_s16le', voiceWav]);
const take = readWav(voiceWav).channels[0];
const voice = new Float32Array(N);
const speaking = new Uint8Array(N);                 // 1 where a word is being said
for (const piece of tl.voice) {
  const a = smp(piece.from);
  const cut = fadeEnds(take.slice(a, Math.min(take.length, Math.round(piece.to * SR))), 12);
  const i0 = Math.round(piece.film * SR);
  for (let n = 0; n < cut.length && i0 + n < N; n++) if (i0 + n >= 0) voice[i0 + n] += cut[n];
  for (let n = smp(piece.says[0]); n < smp(piece.says[1]); n++) speaking[n] = 1;
}
const during = (x, mask) => { let q = 0; let k = 0; for (let n = 0; n < N; n++) if (mask[n]) { q += x[n] * x[n]; k++; } return Math.sqrt(q / Math.max(1, k)); };
const VOICE_GAIN = fromDb(VOICE.levelDb) / during(voice, speaking);
for (let n = 0; n < N; n++) voice[n] *= VOICE_GAIN;
// The band and the effects step down while the voice speaks: down over 60 ms,
// starting just before the word, back up over 280 ms after it.
const duck = new Float32Array(N);                   // 0 = nobody speaking … 1 = speaking
{
  const lead = Math.round(0.05 * SR);
  const down = Math.round(0.06 * SR);
  const up = Math.round(0.28 * SR);
  for (const piece of tl.voice) {
    const a = smp(piece.says[0]) - lead;
    const b = smp(piece.says[1]) + Math.round(0.04 * SR);
    for (let n = a - down; n < b + up; n++) {
      if (n < 0 || n >= N) continue;
      const k = n < a ? (n - (a - down)) / down : n < b ? 1 : 1 - (n - b) / up;
      duck[n] = Math.max(duck[n], 0.5 - 0.5 * Math.cos(Math.PI * k));
    }
  }
}
const mix = newBus();
for (let c = 0; c < 2; c++) {
  for (let n = 0; n < N; n++) {
    mix[c][n] = band[c][n] * fromDb(VOICE.duckDb * duck[n]) + effects[c][n] * fromDb(VOICE.duckSfxDb * duck[n]) + voice[n] * Math.SQRT1_2;
  }
}
// How far the voice stands over everything else, sentence by sentence and for
// its hardest word (the same samples, before the master).
const rest = new Float32Array(N);
for (let n = 0; n < N; n++) rest[n] = mix[0][n] - voice[n] * Math.SQRT1_2;
const over = (a, b) => +(db(rms(voice, a, b) * Math.SQRT1_2) - db(rms(rest, a, b))).toFixed(1);
const spoken = tl.voice.map((piece) => ({ text: piece.text, from: +piece.says[0].toFixed(2), to: +piece.says[1].toFixed(2), overRestDb: over(smp(piece.says[0]), smp(piece.says[1])) }));
const hardest = tl.segments.filter((seg) => seg.kind === 'clip').flatMap((seg) => {
  const words = seg.words;
  return words.map((w, i) => {
    const a = smp(fr(seg.from + w.at));
    const b = Math.max(a + Math.round(0.08 * SR), smp(fr(seg.from + w.at) + (w.end - w.start)));
    return { word: w.text, clip: seg.clip.file, overRestDb: over(a, b) };
  });
}).sort((x, y) => x.overRestDb - y.overRestDb);

// ── The master: gain to the target loudness, a look-ahead limiter under the
// ceiling, measured with ffmpeg's EBU R128 meter until it reads -14 LUFS.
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
let gain = 1;
let mastered = mix;
let read = null;
for (let pass = 0; pass < 8; pass++) {
  mastered = limit(mix, gain);
  writeWav(paths.master, mastered, SR);
  read = loudness(paths.master);
  if (!Number.isFinite(read.lufs)) { console.error('audio: could not measure loudness (is ffmpeg installed?)'); process.exit(1); }
  if (Math.abs(read.lufs - TARGET_LUFS) < 0.05) break;
  gain *= 10 ** ((TARGET_LUFS - read.lufs) / 20);
}

// A hit on every cut. A peak proves nothing — every kick has one — so the hit is
// judged as it is heard: the 200 ms that start on the cut, in the band and the
// effects as they go to the master (the voice left out), against the 400 ms
// that lead into it and against what an ordinary beat of the film starts with.
const bandAndEffects = new Float32Array(N);
for (let n = 0; n < N; n++) {
  bandAndEffects[n] = (band[0][n] + band[1][n]) / 2 * fromDb(VOICE.duckDb * duck[n]) + (effects[0][n] + effects[1][n]) / 2 * fromDb(VOICE.duckSfxDb * duck[n]);
}
const span = (t0, seconds) => {                     // RMS from t0, round the loop when it runs off either end
  let q = 0;
  const a = Math.round(t0 * SR);
  const len = Math.round(seconds * SR);
  for (let n = 0; n < len; n++) { const v = bandAndEffects[(((a + n) % N) + N) % N]; q += v * v; }
  return Math.sqrt(q / len);
};
const beatStarts = [];
for (let f = 0; f + BEAT <= tl.frames; f += BEAT) if (f !== 0 && !tl.cuts.includes(f)) beatStarts.push(db(span(fr(f), 0.2)));
beatStarts.sort((x, y) => x - y);
const ordinary = beatStarts[Math.floor(beatStarts.length / 2)];
const hits = [0, ...tl.cuts].map((frame) => {
  const a = smp(fr(frame));
  let pk = 0;
  for (let n = a; n < Math.min(N, a + 0.06 * SR); n++) pk = Math.max(pk, Math.abs(mastered[0][n]), Math.abs(mastered[1][n]));
  const level = db(span(fr(frame), 0.2));
  return {
    frame, peakDb: +db(pk).toFixed(1),
    overLeadInDb: +(level - db(span(fr(frame) - 0.4, 0.4))).toFixed(1),
    overBeatDb: +(level - ordinary).toFixed(1),
    louderBeats: beatStarts.filter((v) => v > level).length,
  };
});

const report = {
  seconds: N / SR, bpm: BPM, lufs: read.lufs, truePeakDb: read.peak, lra: read.lra,
  cuts: tl.cuts, hits, beats: beatStarts.length, clips: decisions,
  voice: {
    service: VOICE.service, name: VOICE.voiceName, model: VOICE.model, gainDb: +db(VOICE_GAIN).toFixed(1),
    duckDb: VOICE.duckDb, duckSfxDb: VOICE.duckSfxDb, spoken, hardestWords: hardest.slice(0, 4),
  },
};
writeFileSync(paths.audioReport, JSON.stringify(report, null, 2));
for (const d of decisions) console.log(`audio: ${d.clip} — ${d.kept ? `its own sound is kept at ${d.gainDb} dB` : 'muted'}: ${d.why}`);
for (const sp of spoken) console.log(`audio: voice ${sp.from.toFixed(2)}–${sp.to.toFixed(2)} s "${sp.text}" — ${sp.overRestDb} dB over everything else`);
console.log(`audio: the voice's hardest words — ${hardest.slice(0, 4).map((h) => `${h.word} ${h.overRestDb} dB`).join(', ')}`);
for (const h of hits) console.log(`audio: hit on frame ${h.frame} — ${h.overLeadInDb} dB over its lead-in, ${h.overBeatDb} dB over an ordinary beat (${h.louderBeats} of ${beatStarts.length} beats start louder)`);
console.log(`audio: wrote master.wav — ${(N / SR).toFixed(3)} s, ${read.lufs.toFixed(1)} LUFS integrated, true peak ${read.peak.toFixed(1)} dBFS, LRA ${read.lra.toFixed(1)} LU`);
if (!existsSync(paths.master)) process.exit(1);
