/**
 * The sound a scene asks for (window.CUES), synthesised.
 *
 * Every sample here is computed: oscillators, a seeded noise generator and a
 * few one-pole filters. No recording, sample pack, loop or library music is
 * read, so there is nothing to license and nothing a platform can claim
 * (assets/<video>/AUDIO_LICENSE.md says so for each video). The same cues
 * give the same samples on every run.
 *
 * Cues: { k, t } with t in seconds of the video.
 *   scratch          a record scratch (a "record" played by a hand's back-and-forth)
 *   impact [soft]    a low hit
 *   key / click      a typed key, a pressed button
 *   whoosh           a short air sweep
 *   blip { n }       one note of a rising scale, the nth
 *   chime            a small arpeggio
 *   music { bpm, beats, drop }   a short beat from t for `beats` beats; the
 *                    section after beat `drop` is the outro; one last stab
 *                    lands on beat `beats`
 *
 * synth(cues, duration) returns a 32-bit float stereo WAV at 48 kHz.
 */
const SR = 48000;

let seed = 1;
const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 2 ** 31 - 1; };

const TAU = 2 * Math.PI;
const env = (x, attack, decay) => (x < 0 ? 0 : x < attack ? x / attack : Math.exp(-(x - attack) / decay));
const note = (semitonesFromA4) => 440 * 2 ** (semitonesFromA4 / 12);

/** A band-limited saw: the first harmonics that stay under 9 kHz, at 1/n. */
function saw(freq, x) {
  let y = 0;
  const top = Math.min(14, Math.floor(9000 / freq));
  for (let n = 1; n <= top; n++) y += Math.sin(TAU * freq * n * x) / n;
  return y * 0.6;
}

class Mix {
  constructor(duration) {
    this.n = Math.ceil(duration * SR);
    this.sfxL = new Float32Array(this.n); this.sfxR = new Float32Array(this.n);
    // The beat in two parts: the kick, and what ducks under it and under the effects.
    this.drumL = new Float32Array(this.n); this.drumR = new Float32Array(this.n);
    this.bedL = new Float32Array(this.n); this.bedR = new Float32Array(this.n);
    this.kicks = []; this.ducks = [];
  }

  /** Adds fn(x) → sample (or [l, r]) from second t for len seconds. */
  add(bus, t, len, fn, pan = 0) {
    const L = this[bus + 'L'], R = this[bus + 'R'];
    const s0 = Math.round(t * SR), count = Math.round(len * SR);
    for (let i = 0; i < count; i++) {
      const s = s0 + i;
      if (s < 0 || s >= this.n) continue;
      const y = fn(i / SR);
      if (Array.isArray(y)) { L[s] += y[0]; R[s] += y[1]; } else { L[s] += y * (1 - pan); R[s] += y * (1 + pan); }
    }
  }
}

/* ── effects ─────────────────────────────────────────────────────────────── */

// The "record" a scratch drags: a chord of saws under filtered noise, 1.5 s of it.
let RECORD = null;
function record() {
  if (RECORD) return RECORD;
  const n = Math.round(1.5 * SR);
  RECORD = new Float32Array(n);
  let lp = 0;
  for (let i = 0; i < n; i++) {
    const x = i / SR;
    lp += 0.25 * (rnd() - lp);
    RECORD[i] = 0.5 * (saw(110, x) + saw(164.81, x) + 0.8 * saw(220, x)) / 2.2 + 0.75 * lp;
  }
  return RECORD;
}

function scratch(mix, t) {
  const table = record();
  // The hand: a push, a pull back, a longer push. Speed is in multiples of
  // normal play; negative is backwards.
  const speed = (x) => {
    if (x < 0.09) return 5.5 * Math.sin(Math.PI * x / 0.09);
    if (x < 0.17) return -4.5 * Math.sin(Math.PI * (x - 0.09) / 0.08);
    if (x < 0.33) return 7 * Math.sin(Math.PI * (x - 0.17) / 0.16) ** 0.7;
    return 0;
  };
  let pos = 0.4 * SR;
  mix.add('sfx', t, 0.33, (x) => {
    const v = speed(x);
    pos += v;
    const i = Math.floor(pos), f = pos - i;
    const a = table[((i % table.length) + table.length) % table.length];
    const b = table[(((i + 1) % table.length) + table.length) % table.length];
    return 0.62 * Math.min(1, Math.abs(v) / 1.6) ** 0.8 * (a + (b - a) * f);
  });
}

function impact(mix, t, soft) {
  const g = soft ? 0.5 : 0.8;
  mix.add('sfx', t, 1.0, (x) => {
    const phase = TAU * (40 * x + 120 * (1 - Math.exp(-x * 24)) / 24);
    return g * (0.95 * Math.sin(phase) * env(x, 0.002, 0.26) + 0.4 * rnd() * env(x, 0.001, 0.04));
  });
  mix.ducks.push({ t, depth: 0.4, decay: 0.2 });
}

function key(mix, t) {
  const pan = rnd() * 0.35, f = 2100 + 500 * rnd();
  mix.add('sfx', t, 0.035, (x) => 0.2 * rnd() * env(x, 0.0004, 0.005) + 0.1 * Math.sin(TAU * f * x) * env(x, 0.0004, 0.004), pan);
}

function click(mix, t) {
  mix.add('sfx', t, 0.05, (x) => 0.4 * Math.sin(TAU * 1500 * x) * env(x, 0.0005, 0.008) + 0.22 * rnd() * env(x, 0.0004, 0.004));
  mix.add('sfx', t + 0.07, 0.05, (x) => 0.3 * Math.sin(TAU * 1050 * x) * env(x, 0.0005, 0.01));
}

function whoosh(mix, t) {
  // Noise through a band-pass whose centre climbs.
  let low = 0, band = 0;
  mix.add('sfx', t, 0.34, (x) => {
    const p = x / 0.34, cutoff = 500 + 5200 * p * p;
    const f = 2 * Math.sin(Math.PI * cutoff / SR);
    low += f * band; band += f * (rnd() - low - 0.6 * band);
    return 0.5 * band * Math.sin(Math.PI * p) ** 1.5;
  });
}

// A minor pentatonic from A5, one note a file.
const SCALE = [12, 15, 17, 19, 22, 24, 27, 29];
function blip(mix, t, n) {
  const f = note(SCALE[n % SCALE.length]);
  mix.add('sfx', t, 0.2, (x) => 0.26 * (Math.sin(TAU * f * x) + 0.35 * Math.sin(2 * TAU * f * x)) * env(x, 0.002, 0.045), ((n % 2) - 0.5) * 0.3);
  mix.ducks.push({ t, depth: 0.22, decay: 0.09 });
}

function chime(mix, t) {
  [12, 15, 19, 24].forEach((st, i) => {
    const f = note(st), at = i * 0.045;
    mix.add('sfx', t + at, 0.9, (x) => 0.2 * (Math.sin(TAU * f * x) + 0.25 * Math.sin(3 * TAU * f * x)) * env(x, 0.003, 0.24), (i - 1.5) * 0.18);
  });
  mix.ducks.push({ t, depth: 0.35, decay: 0.25 });
}

/* ── the beat ────────────────────────────────────────────────────────────── */

function music(mix, cue) {
  const beat = 60 / cue.bpm, at = (b) => cue.t + b * beat;
  const { beats, drop } = cue;

  const kick = (b, g = 1) => {
    mix.kicks.push(at(b));
    mix.add('drum', at(b), 0.3, (x) => {
      const phase = TAU * (46 * x + 95 * (1 - Math.exp(-x * 38)) / 38);
      return g * (0.8 * Math.sin(phase) * env(x, 0.001, 0.11) + 0.16 * rnd() * env(x, 0.0005, 0.004));
    });
  };
  const clap = (b, g = 1) => {
    // Noise between about 600 Hz and 4 kHz, in three quick bursts.
    let lp = 0, low = 0;
    mix.add('bed', at(b), 0.22, (x) => {
      lp += 0.42 * (rnd() - lp); low += 0.08 * (lp - low);
      const e = env(x, 0.001, 0.012) + env(x - 0.011, 0.001, 0.012) + 1.2 * env(x - 0.022, 0.001, 0.07);
      return g * 0.7 * (lp - low) * e;
    }, 0.08);
  };
  const hat = (b, g) => {
    let prev = 0;
    mix.add('bed', at(b), 0.06, (x) => { const noise = rnd(), y = noise - prev; prev = noise; return g * y * env(x, 0.0005, 0.014); }, 0.25);
  };
  // Root of each beat: A for the first bar, F and G through the second, A after the drop.
  const root = (b) => (b >= drop || b < 4 ? -24 : b < 6 ? -28 : -26);
  const bass = (b) => {
    const f = note(root(b));
    mix.add('bed', at(b), 0.21, (x) => 0.32 * (0.8 * Math.sin(TAU * f * x) + 0.55 * saw(f * 2, x) * env(x, 0.002, 0.07)) * env(x, 0.004, 0.11) * (x > 0.17 ? (0.21 - x) / 0.04 : 1));
  };
  const chord = (b) => (b >= drop || b < 4 ? [-12, -9, -5, 0] : b < 6 ? [-16, -12, -9, -4] : [-14, -10, -7, -2]);
  const stab = (b, decay = 0.1, g = 1) => {
    chord(b).forEach((st) => {
      const f = note(st);
      mix.add('bed', at(b), Math.min(1.6, decay * 7), (x) => {
        const e = g * 0.085 * env(x, 0.003, decay);
        return [e * saw(f * 0.997, x), e * saw(f * 1.003, x)];
      });
    });
  };

  for (let b = 0; b < beats; b++) {
    const outro = b >= drop;
    kick(b, outro ? 0.9 : 1);
    if (b % 2 === 1) clap(b, outro ? 0.8 : 1);
    hat(b + 0.5, 0.2);
    if (!outro) { hat(b + 0.25, 0.07); hat(b + 0.75, 0.09); }
    bass(b + 0.5);
  }
  // Stabs: a syncopated figure through the two bars, one long chord on the
  // drop, and a short one to end on.
  for (let bar = 0; bar < drop; bar += 4) [0, 0.75, 1.5, 2.5, 3.25].forEach((o) => stab(bar + o));
  stab(drop, 0.42, 1.5);
  stab(drop + 1.5, 0.1, 0.8);
  kick(beats, 1);
  stab(beats, 0.07, 1.3);

  // A rise of noise into the drop.
  let lp = 0;
  mix.add('bed', at(drop - 1.5), 1.5 * beat, (x) => { const p = x / (1.5 * beat); lp += (0.05 + 0.5 * p) * (rnd() - lp); return 0.2 * lp * p * p; });
}

/* ── render ──────────────────────────────────────────────────────────────── */

function synth(cues, duration) {
  seed = 1; RECORD = null;
  const mix = new Mix(duration);
  for (const c of cues) {
    if (c.k === 'scratch') scratch(mix, c.t);
    else if (c.k === 'impact') impact(mix, c.t, !!c.soft);
    else if (c.k === 'key') key(mix, c.t);
    else if (c.k === 'click') click(mix, c.t);
    else if (c.k === 'whoosh') whoosh(mix, c.t);
    else if (c.k === 'blip') blip(mix, c.t, c.n || 0);
    else if (c.k === 'chime') chime(mix, c.t);
    else if (c.k === 'music') music(mix, c);
    else throw new Error('unknown cue: ' + c.k);
  }

  // The bed ducks under each kick (the pump) and under the effects, so the
  // file blips and the hits read over it.
  const kicks = mix.kicks.sort((a, b) => a - b), ducks = mix.ducks.sort((a, b) => a.t - b.t);
  const out = Buffer.alloc(44 + mix.n * 8);
  out.write('RIFF', 0); out.writeUInt32LE(36 + mix.n * 8, 4); out.write('WAVEfmt ', 8);
  out.writeUInt32LE(16, 16); out.writeUInt16LE(3, 20); out.writeUInt16LE(2, 22);
  out.writeUInt32LE(SR, 24); out.writeUInt32LE(SR * 8, 28); out.writeUInt16LE(8, 32); out.writeUInt16LE(32, 34);
  out.write('data', 36); out.writeUInt32LE(mix.n * 8, 40);
  const tail = Math.round(0.06 * SR);
  let ki = 0, di = 0;
  for (let i = 0; i < mix.n; i++) {
    const t = i / SR;
    while (ki + 1 < kicks.length && kicks[ki + 1] <= t) ki++;
    while (di + 1 < ducks.length && ducks[di + 1].t <= t) di++;
    let bed = 0.78;
    if (kicks.length && t >= kicks[ki]) bed *= 1 - 0.55 * Math.exp(-(t - kicks[ki]) / 0.085);
    if (ducks.length && t >= ducks[di].t) bed *= 1 - ducks[di].depth * Math.exp(-(t - ducks[di].t) / ducks[di].decay);
    const fade = i > mix.n - tail ? (mix.n - i) / tail : 1;
    const l = mix.sfxL[i] + 0.78 * mix.drumL[i] + bed * mix.bedL[i];
    const r = mix.sfxR[i] + 0.78 * mix.drumR[i] + bed * mix.bedR[i];
    out.writeFloatLE(Math.tanh(l * 0.9) * fade, 44 + i * 8);
    out.writeFloatLE(Math.tanh(r * 0.9) * fade, 48 + i * 8);
  }
  return out;
}

module.exports = { synth, SR };
