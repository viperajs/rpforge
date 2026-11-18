/**
 * The instruments of the "Why wait?" soundtrack: drums, a bass, a seven-saw
 * chord stab, a pluck, a pad, and the effects (impacts, whooshes, a riser, a
 * power cut, bells, blips, clicks), plus a reverb, a ping-pong delay and a
 * limiter. All of it is arithmetic on seeded noise and oscillators, so a run
 * writes the same file every time and there is nothing to license.
 */
import { rng, SR } from '../lib/synth.mjs';

const TAU = Math.PI * 2;
export const mtof = m => 440 * 2 ** ((m - 69) / 12);
export const db = x => 10 ** (x / 20);
const len = s => Math.max(1, Math.round(s * SR));
const out = (x, dur, t) => x * Math.min(1, (dur - t) / 0.02);     // every voice ends on a 20 ms fade
/** Every voice leaves at peak 1, so a gain in the mix is its level. */
function unit(...chans) {
  let m = 0; for (const c of chans) for (const v of c) m = Math.max(m, Math.abs(v));
  if (m > 0) for (const c of chans) for (let i = 0; i < c.length; i++) c[i] /= m;
  return chans.length === 1 ? chans[0] : chans;
}

/** A band-limited saw (polyBLEP) for a phase in 0..1 advancing `dt` a sample. */
function saw(ph, dt) {
  let v = 2 * ph - 1;
  if (ph < dt) { const t = ph / dt; v -= t + t - t * t - 1; } else if (ph > 1 - dt) { const t = (ph - 1) / dt; v -= t * t + t + t + 1; }
  return v;
}
/** A state-variable filter (TPT form): tick() returns the low-pass; .band and .high hold the others. */
export class SVF {
  constructor() { this.a = 0; this.b = 0; this.low = 0; this.band = 0; this.high = 0; }
  tick(x, hz, q = 0.707) {
    const g = Math.tan(Math.PI * Math.min(hz, SR * 0.45) / SR), k = 1 / q, a1 = 1 / (1 + g * (g + k)), a2 = g * a1;
    const v3 = x - this.b, v1 = a1 * this.a + a2 * v3, v2 = this.b + a2 * this.a + g * a2 * v3;
    this.a = 2 * v1 - this.a; this.b = 2 * v2 - this.b;
    this.low = v2; this.band = v1; this.high = x - k * v1 - v2;
    return v2;
  }
}

// ---- drums
export function kick({ dur = 0.4, base = 52, sweep = 150, tau = 0.042, decay = 0.14, click = 0.42, drive = 2.2 } = {}) {
  const x = new Float64Array(len(dur)), r = rng(101); let ph = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR; ph += (base + sweep * Math.exp(-t / tau) + 260 * Math.exp(-t / 0.005)) / SR;
    const env = Math.min(1, t / 0.001) * Math.exp(-t / decay);
    x[i] = out(Math.tanh(drive * Math.sin(TAU * ph) * env) / Math.tanh(drive) + click * (r() * 2 - 1) * Math.exp(-t / 0.003), dur, t);
  }
  return unit(x);
}
export function clap(seed) {
  const dur = 0.34, x = new Float64Array(len(dur)), r = rng(seed), f = new SVF(), g = new SVF();
  for (let i = 0; i < x.length; i++) {
    const t = i / SR; let env = 0;
    for (const d of [0, 0.012, 0.023]) if (t >= d) env = Math.max(env, Math.exp(-(t - d) / 0.007));
    if (t >= 0.03) env = Math.max(env, 0.75 * Math.exp(-(t - 0.03) / 0.085));
    const n = r() * 2 - 1; f.tick(n, 1500, 1.1); g.tick(n, 3800, 0.9);
    x[i] = out((f.band + 0.5 * g.band) * env, dur, t);
  }
  return unit(x);
}
export function hat(decay, seed) {
  const dur = Math.max(0.05, decay * 6), x = new Float64Array(len(dur)), r = rng(seed), f = new SVF();
  for (let i = 0; i < x.length; i++) { const t = i / SR; f.tick(r() * 2 - 1, 8200, 0.9); x[i] = out(f.high * Math.exp(-t / decay) * Math.min(1, t / 0.0005), dur, t); }
  return unit(x);
}
export function snare(seed, decay = 0.11) {
  const dur = 0.3, x = new Float64Array(len(dur)), r = rng(seed), f = new SVF(); let ph = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR; ph += (175 + 60 * Math.exp(-t / 0.02)) / SR; f.tick(r() * 2 - 1, 3000, 0.7);
    x[i] = out(0.55 * Math.sin(TAU * ph) * Math.exp(-t / 0.06) + 0.9 * (f.band + 0.4 * f.high) * Math.exp(-t / decay), dur, t);
  }
  return unit(x);
}
export function crash(dur, seed) {
  const x = new Float64Array(len(dur)), r = rng(seed), f = new SVF(), g = new SVF();
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, n = r() * 2 - 1; f.tick(n, 5200, 0.8); g.tick(n, 9500, 2);
    x[i] = out((f.high + 0.6 * g.band) * Math.min(1, t / 0.002) * (0.7 * Math.exp(-t / 0.35) + 0.3 * Math.exp(-t / 1.1)), dur, t);
  }
  return unit(x);
}

// ---- pitched
/** A bass note: two saws through a closing filter over a sine an octave below. `midi` is the saws' pitch. */
export function bass(midi, dur) {
  const f = mtof(midi), n = len(dur + 0.04), x = new Float64Array(n), lp = new SVF(); let p1 = 0, p2 = 0.37, ps = 0;
  for (let i = 0; i < n; i++) {
    const t = i / SR; p1 = (p1 + f / SR) % 1; p2 = (p2 + f * 1.006 / SR) % 1; ps += f / 2 / SR;
    lp.tick(0.5 * (saw(p1, f / SR) + saw(p2, f * 1.006 / SR)), 220 + 2300 * Math.exp(-t / 0.1), 1.6);
    const env = Math.min(1, t / 0.004) * (t < dur ? 1 : Math.max(0, 1 - (t - dur) / 0.035));
    x[i] = Math.tanh(2.2 * (0.95 * lp.low + 0.42 * Math.sin(TAU * ps))) * env * (0.75 + 0.25 * Math.exp(-t / 0.12));
  }
  return unit(x);
}
/** A chord on seven detuned saws a note, spread left and right, through a filter that closes as it rings. Returns [L, R]. */
export function stab(midis, dur, { bright = 5200, decay = 0.26, floor = 500, q = 0.9, seed = 1, attack = 0.003 } = {}) {
  const n = len(dur), L = new Float64Array(n), R = new Float64Array(n), r = rng(900 + seed), voices = [];
  for (const m of midis) for (let k = 0; k < 7; k++) {
    const inc = mtof(m + ((k - 3) * 6.2 + (r() - 0.5) * 3) / 100) / SR;
    voices.push({ inc, ph: r(), pan: k === 3 ? 0 : (k % 2 ? 1 : -1) * (0.35 + 0.2 * k / 6), g: k === 3 ? 1 : 0.72 });
  }
  const fl = new SVF(), fr = new SVF(), norm = 1 / Math.sqrt(voices.length);
  for (let i = 0; i < n; i++) {
    const t = i / SR; let l = 0, rr = 0;
    for (const v of voices) { v.ph += v.inc; if (v.ph >= 1) v.ph -= 1; const s = saw(v.ph, v.inc) * v.g; l += s * (1 - v.pan) * 0.5; rr += s * (1 + v.pan) * 0.5; }
    const cut = floor + bright * Math.exp(-t / (decay * 0.7)), env = Math.min(1, t / attack) * Math.exp(-t / decay);
    L[i] = out(fl.tick(l * norm, cut, q) * env, dur, t); R[i] = out(fr.tick(rr * norm, cut, q) * env, dur, t);
  }
  return unit(L, R);
}
export function pluck(midi, dur = 0.22, bright = 4200) {
  const f = mtof(midi), x = new Float64Array(len(dur)), lp = new SVF(); let p = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR; p = (p + f / SR) % 1;
    lp.tick(0.7 * saw(p, f / SR) + 0.3 * Math.sin(TAU * 2 * p), 450 + bright * Math.exp(-t / 0.045), 1.3);
    x[i] = out(lp.low * Math.min(1, t / 0.002) * Math.exp(-t / 0.1), dur, t);
  }
  return unit(x);
}
/**
 * A held chord, five detuned saws a note. cutoff(t) is the low-pass in Hz; `hp` thins it from below;
 * bend(t) shifts the pitch in semitones (the power cut droops with it). Returns [L, R].
 */
export function pad(midis, dur, { cutoff, attack = 0.4, release = 0.5, hp = 0, bend = () => 0, seed = 1 } = {}) {
  const n = len(dur), L = new Float64Array(n), R = new Float64Array(n), r = rng(700 + seed), voices = [];
  for (const m of midis) for (let k = 0; k < 5; k++) voices.push({ inc: mtof(m + ((k - 2) * 7 + (r() - 0.5) * 4) / 100) / SR, ph: r(), pan: (k - 2) / 2.2 });
  const fl = new SVF(), fr = new SVF(), hl = new SVF(), hr = new SVF(), norm = 1 / Math.sqrt(voices.length);
  for (let i = 0; i < n; i++) {
    const t = i / SR, b = 2 ** (bend(t) / 12); let l = 0, rr = 0;
    for (const v of voices) { v.ph += v.inc * b; if (v.ph >= 1) v.ph -= 1; const s = saw(v.ph, v.inc * b); l += s * (1 - v.pan) * 0.5; rr += s * (1 + v.pan) * 0.5; }
    const env = Math.min(1, t / attack) * Math.min(1, (dur - t) / release), c = cutoff(t);
    let yl = fl.tick(l * norm, c, 0.8), yr = fr.tick(rr * norm, c, 0.8);
    if (hp) { hl.tick(yl, hp, 0.7); hr.tick(yr, hp, 0.7); yl = hl.high; yr = hr.high; }
    L[i] = yl * env; R[i] = yr * env;
  }
  return unit(L, R);
}
export function blip(midi, { decay = 0.07, chirp = 0.5 } = {}) {
  const dur = decay * 6, f = mtof(midi), x = new Float64Array(len(dur)); let ph = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR; ph += f * (1 + chirp * Math.exp(-t / 0.008)) / SR;
    x[i] = out((Math.sin(TAU * ph) + 0.35 * Math.sin(2 * TAU * ph) + 0.15 * Math.sin(3 * TAU * ph)) * Math.min(1, t / 0.001) * Math.exp(-t / decay), dur, t);
  }
  return unit(x);
}
export function bell(midi, decay = 0.5) {
  const dur = decay * 5, f = mtof(midi), x = new Float64Array(len(dur));
  const parts = [[1, 1, 1], [2, 0.45, 0.7], [2.76, 0.28, 0.5], [4.07, 0.18, 0.35], [5.4, 0.1, 0.25]];
  for (let i = 0; i < x.length; i++) {
    const t = i / SR; let s = 0;
    for (const [ratio, amp, d] of parts) if (f * ratio < SR * 0.45) s += amp * Math.sin(TAU * f * ratio * t) * Math.exp(-t / (decay * d));
    x[i] = out(s * Math.min(1, t / 0.0015), dur, t);
  }
  return unit(x);
}

// ---- effects
/** A low boom under a burst of noise and a sharp crack. */
export function impact({ dur = 1.8, base = 33, sweep = 80, decay = 0.5, noise = 0.6, crack = 0.5, seed = 1 } = {}) {
  const x = new Float64Array(len(dur)), r = rng(300 + seed), lp = new SVF(), hp = new SVF(); let ph = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, n = r() * 2 - 1; ph += (base + sweep * Math.exp(-t / 0.07)) / SR;
    lp.tick(n, 300 + 2200 * Math.exp(-t / 0.05), 0.8); hp.tick(n, 3500, 0.8);
    x[i] = out((0.9 * Math.tanh(2.4 * Math.sin(TAU * ph) * Math.exp(-t / decay)) + noise * lp.low * Math.exp(-t / 0.16) + crack * hp.high * Math.exp(-t / 0.025)) * Math.min(1, t / 0.001), dur, t);
  }
  return unit(x);
}
/** Band-passed noise whose centre glides f0 → f1 (and on to f2 after the peak, when given); loudest at `peak` of its length. */
export function whoosh(dur, f0, f1, { q = 1.8, peak = 0.75, seed = 1, f2 = 0 } = {}) {
  const n = len(dur), x = new Float64Array(n), r = rng(400 + seed), bp = new SVF();
  for (let i = 0; i < n; i++) {
    const p = i / n, hz = !f2 ? f0 * (f1 / f0) ** p : p < peak ? f0 * (f1 / f0) ** (p / peak) : f1 * (f2 / f1) ** ((p - peak) / (1 - peak));
    bp.tick(r() * 2 - 1, hz, q);
    x[i] = bp.band * (p < peak ? (p / peak) ** 2 : ((1 - p) / (1 - peak)) ** 1.5);
  }
  return unit(x);
}
/** Noise sweeping up over a saw that climbs an octave and a half, with a tremolo that speeds up. It grows until it stops dead. */
export function riser(dur, seed) {
  const n = len(dur), x = new Float64Array(n), r = rng(500 + seed), bp = new SVF(), lp = new SVF(); let ph = 0, tr = 0;
  for (let i = 0; i < n; i++) {
    const p = i / n, f = 110 * 2 ** (1.5 * p * p); ph = (ph + f / SR) % 1; tr += (6 + 22 * p) / SR;
    bp.tick(r() * 2 - 1, 300 * 30 ** p, 1.6); lp.tick(saw(ph, f / SR), 800 + 5000 * p, 1);
    x[i] = (0.9 * bp.band + 0.35 * lp.low * (0.6 + 0.4 * Math.sin(TAU * tr))) * p ** 1.8;
  }
  return unit(x);
}
/** The power cut: a saw falling from 450 Hz to nothing through a filter that closes with it. */
export function powerDown(dur) {
  const x = new Float64Array(len(dur)), lp = new SVF(); let ph = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, f = 36 + 420 * Math.exp(-t * 4.2); ph = (ph + f / SR) % 1;
    lp.tick(saw(ph, f / SR), 140 + 2400 * Math.exp(-t * 3), 2);
    x[i] = out(Math.tanh(2 * lp.low) * Math.min(1, t / 0.004) * Math.exp(-t / (dur * 0.45)), dur, t);
  }
  return unit(x);
}
/** The same, backwards: the lights coming on. */
export function powerUp(dur) {
  const x = new Float64Array(len(dur)), lp = new SVF(); let ph = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, p = t / dur, f = 50 * 12 ** (p * p); ph = (ph + f / SR) % 1;
    lp.tick(saw(ph, f / SR), 300 + 5000 * p * p, 1.6);
    x[i] = Math.tanh(1.6 * lp.low) * p ** 1.5 * Math.min(1, (dur - t) / 0.006);
  }
  return unit(x);
}
/** A click ringing at `hz`: the clock's tick. */
export function tick(hz, seed) {
  const dur = 0.06, x = new Float64Array(len(dur)), r = rng(600 + seed), bp = new SVF();
  for (let i = 0; i < x.length; i++) { const t = i / SR; bp.tick(t < 0.0015 ? r() * 2 - 1 : 0, hz, 9); x[i] = out(bp.band * 3, dur, t); }
  return unit(x);
}
/** Metal on metal: the padlock. */
export function clunk(seed) {
  const dur = 0.25, x = new Float64Array(len(dur)), r = rng(650 + seed), parts = [[410, 0.07], [923, 0.05], [1432, 0.04], [2210, 0.03], [3150, 0.02]];
  for (let i = 0; i < x.length; i++) {
    const t = i / SR; let s = 0.5 * (r() * 2 - 1) * Math.exp(-t / 0.002);
    for (const [hz, d] of parts) s += 0.4 * Math.sin(TAU * hz * t) * Math.exp(-t / d);
    x[i] = out(s * Math.min(1, t / 0.0005), dur, t);
  }
  return unit(x);
}
/** A key on a keyboard. */
export function key(seed) {
  const dur = 0.05, x = new Float64Array(len(dur)), r = rng(660 + seed), bp = new SVF(), f = 3600 + 1400 * r(); let ph = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR; bp.tick(t < 0.003 ? r() * 2 - 1 : 0, f, 3); ph += (140 + 90 * Math.exp(-t / 0.006)) / SR;
    x[i] = out(bp.band * 2 + 0.5 * Math.sin(TAU * ph) * Math.exp(-t / 0.012), dur, t);
  }
  return unit(x);
}
/** A crushed square at some pitch for a few milliseconds: a glitch. */
export function glitch(seed, dur = 0.045) {
  const x = new Float64Array(len(dur)), r = rng(680 + seed), f = 180 + 1800 * r(), hold = 4 + Math.floor(r() * 10); let v = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR;
    if (i % hold === 0) v = (Math.sin(TAU * f * t) > 0 ? 1 : -1) * 0.6 + (r() * 2 - 1) * 0.4;
    x[i] = v * Math.min(1, t / 0.0008, (dur - t) / 0.002);
  }
  return unit(x);
}

// ---- the room
/** Freeverb: eight damped combs into four all-passes a side. The inputs are sends; returns the wet signal. */
export function reverb(inL, inR, { room = 0.84, damp = 0.25, spread = 23, pre = 0.012, gain = 0.045 } = {}) {
  const n = inL.length, combs = [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617], alls = [556, 441, 341, 225], d = len(pre);
  const res = [new Float64Array(n), new Float64Array(n)];
  [[inL, inR, 0], [inR, inL, spread]].forEach(([a, b, off], ch) => {
    const cb = combs.map(k => ({ buf: new Float64Array(k + off), i: 0, store: 0 })), ab = alls.map(k => ({ buf: new Float64Array(k + off), i: 0 })), o = res[ch];
    for (let s = 0; s < n; s++) {
      const x = s >= d ? (0.7 * a[s - d] + 0.3 * b[s - d]) * gain : 0; let acc = 0;
      for (const c of cb) { const y = c.buf[c.i]; c.store = y * (1 - damp) + c.store * damp; c.buf[c.i] = x + c.store * room; if (++c.i >= c.buf.length) c.i = 0; acc += y; }
      for (const p of ab) { const y = p.buf[p.i]; p.buf[p.i] = acc + y * 0.5; if (++p.i >= p.buf.length) p.i = 0; acc = y - acc; }
      o[s] = acc;
    }
  });
  return res;
}
/** Echoes that alternate left and right every `time` seconds, each darker than the last. */
export function pingPong(inL, inR, { time = 0.375, feedback = 0.42, tone = 3200 } = {}) {
  const n = inL.length, d = len(time), bl = new Float64Array(d), br = new Float64Array(d), L = new Float64Array(n), R = new Float64Array(n), k = 1 - Math.exp(-TAU * tone / SR);
  let i = 0, fl = 0, fr = 0;
  for (let s = 0; s < n; s++) {
    const yl = bl[i], yr = br[i];
    fl += k * (yr * feedback - fl); fr += k * (yl - fr);
    bl[i] = 0.5 * (inL[s] + inR[s]) + fl; br[i] = fr;
    L[s] = yl; R[s] = yr; if (++i >= d) i = 0;
  }
  return [L, R];
}
/**
 * A look-ahead limiter on both channels at once: nothing leaves above `ceil`.
 * The gain a sample needs is held back over the look-ahead, let up slowly
 * (`release`) and then averaged over the look-ahead again, so it arrives as a
 * ramp before the peak instead of a step on it. Returns the share of samples
 * it turned down.
 */
export function limit(L, R, ceil, { look = 0.005, release = 0.06 } = {}) {
  const n = L.length, w = len(look), rel = 1 - Math.exp(-1 / (release * SR)), need = new Float64Array(n), held = new Float64Array(n);
  for (let i = 0; i < n; i++) need[i] = Math.min(1, ceil / Math.max(1e-9, Math.abs(L[i]), Math.abs(R[i])));
  const q = new Int32Array(n); let head = 0, tail = 0, h = 1;
  for (let i = 0, j = 0; i < n; i++) {
    for (; j < Math.min(n, i + w); j++) { while (tail > head && need[q[tail - 1]] >= need[j]) tail--; q[tail++] = j; }
    while (q[head] < i) head++;
    const m = need[q[head]];
    h = m < h ? m : h + (m - h) * rel;
    held[i] = h;
  }
  let sum = 0, reduced = 0;
  for (let i = 0; i < n; i++) {
    sum += held[i]; if (i >= w) sum -= held[i - w];
    const g = sum / Math.min(w, i + 1);
    if (g < 0.999) reduced++;
    L[i] *= g; R[i] *= g;
  }
  return reduced / n;
}
