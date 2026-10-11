/**
 * Synthesises the sound design to public/sfx.wav — no samples, no music
 * library, nothing to license. Deterministic: same code, same file.
 *
 * Every cue reads the same timings as the picture (src/beats.ts and
 * src/cues.ts), so a retimed beat moves its sound with it. Run with
 * `npm run sfx` after changing timings.
 */
import fs from 'node:fs';
import path from 'node:path';
import {T} from '../src/beats';
import {VIDEO} from '../src/brand';
import {BUTTON_LIT, KEY_TIMES, LINE_START, PACK_GRID, freeAt, pipAt, rowAt, tokenAt} from '../src/cues';
import {COPY} from '../src/config';

const SR = 48000;
const LEN = Math.round((VIDEO.durationInFrames / VIDEO.fps) * SR);
const sec = (frame: number) => frame / VIDEO.fps;

// ── Buses ────────────────────────────────────────────────────────────────
const dryL = new Float32Array(LEN);
const dryR = new Float32Array(LEN);
const send = new Float32Array(LEN); // mono into the room

// Deterministic noise.
let seed = 0x2f6e2b1;
const rnd = () => {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 4294967296;
};
const noise = () => rnd() * 2 - 1;

type Place = {gain?: number; pan?: number | ((p: number) => number); room?: number};

/**
 * Remotion (4.0.527) encodes the AAC track on its own and stream-copies it
 * into the MP4, which drops the encoder's priming information: in a player
 * every sound starts 2112 samples (44 ms) after where it sits in this file.
 * Measured on out/rpforge-launch.mp4 — re-measure if Remotion is upgraded.
 * Cues are written that much early so they land on their frames; a cue at
 * 0 s stays whole rather than losing its attack.
 */
const AAC_PRIMING = 2112;

/** Mix a mono buffer in at `start` seconds, equal-power panned. */
const put = (start: number, buf: Float32Array, {gain = 1, pan = 0, room = 0.12}: Place = {}) => {
  const i0 = Math.max(0, Math.round(start * SR) - AAC_PRIMING);
  for (let i = 0; i < buf.length; i++) {
    const j = i0 + i;
    if (j < 0 || j >= LEN) continue;
    const p = typeof pan === 'function' ? pan(i / buf.length) : pan;
    const a = ((Math.max(-1, Math.min(1, p)) + 1) * Math.PI) / 4;
    const x = buf[i] * gain;
    dryL[j] += x * Math.cos(a);
    dryR[j] += x * Math.sin(a);
    send[j] += x * room;
  }
};

// ── DSP ─────────────────────────────────────────────────────────────────
class Biquad {
  private b0 = 1;
  private b1 = 0;
  private b2 = 0;
  private a1 = 0;
  private a2 = 0;
  private x1 = 0;
  private x2 = 0;
  private y1 = 0;
  private y2 = 0;
  constructor(type?: 'lp' | 'hp' | 'bp', f?: number, q?: number) {
    if (type && f && q) this.set(type, f, q);
  }
  set(type: 'lp' | 'hp' | 'bp', f: number, q: number) {
    const w = (2 * Math.PI * Math.min(f, SR * 0.45)) / SR;
    const c = Math.cos(w);
    const al = Math.sin(w) / (2 * q);
    const a0 = 1 + al;
    let b0: number, b1: number, b2: number;
    if (type === 'lp') [b0, b1, b2] = [(1 - c) / 2, 1 - c, (1 - c) / 2];
    else if (type === 'hp') [b0, b1, b2] = [(1 + c) / 2, -(1 + c), (1 + c) / 2];
    else [b0, b1, b2] = [al, 0, -al];
    this.b0 = b0 / a0;
    this.b1 = b1 / a0;
    this.b2 = b2 / a0;
    this.a1 = (-2 * c) / a0;
    this.a2 = (1 - al) / a0;
    return this;
  }
  run(x: number) {
    const y = this.b0 * x + this.b1 * this.x1 + this.b2 * this.x2 - this.a1 * this.y1 - this.a2 * this.y2;
    this.x2 = this.x1;
    this.x1 = x;
    this.y2 = this.y1;
    this.y1 = y;
    return y;
  }
}

const buf = (seconds: number) => new Float32Array(Math.round(seconds * SR));
const env = (t: number, attack: number, decay: number) =>
  t < attack ? t / attack : Math.exp(-(t - attack) / decay);

// ── Voices ──────────────────────────────────────────────────────────────

/** A key on a low-profile keyboard: a filtered tick over a small body. */
const key = () => {
  const out = buf(0.07);
  const bp = new Biquad('bp', 2400 + rnd() * 1600, 1.3);
  const lp = new Biquad('lp', 6500, 0.7);
  const hp = new Biquad('hp', 160, 0.7);
  const body = 240 + rnd() * 90;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    const tick = bp.run(noise()) * env(t, 0.0004, 0.005);
    const thock = Math.sin(2 * Math.PI * body * t) * env(t, 0.001, 0.009);
    out[i] = hp.run(lp.run(tick * 2.2 + thock * 0.45));
  }
  return out;
};

/** Mouse click: press and release, a few milliseconds of bright transient. */
const click = () => {
  const out = buf(0.12);
  const hp = new Biquad('hp', 2200, 0.8);
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    const press = (hp.run(noise()) * 0.9 + Math.sin(2 * Math.PI * 1500 * t) * 0.5) * env(t, 0.0003, 0.004);
    const rt = t - 0.055;
    const release = rt > 0 ? Math.sin(2 * Math.PI * 1900 * rt) * 0.35 * env(rt, 0.0003, 0.003) : 0;
    out[i] = press + release;
  }
  return out;
};

/** A soft glassy tick — sine plus a little second harmonic. */
const tick = (freq: number, decay = 0.05) => {
  const out = buf(decay * 6);
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    out[i] = (Math.sin(2 * Math.PI * freq * t) + 0.25 * Math.sin(4 * Math.PI * freq * t)) * env(t, 0.0015, decay);
  }
  return out;
};

/** A rounded pop — pitch glides up as it decays. */
const pop = (from = 320, to = 980, decay = 0.05) => {
  const out = buf(decay * 6);
  let ph = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    const f = to + (from - to) * Math.exp(-t / 0.018);
    ph += (2 * Math.PI * f) / SR;
    out[i] = Math.sin(ph) * env(t, 0.002, decay);
  }
  return out;
};

/** Bell-ish chime: a few partials per note, upper ones dying first. */
const chime = (notes: number[], spacing = 0.075, decay = 0.6) => {
  const out = buf(spacing * notes.length + decay * 5);
  notes.forEach((f, n) => {
    const i0 = Math.round(n * spacing * SR);
    for (let i = i0; i < out.length; i++) {
      const t = (i - i0) / SR;
      out[i] +=
        (Math.sin(2 * Math.PI * f * t) * env(t, 0.002, decay) +
          0.32 * Math.sin(2 * Math.PI * f * 2.005 * t) * env(t, 0.002, decay * 0.45) +
          0.1 * Math.sin(2 * Math.PI * f * 3.01 * t) * env(t, 0.002, decay * 0.25)) /
        1.4;
    }
  });
  return out;
};

/** A body hit: a sine falling in pitch plus a short soft transient. */
const thump = (f0 = 120, f1 = 52, decay = 0.16, snap = 0.5) => {
  const out = buf(decay * 6);
  const lp = new Biquad('lp', 1800, 0.7);
  let ph = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    const f = f1 + (f0 - f1) * Math.exp(-t / 0.035);
    ph += (2 * Math.PI * f) / SR;
    out[i] = Math.sin(ph) * env(t, 0.0015, decay) + snap * lp.run(noise()) * env(t, 0.0005, 0.006);
  }
  return out;
};

/** Air moving past the lens: band-passed noise sweeping between two pitches. */
const whoosh = (dur: number, f0: number, f1: number, q = 0.9, shape = 1.6) => {
  const out = buf(dur);
  const bp = new Biquad();
  const lp = new Biquad('lp', 7000, 0.7);
  for (let i = 0; i < out.length; i++) {
    const p = i / out.length;
    if (i % 32 === 0) bp.set('bp', f0 * Math.pow(f1 / f0, p), q);
    // Fast swell, longer tail.
    const e = Math.pow(Math.sin(Math.PI * Math.pow(p, 0.7)), shape);
    out[i] = lp.run(bp.run(noise())) * e * 2.2;
  }
  return out;
};

/** Rising tension into the dive: noise and a sine climbing together. */
const riser = (dur: number) => {
  const out = buf(dur);
  const bp = new Biquad();
  let ph = 0;
  for (let i = 0; i < out.length; i++) {
    const p = i / out.length;
    if (i % 32 === 0) bp.set('bp', 500 * Math.pow(7, p), 1.1);
    ph += (2 * Math.PI * (110 * Math.pow(4, p))) / SR;
    out[i] = (bp.run(noise()) * 1.8 + Math.sin(ph) * 0.18) * Math.pow(p, 2.2);
  }
  return out;
};

/** The forge: a struck anvil — inharmonic partials with slow beating. */
const anvil = (f = 1240) => {
  const out = buf(1.8);
  const partials = [
    [1, 1.0, 0.62],
    [1.0028, 0.22, 0.55],
    [2.76, 0.5, 0.36],
    [5.4, 0.28, 0.2],
    [8.93, 0.16, 0.12],
    [13.3, 0.08, 0.07],
  ];
  const bp = new Biquad('bp', 4200, 1.5);
  for (let i = 0; i < out.length; i++) {
    const t = i / SR;
    let s = 0;
    for (const [r, a, d] of partials) s += a * Math.sin(2 * Math.PI * f * r * t) * env(t, 0.0008, d);
    out[i] = s * 0.42 + bp.run(noise()) * env(t, 0.0004, 0.004) * 0.9;
  }
  return out;
};

/** A long soft breath of low noise — the rack focus. */
const swell = (dur: number) => {
  const out = buf(dur);
  const lp = new Biquad();
  for (let i = 0; i < out.length; i++) {
    const p = i / out.length;
    if (i % 32 === 0) lp.set('lp', 300 + 1600 * Math.sin(Math.PI * p), 0.8);
    out[i] = lp.run(noise()) * Math.pow(Math.sin(Math.PI * p), 1.4) * 1.6;
  }
  return out;
};

// ── Cue sheet ───────────────────────────────────────────────────────────
const hookEnd = T.hookToken;

// Beat 1 — the hook lands with weight from the first frame.
put(0, thump(96, 46, 0.3, 0.25), {gain: 0.7, room: 0.04});
put(sec(T.hookLead + 2), whoosh(0.32, 380, 1500, 0.8), {gain: 0.16, pan: -0.25});
put(sec(T.hookTail + 2), whoosh(0.32, 380, 1500, 0.8), {gain: 0.14, pan: 0.2});
put(sec(T.hookEq), whoosh(0.2, 1500, 4200, 1.2, 2), {gain: 0.1, pan: (p) => -0.7 + 1.2 * p}); // top bar zips in
put(sec(T.hookEq + 3), whoosh(0.2, 1500, 4200, 1.2, 2), {gain: 0.1, pan: (p) => 0.7 - 1.2 * p}); // bottom bar
put(sec(hookEnd), thump(140, 60, 0.12, 0.65), {gain: 0.6, room: 0.18}); // the full stop
put(sec(hookEnd), tick(2600, 0.02), {gain: 0.06, room: 0.2});

// Dive.
put(sec(T.teaser), tick(1180, 0.04), {gain: 0.07, pan: 0.2, room: 0.3});
put(sec(T.fly[0] - 9), riser(sec(16)), {gain: 0.3, room: 0.1});
put(sec(T.fly[0] + 5), whoosh(0.62, 180, 2600, 0.7), {gain: 0.55, pan: (p) => 0.6 - 1.2 * p, room: 0.18});
put(sec(T.fly[1] - 6), thump(110, 55, 0.16, 0.15), {gain: 0.24, room: 0.06}); // arriving in the app

// Beat 2 — typing, the price, the click, the file.
// The picture types far faster than a person; one click per character would
// buzz. Play a believable ~16 taps a second over the same stretch instead.
{
  let last = -Infinity;
  for (const t of KEY_TIMES) {
    const s = sec(t);
    if (s - last < 1 / 16) continue;
    last = s;
    put(s, key(), {gain: 0.12 + rnd() * 0.06, pan: (rnd() - 0.5) * 0.3, room: 0.04});
  }
}
put(sec(BUTTON_LIT), tick(760, 0.06), {gain: 0.07, room: 0.2});
put(sec(T.priceTag + 2), pop(420, 1100, 0.045), {gain: 0.22, pan: 0.15, room: 0.15});
put(sec(T.priceTag + 3), chime([1318.5, 1975.5], 0.07, 0.3), {gain: 0.13, pan: 0.15, room: 0.16});
put(sec(T.callout + 4), tick(1700, 0.03), {gain: 0.05, pan: 0.15, room: 0.25});
put(sec(T.click), click(), {gain: 0.42, pan: -0.1, room: 0.08});
LINE_START.forEach((t, i) => {
  if (!COPY.ui.code[i]) return;
  put(sec(t), tick(1900 + i * 45, 0.018), {gain: 0.035, pan: -0.1 + (i % 2) * 0.2, room: 0.15});
});
put(sec(T.genEnd), chime([1046.5, 1568], 0.08, 0.32), {gain: 0.13, room: 0.16});

// Whip to the price list.
put(sec(T.whip[0] + 1), whoosh(0.66, 220, 3200, 0.75, 1.3), {gain: 0.58, pan: (p) => -0.75 + 1.5 * p, room: 0.16});

// Beat 3 — rows tick in, pips count, FREE stamps.
COPY.pricing.rows.forEach((row, i) => {
  put(sec(rowAt(i)), tick(520 + i * 30, 0.05), {gain: 0.05, room: 0.18});
  for (let k = 0; k < row.credits; k++) put(sec(pipAt(i, k)), tick(1500 + k * 120, 0.022), {gain: 0.045, pan: 0.35, room: 0.2});
  if (row.credits === 0) {
    put(sec(freeAt(i)), thump(130, 56, 0.14, 0.6), {gain: 0.5, pan: 0.3, room: 0.2});
    put(sec(freeAt(i)), chime([1568, 2093], 0.05, 0.22), {gain: 0.07, pan: 0.3, room: 0.14});
  }
});

// Rack focus and the promise.
put(sec(T.drop[0] - 2), swell(sec(T.drop[1] - T.drop[0] + 10)), {gain: 0.2, room: 0.25});
[0, 1, 2, 3].forEach((line) => put(sec(T.promise1 + line * 4 + 3), thump(110, 50, 0.1, 0.35), {gain: 0.22 + (line % 2) * 0.05, room: 0.15}));

// Pull back into the end card.
put(sec(T.pull[0] - 1), whoosh(0.9, 2400, 260, 0.8, 1.1), {gain: 0.32, room: 0.2});
put(sec(T.cardIn), tick(880, 0.07), {gain: 0.05, room: 0.3});
// The mark assembles; the anvil rings as the last piece locks.
put(sec(T.logoIn + 21), anvil(1240), {gain: 0.16, pan: -0.15, room: 0.2});
put(sec(T.logoIn + 21), thump(100, 48, 0.2, 0.3), {gain: 0.3, room: 0.15});
// 50 credits fill in diagonal waves: one rising note per wave.
const WAVES = PACK_GRID.cols + PACK_GRID.rows - 1;
const PENTA = [0, 2, 4, 7, 9];
for (let w = 0; w < WAVES; w++) {
  const semis = PENTA[w % 5] + 12 * Math.floor(w / 5);
  put(sec(tokenAt(w)), tick(880 * Math.pow(2, semis / 12), 0.04), {gain: 0.045, pan: -0.4 + (0.8 * w) / WAVES, room: 0.25});
}
put(sec(T.urlIn + 3), pop(260, 720, 0.07), {gain: 0.3, room: 0.2});
put(sec(T.urlIn + 3), thump(84, 44, 0.3, 0.2), {gain: 0.45, room: 0.06});

// ── Room, master, file ──────────────────────────────────────────────────
// Freeverb-style room: parallel damped combs into series allpasses.
const room = (input: Float32Array, spread: number) => {
  const scale = SR / 44100;
  const combs = [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617].map((d) => Math.round((d + spread) * scale));
  const alls = [556, 441, 341, 225].map((d) => Math.round((d + spread) * scale));
  const out = new Float32Array(LEN);
  for (const d of combs) {
    const line = new Float32Array(d);
    let idx = 0;
    let store = 0;
    for (let i = 0; i < LEN; i++) {
      const y = line[idx];
      store = y * 0.6 + store * 0.4; // damping: darker tails
      line[idx] = input[i] + store * 0.7; // room size: ~1 s, not a hall
      idx = (idx + 1) % d;
      out[i] += y / combs.length;
    }
  }
  for (const d of alls) {
    const line = new Float32Array(d);
    let idx = 0;
    for (let i = 0; i < LEN; i++) {
      const b = line[idx];
      const y = -out[i] + b;
      line[idx] = out[i] + b * 0.5;
      idx = (idx + 1) % d;
      out[i] = y;
    }
  }
  return out;
};
const wetL = room(send, 0);
const wetR = room(send, 23);

const hpL = new Biquad('hp', 38, 0.7);
const hpR = new Biquad('hp', 38, 0.7);
const mixL = new Float32Array(LEN);
const mixR = new Float32Array(LEN);
for (let i = 0; i < LEN; i++) {
  mixL[i] = hpL.run(dryL[i] + wetL[i] * 0.55);
  mixR[i] = hpR.run(dryR[i] + wetR[i] * 0.55);
}
// Gentle saturation on peaks, then normalise to -1 dBFS.
let peak = 0;
for (let i = 0; i < LEN; i++) {
  mixL[i] = Math.tanh(mixL[i] * 1.2) / 1.2;
  mixR[i] = Math.tanh(mixR[i] * 1.2) / 1.2;
  peak = Math.max(peak, Math.abs(mixL[i]), Math.abs(mixR[i]));
}
const target = Math.pow(10, -1 / 20);
const norm = peak > 0 ? target / peak : 1;
const fadeIn = Math.round(0.004 * SR);
const fadeOut = Math.round(0.35 * SR);

const pcm = Buffer.alloc(44 + LEN * 4);
pcm.write('RIFF', 0);
pcm.writeUInt32LE(36 + LEN * 4, 4);
pcm.write('WAVE', 8);
pcm.write('fmt ', 12);
pcm.writeUInt32LE(16, 16);
pcm.writeUInt16LE(1, 20); // PCM
pcm.writeUInt16LE(2, 22); // stereo
pcm.writeUInt32LE(SR, 24);
pcm.writeUInt32LE(SR * 4, 28);
pcm.writeUInt16LE(4, 32);
pcm.writeUInt16LE(16, 34);
pcm.write('data', 36);
pcm.writeUInt32LE(LEN * 4, 40);
let sumSq = 0;
for (let i = 0; i < LEN; i++) {
  const g = norm * Math.min(1, i / fadeIn, (LEN - i) / fadeOut);
  const l = mixL[i] * g;
  const r = mixR[i] * g;
  sumSq += l * l + r * r;
  const dither = () => (rnd() - rnd()) / 32768; // TPDF
  pcm.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round((l + dither()) * 32767))), 44 + i * 4);
  pcm.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round((r + dither()) * 32767))), 46 + i * 4);
}
const out = path.join(process.cwd(), 'public', 'sfx.wav');
fs.mkdirSync(path.dirname(out), {recursive: true});
fs.writeFileSync(out, pcm);
const rms = Math.sqrt(sumSq / (LEN * 2));
console.log(`sfx.wav  ${(LEN / SR).toFixed(2)}s  peak -1.0 dBFS  rms ${(20 * Math.log10(rms)).toFixed(1)} dBFS`);
