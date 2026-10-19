/**
 * Cinematic voices for sfx.js: a small subtractive synth (detuned saws through
 * resonant filters), sound design driven by the scene's own physics (the fly-by
 * is a Doppler shift computed from the real distance and closing speed), and a
 * stereo Freeverb on a send bus. Everything is generated — no samples, no
 * library music — and deterministic: the same cues give the same bytes.
 *
 * A cue is { k: 'film:<voice>', t, ...params, rv?: reverb send 0…1, g?: gain }.
 * The prefix keeps these apart from sfx.js's own voices (both have a whoosh).
 */
const TAU = Math.PI * 2;
const mtof = m => 440 * 2 ** ((m - 69) / 12);

function rng(seed) {
  let s = seed >>> 0 || 1;
  return () => { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296 * 2 - 1; };
}

// RBJ biquad; set() may be called as often as the cutoff moves.
class Biquad {
  constructor(type, f, q, sr) { this.type = type; this.sr = sr; this.x1 = this.x2 = this.y1 = this.y2 = 0; this.set(f, q); }
  set(f, q = this.q) {
    this.q = q; const w = TAU * Math.min(f, this.sr * .45) / this.sr, c = Math.cos(w), a = Math.sin(w) / (2 * q);
    let b0, b1, b2; const a0 = 1 + a, a1 = -2 * c, a2 = 1 - a;
    if (this.type === 'lp') { b0 = (1 - c) / 2; b1 = 1 - c; b2 = b0; }
    else if (this.type === 'hp') { b0 = (1 + c) / 2; b1 = -(1 + c); b2 = b0; }
    else { b0 = a; b1 = 0; b2 = -a; }                     // band-pass, 0 dB peak
    this.b0 = b0 / a0; this.b1 = b1 / a0; this.b2 = b2 / a0; this.a1 = a1 / a0; this.a2 = a2 / a0;
  }
  run(x) {
    const y = this.b0 * x + this.b1 * this.x1 + this.b2 * this.x2 - this.a1 * this.y1 - this.a2 * this.y2;
    this.x2 = this.x1; this.x1 = x; this.y2 = this.y1; this.y1 = y; return y;
  }
}

// Band-limited saw (polyBLEP).
function saw(ph, dt) {
  let v = 2 * ph - 1;
  if (ph < dt) { const t = ph / dt; v -= t + t - t * t - 1; } else if (ph > 1 - dt) { const t = (ph - 1) / dt; v -= t * t + t + t + 1; }
  return v;
}
const adsr = (x, dur, a, r) => (x < a ? x / a : 1) * (x > dur ? Math.max(0, 1 - (x - dur) / r) : 1);
const ease = p => p * p * (3 - 2 * p);
const lin = (pts, t) => {                                  // piecewise-linear automation [[t, v], ...]
  if (t <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) if (t <= pts[i][0]) { const [t0, v0] = pts[i - 1], [t1, v1] = pts[i]; return v0 + (v1 - v0) * (t - t0) / (t1 - t0); }
  return pts[pts.length - 1][1];
};

// Each voice writes into (L, R) and the reverb send (sL, sR) from sample s0.
const VOICES = {
  // Warm pad: per note, three detuned saws through a slowly opening low-pass.
  pad(e, out) {
    const { sr } = out, dur = e.dur, rel = e.rel ?? 2.5, n = Math.round((dur + rel) * sr);
    const notes = e.notes.map(mtof), g = (e.g ?? .12) / Math.sqrt(notes.length);
    const r = rng(e.t * 1000 + 7);
    const ph = notes.map(() => [(r() + 1) / 2, (r() + 1) / 2, (r() + 1) / 2]);
    const fl = new Biquad('lp', 400, .7, sr), fr = new Biquad('lp', 400, .7, sr);
    for (let i = 0; i < n; i++) {
      const x = i / sr;
      if (i % 64 === 0) { const c = lin(e.cut || [[0, 500], [dur, 1400]], x); fl.set(c); fr.set(c * 1.04); }
      let l = 0, rr = 0;
      notes.forEach((f, j) => {
        const d = [0, 1, -1].map(k => f * (1 + k * .0045));
        for (let k = 0; k < 3; k++) { ph[j][k] = (ph[j][k] + d[k] / sr) % 1; const v = saw(ph[j][k], d[k] / sr); if (k !== 2) l += v; if (k !== 1) rr += v; }
      });
      const a = adsr(x, dur, e.att ?? 2, rel) * g * (e.amp ? lin(e.amp, x) : 1);
      out.put(i, fl.run(l) * a, fr.run(rr) * a, e.rv ?? .5);
    }
  },
  // Sub drone with a slow breath.
  drone(e, out) {
    const { sr } = out, n = Math.round((e.end - e.t) * sr), f = mtof(e.note);
    const lp = new Biquad('lp', 160, .8, sr);
    let p1 = 0, p2 = 0, p3 = 0;
    for (let i = 0; i < n; i++) {
      const x = i / sr;
      p1 = (p1 + f / sr) % 1; p2 = (p2 + f * 1.5 / sr) % 1; p3 = (p3 + f * 1.003 / sr) % 1;
      const v = Math.sin(TAU * p1) * .7 + Math.sin(TAU * p2) * .18 + lp.run(saw(p3, f * 1.003 / sr)) * .35;
      const a = lin(e.amp, x) * (1 + .12 * Math.sin(TAU * x / 5.3)) * (e.g ?? .2);
      out.put(i, v * a, v * a, .15);
    }
  },
  // Electrical ignition: a crackle per flicker, a sub thump, then the hum.
  ignite(e, out) {
    const { sr } = out, r = rng(e.t * 991), n = Math.round(1.8 * sr);
    const bp = new Biquad('bp', 3200, 1.2, sr), hp = new Biquad('hp', 2000, .7, sr);
    for (let i = 0; i < n; i++) {
      const x = i / sr;
      let v = 0;
      for (const ft of e.flicks || [0]) { const y = x - ft; if (y >= 0 && y < .07) v += bp.run(r()) * Math.exp(-y * 60) * 1.6 + hp.run(r()) * Math.exp(-y * 120) * .5; }
      const ph = TAU * (46 * x + 120 * (1 - Math.exp(-x * 26)) / 26);
      v += Math.sin(ph) * Math.exp(-x * 4) * .9;
      v += (Math.sin(TAU * 100 * x) * .5 + Math.sin(TAU * 200 * x) * .25 + Math.sin(TAU * 300 * x) * .12) * .05 * Math.min(1, x / .2) * Math.exp(-x * 1.2);
      out.put(i, v * (e.g ?? .5), v * (e.g ?? .5), e.rv ?? .35);
    }
  },
  // A fan waking: relay clunk, then the rotor's whine climbing to speed.
  spin(e, out) {
    const { sr } = out, r = rng(e.t * 313), n = Math.round(2.4 * sr), pan = e.pan ?? 0;
    const bp = new Biquad('bp', 900, 3, sr);
    let ph = 0, ph2 = 0;
    for (let i = 0; i < n; i++) {
      const x = i / sr, sp = ease(Math.min(1, x / 1.6));
      const f = 90 + 520 * sp;
      ph = (ph + f / sr) % 1; ph2 = (ph2 + f * 2.01 / sr) % 1;
      if (i % 64 === 0) bp.set(400 + 2600 * sp, 4);
      let v = (Math.sin(TAU * ph) * .5 + Math.sin(TAU * ph2) * .2) * sp * .35 + bp.run(r()) * .5 * sp;
      v += Math.sin(TAU * 70 * x) * Math.exp(-x * 30) * .9 + r() * Math.exp(-x * 90) * .4;
      const a = (e.g ?? .25) * Math.min(1, (2.4 - x) / .6);
      out.put(i, v * a * (1 - pan * .6), v * a * (1 + pan * .6), .25);
    }
  },
  // Four ducted fans: blade-pass tone + broadband air, following a level/pitch curve.
  hum(e, out) {
    const { sr } = out, r = rng(e.t * 17), n = Math.round((e.end - e.t) * sr);
    const air = new Biquad('bp', 700, .6, sr), airR = new Biquad('bp', 760, .6, sr), lo = new Biquad('lp', 2200, .7, sr);
    let ph = 0;
    for (let i = 0; i < n; i++) {
      const x = i / sr, lvl = lin(e.lvl, x), pit = lin(e.pit || [[0, 1]], x);
      const f = 118 * pit;
      ph = (ph + f / sr) % 1;
      if (i % 128 === 0) { air.set(500 + 900 * pit, .6); airR.set(540 + 900 * pit, .6); }
      const tone = lo.run(Math.sin(TAU * ph) * .6 + Math.sin(TAU * 2 * ph) * .3 + Math.sin(TAU * 3 * ph) * .18 + Math.sin(TAU * 7 * ph) * .05);
      const a = lvl * (e.g ?? .3);
      out.put(i, (tone * .6 + air.run(r()) * 1.1) * a, (tone * .6 + airR.run(r()) * 1.1) * a, .12);
    }
  },
  // Wind over open water, in gusts.
  wind(e, out) {
    const { sr } = out, r = rng(e.t * 71), n = Math.round((e.end - e.t) * sr);
    const bl = new Biquad('bp', 500, .5, sr), br = new Biquad('bp', 520, .5, sr);
    for (let i = 0; i < n; i++) {
      const x = i / sr;
      if (i % 256 === 0) { const gst = .5 + .5 * Math.sin(TAU * x / 2.7) * Math.sin(TAU * x / 1.3 + 1); bl.set(300 + 700 * gst, .5); br.set(330 + 680 * gst, .5); }
      const a = lin(e.amp, x) * (e.g ?? .25);
      out.put(i, bl.run(r()) * a, br.run(r()) * a, .1);
    }
  },
  // Whoosh: filtered noise swept up and down, panned across.
  whoosh(e, out) {
    const { sr } = out, r = rng(e.t * 53), d = e.dur ?? 1, n = Math.round(d * sr);
    const fl = new Biquad('bp', 400, .8, sr), fr = new Biquad('bp', 420, .8, sr);
    for (let i = 0; i < n; i++) {
      const p = i / n, s = Math.sin(Math.PI * p) ** 2;
      if (i % 64 === 0) { fl.set(250 + 2500 * s, .9); fr.set(260 + 2500 * s, .9); }
      const pan = (e.from ?? -.6) + ((e.to ?? .6) - (e.from ?? -.6)) * p;
      const a = s * (e.g ?? .4);
      out.put(i, fl.run(r()) * a * (1 - pan), fr.run(r()) * a * (1 + pan), e.rv ?? .3);
    }
  },
  // Riser: noise and a rising tone into a cut.
  riser(e, out) {
    const { sr } = out, r = rng(e.t * 29), d = e.dur, n = Math.round(d * sr);
    const hp = new Biquad('hp', 200, .7, sr);
    let ph = 0;
    for (let i = 0; i < n; i++) {
      const p = i / n; if (i % 64 === 0) hp.set(200 + 5000 * p * p, .8);
      const f = 110 * 2 ** (p * 3); ph = (ph + f / sr) % 1;
      const v = hp.run(r()) * .7 + saw(ph, f / sr) * .12 * p;
      const a = p * p * (e.g ?? .35);
      out.put(i, v * a, v * a, .4);
    }
  },
  // Deep cinematic impact.
  boom(e, out) {
    const { sr } = out, r = rng(e.t * 97), n = Math.round(4 * sr);
    const lp = new Biquad('lp', 1800, .7, sr);
    for (let i = 0; i < n; i++) {
      const x = i / sr;
      const ph = TAU * (34 * x + 90 * (1 - Math.exp(-x * 16)) / 16);
      let v = Math.sin(ph) * Math.exp(-x * 1.4) * 1.1 + lp.run(r()) * Math.exp(-x * 9) * .6;
      v = Math.tanh(v * 1.3);
      const a = e.g ?? .6;
      out.put(i, v * a, v * a, e.rv ?? .45);
    }
  },
  // Heavy door: a low grinding rumble with metallic resonances.
  rumble(e, out) {
    const { sr } = out, r = rng(e.t * 41), d = e.dur, n = Math.round(d * sr);
    const lp = new Biquad('lp', 160, 1.5, sr), m1 = new Biquad('bp', 233, 18, sr), m2 = new Biquad('bp', 517, 22, sr);
    for (let i = 0; i < n; i++) {
      const p = i / n, x = i / sr;
      const grit = r() * (1 + .6 * Math.sin(TAU * x * 13));
      const v = lp.run(grit) * 1.4 + m1.run(grit) * .25 + m2.run(grit) * .15;
      const a = Math.min(1, x / .25) * Math.min(1, (d - x) / .6) * (e.g ?? .4);
      out.put(i, v * a, v * a, .3);
    }
  },
  // Rhythm: a filtered arpeggio over the chords, plus a soft sub pulse on the beat.
  pulse(e, out) {
    const { sr } = out, n = Math.round((e.end - e.t) * sr), step = 60 / e.bpm / 2;
    const fl = new Biquad('lp', 800, 1.6, sr), fr = new Biquad('lp', 820, 1.6, sr);
    let ph = 0, idx = -1, f = 0, nt0 = 0;
    for (let i = 0; i < n; i++) {
      const x = i / sr, k = Math.floor(x / step);
      if (k !== idx) {
        idx = k; nt0 = x;
        const chord = e.chords[Math.floor(x / (e.bar ?? 1.2)) % e.chords.length];
        f = mtof(chord[k % chord.length] + 12);
      }
      const y = x - nt0;
      ph = (ph + f / sr) % 1;
      if (i % 64 === 0) fl.set(lin(e.cut, x) * (1 + Math.exp(-y * 12)), 1.6), fr.set(lin(e.cut, x) * 1.05 * (1 + Math.exp(-y * 12)), 1.6);
      const v = saw(ph, f / sr) * Math.exp(-y * 7) * .5;
      const beat = x % (step * 2);
      const sub = Math.sin(TAU * (45 * beat + 60 * (1 - Math.exp(-beat * 30)) / 30)) * Math.exp(-beat * 9) * .6;
      const a = lin(e.amp, x) * (e.g ?? .2);
      out.put(i, (fl.run(v) + sub) * a, (fr.run(v) + sub) * a, .35);
    }
  },
  // Bell-like note (FM), for the end card.
  bell(e, out) {
    const { sr } = out, n = Math.round(5 * sr), f = mtof(e.note), pan = e.pan ?? 0;
    for (let i = 0; i < n; i++) {
      const x = i / sr, m = Math.sin(TAU * f * 3.5 * x) * 2.2 * Math.exp(-x * 2.5);
      const v = Math.sin(TAU * f * x + m) * Math.exp(-x * .9) * Math.min(1, x / .004);
      const a = e.g ?? .12;
      out.put(i, v * a * (1 - pan * .5), v * a * (1 + pan * .5), .7);
    }
  },
  // Fly-by from the scene's geometry: pts = [[t, distance m, closing speed m/s, pan]].
  flyby(e, out) {
    const { sr } = out, r = rng(e.t * 61), d = e.pts[e.pts.length - 1][0] - e.pts[0][0], n = Math.round(d * sr);
    const c = 343, air = new Biquad('bp', 900, .7, sr), airR = new Biquad('bp', 940, .7, sr), lo = new Biquad('lp', 3000, .7, sr);
    let ph = 0, j = 0;
    for (let i = 0; i < n; i++) {
      const t = e.pts[0][0] + i / sr;
      while (j < e.pts.length - 2 && e.pts[j + 1][0] < t) j++;
      const [t0, d0, v0, p0] = e.pts[j], [t1, d1, v1, p1] = e.pts[j + 1], u = (t - t0) / (t1 - t0);
      const dist = d0 + (d1 - d0) * u, vr = v0 + (v1 - v0) * u, pan = p0 + (p1 - p0) * u;
      const dop = c / (c - Math.max(-200, Math.min(200, vr)));
      const f = 118 * dop * 1.25;
      ph = (ph + f / sr) % 1;
      if (i % 64 === 0) { air.set(600 * dop + 400, .7); airR.set(640 * dop + 400, .7); }
      const tone = lo.run(Math.sin(TAU * ph) * .55 + Math.sin(TAU * 2 * ph) * .3 + Math.sin(TAU * 3 * ph) * .2);
      const a = (e.g ?? 1) * Math.min(1, 4 / Math.max(dist, 1.5)) * .5;
      const l = (tone * .5 + air.run(r()) * 1.3) * a, rr = (tone * .5 + airR.run(r()) * 1.3) * a;
      out.put(i, l * (1 - pan * .8), rr * (1 + pan * .8), .2);
    }
  },
};

// Freeverb (Jezar's): 8 combs + 4 all-passes per channel, R offset by 23 samples.
function freeverb(inL, inR, sr, { room = .86, damp = .3, wet = .32 } = {}) {
  const sc = sr / 44100, combs = [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617], aps = [556, 441, 341, 225];
  const mk = (len) => ({ b: new Float32Array(Math.round(len * sc)), i: 0, f: 0 });
  const ch = off => ({ c: combs.map(l => mk(l + off)), a: aps.map(l => mk(l + off)) });
  const L = ch(0), R = ch(23), n = inL.length, oL = new Float32Array(n), oR = new Float32Array(n);
  const run = (c, x) => {
    let y = 0;
    for (const cb of c.c) { const o = cb.b[cb.i]; cb.f = o * (1 - damp) + cb.f * damp; cb.b[cb.i] = x + cb.f * room; cb.i = (cb.i + 1) % cb.b.length; y += o; }
    for (const ap of c.a) { const o = ap.b[ap.i]; const v = -y + o; ap.b[ap.i] = y + o * .5; ap.i = (ap.i + 1) % ap.b.length; y = v; }
    return y;
  };
  for (let i = 0; i < n; i++) { const x = (inL[i] + inR[i]) * .015; oL[i] = run(L, x) * wet; oR[i] = run(R, x) * wet; }
  return [oL, oR];
}

// Mastering: bring the mix to a target loudness (mean-square over the
// non-silent part, roughly LUFS for music like this), then a look-ahead
// peak limiter at −1 dBFS so the hits don't clip and don't dictate the level.
function master(L, R, sr, { target = -14, ceiling = .89 } = {}) {
  const n = L.length;
  let e = 0, m = 0;
  for (let i = 0; i < n; i++) { const p = (L[i] * L[i] + R[i] * R[i]) / 2; if (p > 1e-7) { e += p; m++; } }
  const rms = Math.sqrt(e / Math.max(1, m)), gain = 10 ** (target / 20) / Math.max(rms, 1e-6) * .9;
  const look = Math.round(.005 * sr), rel = Math.exp(-1 / (.18 * sr));
  const need = new Float32Array(n);
  for (let i = 0; i < n; i++) { const pk = Math.max(Math.abs(L[i]), Math.abs(R[i])) * gain; need[i] = pk > ceiling ? ceiling / pk : 1; }
  // Minimum over the look-ahead window, then attack instantly / release slowly.
  let g = 1;
  const win = [];
  for (let i = n - 1; i >= 0; i--) { win.push(need[i]); if (win.length > look) win.shift(); need[i] = Math.min(...win); }
  for (let i = 0; i < n; i++) { const tg = need[i]; g = tg < g ? tg : tg + (g - tg) * rel; L[i] *= gain * g; R[i] *= gain * g; }
}

const handles = k => typeof k === 'string' && k.startsWith('film:') && k.slice(5) in VOICES;

function mix(cues, L, R, sr) {
  const n = L.length, sL = new Float32Array(n), sR = new Float32Array(n);
  for (const e of cues) {
    if (!handles(e.k)) continue;
    const s0 = Math.round(e.t * sr);
    const out = { sr, put(i, l, r, send) { const k = s0 + i; if (k < 0 || k >= n) return; L[k] += l; R[k] += r; sL[k] += l * send; sR[k] += r * send; } };
    VOICES[e.k.slice(5)](e, out);
  }
  const [wL, wR] = freeverb(sL, sR, sr, { room: .88, damp: .35, wet: 1 });
  // Gentle top-end roll-off on the whole mix: synthetic noise beds hiss above 9 kHz.
  const tl = new Biquad('lp', 9500, .6, sr), tr = new Biquad('lp', 9500, .6, sr);
  for (let i = 0; i < n; i++) { L[i] = tl.run(L[i] + wL[i]); R[i] = tr.run(R[i] + wR[i]); }
  master(L, R, sr);
}

module.exports = { mix, handles };
