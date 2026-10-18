#!/usr/bin/env node
/**
 * Composes the film's score and its effects on the grid in timing.js and
 * writes two float WAV stems (48 kHz stereo): out/music.wav, out/sfx.wav.
 *
 * Everything is synthesized here — no samples, no library music — so the
 * soundtrack is ours and the beats sit exactly where timing.js says.
 * Deterministic: a seeded noise source, no Math.random.
 *
 *   node audio.js            → out/music.wav, out/sfx.wav
 */
const fs = require('fs');
const path = require('path');
const T = require('./timing');

const SR = 48000;
const N = Math.round(T.duration * SR);
const SPF = SR / T.fps;                 // 800 samples a frame
const f2s = f => Math.round(f * SPF);   // frame → sample
const BEAT_S = T.beatFrames * SPF;      // samples a beat
const OUT = path.join(__dirname, 'out');
fs.mkdirSync(OUT, { recursive: true });

// ── tools ───────────────────────────────────────────────────────────────
let seed = 7;
const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 2 ** 32 * 2 - 1; };
const mtof = m => 440 * 2 ** ((m - 69) / 12);
const env = (x, a, d) => (x < 0 ? 0 : x < a ? x / a : Math.exp(-(x - a) / d));
const TAU = 2 * Math.PI;

// PolyBLEP saw: a saw without the worst aliasing.
function blep(t, dt) {
  if (t < dt) { t /= dt; return t + t - t * t - 1; }
  if (t > 1 - dt) { t = (t - 1) / dt; return t * t + t + t + 1; }
  return 0;
}
// TPT state-variable filter (Zavalishin); returns {lp, bp, hp}.
function svf() {
  let ic1 = 0, ic2 = 0;
  return (x, fc, q = 0.7) => {
    const g = Math.tan(Math.PI * Math.min(fc, SR * 0.45) / SR), k = 1 / q;
    const a1 = 1 / (1 + g * (g + k)), a2 = g * a1, a3 = g * a2;
    const v3 = x - ic2, v1 = a1 * ic1 + a2 * v3, v2 = ic2 + a2 * ic1 + a3 * v3;
    ic1 = 2 * v1 - ic1; ic2 = 2 * v2 - ic2;
    return { lp: v2, bp: v1, hp: x - k * v1 - v2 };
  };
}
function stereo() { return { L: new Float32Array(N), R: new Float32Array(N) }; }
function add(buf, i, l, r = l) { if (i >= 0 && i < N) { buf.L[i] += l; buf.R[i] += r; } }

// Small Schroeder reverb on a stem copy, mixed back in.
function reverb(buf, wet = 0.18, size = 1) {
  const combs = [1557, 1617, 1491, 1422].map(d => Math.round(d * size * SR / 44100));
  const aps = [225, 556].map(d => Math.round(d * SR / 44100));
  for (const [ch, spread] of [['L', 0], ['R', 23]]) {
    const x = buf[ch], y = new Float32Array(N);
    for (const d0 of combs) {
      const d = d0 + spread, line = new Float32Array(d); let idx = 0, lp = 0;
      for (let i = 0; i < N; i++) {
        const o = line[idx]; lp = o * 0.6 + lp * 0.4;
        line[idx] = x[i] + lp * 0.8; idx = (idx + 1) % d; y[i] += o * 0.25;
      }
    }
    for (const d of aps) {
      const line = new Float32Array(d); let idx = 0;
      for (let i = 0; i < N; i++) {
        const b = line[idx], o = -y[i] + b; line[idx] = y[i] + b * 0.5; idx = (idx + 1) % d; y[i] = o;
      }
    }
    for (let i = 0; i < N; i++) x[i] = x[i] * (1 - wet * 0.5) + y[i] * wet;
  }
}

// ── the score ───────────────────────────────────────────────────────────
// A minor → its relative major on the drop. Bars of 112 frames. Chords: [bass midi, pad notes].
const CH = {
  Am9: [45, [57, 60, 64, 67, 71]],
  Fmaj9: [41, [53, 57, 60, 64, 67]],
  Cadd9: [48, [55, 60, 62, 64, 67]],
  G6: [43, [55, 59, 62, 64, 67]],
  Dm9: [38, [53, 57, 60, 62, 64]],
  Cmaj9: [36, [60, 64, 67, 71, 74]],
};
const K = T.act, SC = T.scenes, A_NUI_LAND = T.act.nuiLand;
// [start frame, end frame, chord] — a change at every scene, so the loop never sits still
const PROG = [
  [0, SC.files[0], 'Am9'], [SC.files[0], SC.code[0], 'Fmaj9'], [SC.code[0], SC.nui[0], 'Cadd9'], [SC.nui[0], SC.checks[0], 'G6'],
  [SC.checks[0], SC.board[0], 'Am9'], [SC.board[0], K.riser[0], 'Fmaj9'], [K.riser[0], K.logo, 'G6'], [K.logo, 900, 'Cmaj9'],
];
const chordAt = f => PROG.find(([a, b]) => f >= a && f < b)[2];

// Kick: none under the hook (hats, pad and a sub pulse), four on the floor from the press, a break for the riser, two on the drop.
const kicks = [];
for (let f = K.send; f < K.riser[0]; f += T.beatFrames) kicks.push(f);
for (let f = K.logo; f < K.logo + 2 * T.beatFrames; f += T.beatFrames) kicks.push(f);
const kickGain = f => (f >= K.logo ? 0.7 : f === K.send ? 0.8 : 1);

const duck = new Float32Array(N).fill(1);
for (const f of kicks) {
  const s0 = f2s(f), depth = f < K.send ? 0.35 : 0.6;
  for (let i = 0; i < BEAT_S && s0 + i < N; i++) duck[s0 + i] = Math.min(duck[s0 + i], 1 - depth * Math.exp(-i / (SR * 0.08)));
}
// The filter over the whole bed: dark under the hook, opens in 400 ms on the Plan press.
const bedOpen = s => { const f = s / SPF; return f < K.send ? 0 : Math.min(1, (f - K.send) / 24); };

// Kick: shorter tail than round 1 (less boom), its own level under the hook.
function addKicks(m) {
  for (const f of kicks) {
    const s0 = f2s(f), g = kickGain(f);
    const lp = f < K.send ? svf() : null;
    const KN = SR * 0.3, KF = SR * 0.005;
    for (let i = 0; i < KN && s0 + i < N; i++) {
      const tt = i / SR, ph = TAU * (50 * tt + 130 * (1 - Math.exp(-tt * 38)) / 38);
      let y = (f >= SC.checks[0] && f < K.logo ? 0.32 : 0.44) * Math.sin(ph) * env(tt, 0.0015, 0.085) + 0.1 * rnd() * env(tt, 0.0004, 0.003);
      if (lp) y = lp(y, 900, 0.7).lp;
      add(m, s0 + i, y * g * Math.min(1, (KN - i) / KF));
    }
  }
}

function music() {
  const m = stereo();

  // Pad: four detuned saws a note, lowpass opening over the film.
  const padF = [svf(), svf()];
  for (const [a, b, name] of PROG) {
    const notes = CH[name][1], s0 = f2s(a), len = f2s(b) - s0 + f2s(18);
    const phases = notes.map(() => [0, 0.31, 0.57, 0.83]);
    const relLen = a >= K.logo ? N - s0 : f2s(18);
    for (let i = 0; i < len && s0 + i < N; i++) {
      const tt = i / SR, x0 = (s0 + i) / N;
      const att = Math.min(1, tt / (a === 0 ? 0.02 : 0.12)), rel = a >= K.logo ? Math.exp(-tt / 0.9) : (i > len - relLen ? (len - i) / relLen : 1);
      let l = 0, r = 0;
      notes.forEach((n, j) => {
        const det = [-0.11, -0.04, 0.05, 0.12];
        for (let v = 0; v < 4; v++) {
          const f = mtof(n + det[v]), dt = f / SR;
          let ph = phases[j][v] + dt; ph -= Math.floor(ph); phases[j][v] = ph;
          const s = (2 * ph - 1) - blep(ph, dt);
          if (v < 2) l += s; else r += s;
        }
      });
      const fc = 500 + 900 * bedOpen(s0 + i) + 2200 * Math.pow(x0, 1.3) + (a >= K.logo ? 1500 : 0);
      const g = 0.022 * att * rel * duck[s0 + i];
      add(m, s0 + i, padF[0](l, fc, 0.8).lp * g, padF[1](r, fc, 0.8).lp * g);
    }
  }

  // Plucked arp: 16ths over the chord tones. Pattern changes with the scenes (files/nui/checks).
  const arpF = svf();
  const PATS = { a: [0, 2, 4, 1, 3, 4, 2, 1], b: [0, 4, 2, 4, 1, 4, 3, 4], c: [4, 3, 2, 1, 4, 2, 3, 0] };
  // a: hook + files; b: code + NUI; c: checks + board
  for (let f = 0, k = 0; f < 892; f += 7, k++) {
    if (f >= K.riser[0] && f < K.logo) continue;
    if (f >= K.logo && (k % 2 || f > 860)) continue;
    const pat = f >= SC.checks[0] && f < K.logo ? PATS.c : f >= SC.code[0] && f < SC.checks[0] ? PATS.b : PATS.a;
    const notes = CH[chordAt(f)][1];
    const n = notes[pat[k % 8] % notes.length] + 12 + (f >= SC.board[0] && f < K.riser[0] && k % 8 === 7 ? 12 : 0);
    const s0 = f2s(f), freq = mtof(n), pan = (k % 2 ? 0.35 : -0.35);
    const open = 600 + 900 * bedOpen(s0) + 3000 * Math.min(1, f / 600);
    let ph = 0;
    for (let i = 0; i < SR * 0.3 && s0 + i < N; i++) {
      const tt = i / SR, dt = freq / SR;
      ph += dt; ph -= Math.floor(ph);
      const s = (2 * ph - 1) - blep(ph, dt);
      const y = arpF(s, open * env(tt, 0.001, 0.06) + 300, 0.9).lp;
      const build = 1 + 0.4 * Math.min(1, Math.max(0, (f - SC.code[0]) / (K.riser[0] - SC.code[0])));
      const g = 0.14 * build * env(tt, 0.002, 0.11) * (0.55 + 0.45 * duck[s0 + i]);
      add(m, s0 + i, y * g * (1 - pan), y * g * (1 + pan));
    }
  }

  // Bass: 8ths on the root from the Plan press, ducked under the kick so the low end stays clean.
  const bassF = svf();
  for (let f = K.send; f < K.riser[0]; f += 14) {
    const root = CH[chordAt(f)][0], s0 = f2s(f), freq = mtof(root);
    let ph = 0;
    for (let i = 0; i < 14 * SPF && s0 + i < N; i++) {
      const tt = i / SR, dt = freq / SR; ph += dt; ph -= Math.floor(ph);
      const s = (2 * ph - 1) - blep(ph, dt) + 0.5 * Math.sin(TAU * ph);
      const y = bassF(s, 320 + 900 * env(tt, 0.002, 0.05), 1.0).lp;
      add(m, s0 + i, y * 0.13 * env(tt, 0.003, 0.14) * Math.pow(duck[s0 + i], 1.5));
    }
  }
  // Under the drop: one low C (65.4 Hz, the boom is tuned to it), long.
  { const s0 = f2s(K.logo), freq = mtof(36); let ph = 0;
    for (let i = 0; s0 + i < N; i++) { const tt = i / SR; ph += freq / SR;
      add(m, s0 + i, Math.sin(TAU * ph) * 0.05 * env(tt, 0.004, 0.9)); } }

  addKicks(m);
  // Shaker (air) under the hook and the plan: soft 16ths, so the top end isn't empty.
  const shF = svf();
  for (let f = 0, k = 0; f < SC.code[0]; f += 7, k++) {
    const s0 = f2s(f), acc = k % 2 ? 0.5 : 0.85;
    for (let i = 0; i < SR * 0.06 && s0 + i < N; i++) {
      const tt = i / SR, y = shF(rnd(), 7000, 0.7).hp;
      add(m, s0 + i, y * 0.08 * acc * env(tt, 0.004, 0.022), y * 0.09 * acc * env(tt, 0.004, 0.022));
    }
  }
  // Under the hook: a soft sub pulse on each beat instead of the kick.
  for (let f = 0; f < K.send; f += T.beatFrames) { const s0 = f2s(f), fr = mtof(33);
    for (let i = 0; i < SR * 0.25; i++) { const tt = i / SR; add(m, s0 + i, 0.16 * Math.sin(TAU * fr * tt) * env(tt, 0.02, 0.1)); } }
  // Clap on 2 and 4 from the NUI on.
  const clapF = svf();
  for (let f = SC.nui[0] + 28; f < K.riser[0]; f += 56) {
    const s0 = f2s(f);
    for (let i = 0; i < SR * 0.25 && s0 + i < N; i++) {
      const tt = i / SR;
      const burst = env(tt, 0.0005, 0.006) + 0.8 * env(tt - 0.011, 0.0005, 0.006) + 0.7 * env(tt - 0.022, 0.0005, 0.05);
      const y = clapF(rnd(), 1500, 1.2).bp;
      add(m, s0 + i, y * burst * 0.14, y * burst * 0.125);
    }
  }
  // Hats: offbeat 8ths from the build, 16ths from the NUI on.
  const hatF = svf();
  for (let f = K.send + 14; f < K.riser[0]; f += (f >= SC.checks[0] ? 7 : 28)) {
    if (f >= SC.code[0] && f < SC.nui[0]) continue;   // thinned under the code close-up
    const s0 = f2s(f), off = (f - K.send) % 28 === 14, acc = off ? 1 : 0.5;
    for (let i = 0; i < SR * 0.05 && s0 + i < N; i++) {
      const tt = i / SR, y = hatF(rnd(), 9000, 0.8).hp;
      const hb = 1 + 0.4 * Math.min(1, (f - K.send) / (K.riser[0] - K.send));
      add(m, s0 + i, y * 0.085 * hb * acc * env(tt, 0.0003, 0.013), y * 0.095 * hb * acc * env(tt, 0.0003, 0.013));
    }
  }
  // Fills: a short tom run into the NUI and into the checks.
  const tomF = svf();
  for (const [f0, notes] of [[SC.nui[0] - 14, [52, 48, 45]], [SC.board[0] - 14, [55, 52, 48]]]) {
    notes.forEach((n, j) => { const s0 = f2s(f0 + j * 4.67), fr = mtof(n);
      for (let i = 0; i < SR * 0.18 && s0 + i < N; i++) { const tt = i / SR;
        const y = 0.3 * Math.sin(TAU * fr * tt * (1 + 0.5 * Math.exp(-tt * 30))) * env(tt, 0.001, 0.07) + 0.06 * tomF(rnd(), 2000, 1).bp * env(tt, 0.0005, 0.02);
        add(m, s0 + i, y); } });
  }
  // Riser into the drop: noise through a rising band-pass + a snare roll that speeds up.
  const riseF = svf();
  { const s0 = f2s(K.riser[0]), len = f2s(K.riser[1]) - s0;
    const dk = Math.round(0.1 * SR);
    const gap = 2 * SPF;
    for (let i = 0; i < len - gap; i++) { const p = i / len, y = riseF(rnd(), 400 + 4100 * p * p, 2).bp; add(m, s0 + i, y * 0.1 * p * p * (i > len - dk ? Math.max(0, (len - gap - i) / (dk - gap)) : 1)); }
    const snF = svf();
    for (const f of [728, 742, 756, 763, 770, 773.5, 777, 779.5]) {
      const a = f2s(f), p = (f - 728) / 56;
      for (let i = 0; i < SR * 0.12 && a + i < f2s(K.logo) - 2 * SPF; i++) {
        const tt = i / SR, y = snF(rnd(), 2200, 0.9).bp;
        add(m, a + i, (y * 0.5 + 0.25 * Math.sin(TAU * 190 * tt)) * env(tt, 0.0005, 0.04) * (0.12 + 0.1 * p));
      }
    }
  }
  // Crash on the drop, and a last stab + crash on beat 30 that rings out to the end.
  const crF = [svf(), svf()], crL = [svf(), svf()];
  for (const [f, g, d] of [[K.logo, 0.16, 0.28], [840, 0.045, 0.22]]) {
    const s0 = f2s(f);
    for (let i = 0; s0 + i < N; i++) { const tt = i / SR, e = g * env(tt, 0.008, d);
      add(m, s0 + i, crL[0](crF[0](rnd(), 4500, 0.6).hp, 8500, 0.7).lp * e, crL[1](crF[1](rnd(), 4500, 0.6).hp, 8500, 0.7).lp * e); }
  }
  { const s0 = f2s(K.logo), F = svf();
    for (let i = 0; i < SR * 0.3 && s0 + i < N; i++) { const tt = i / SR;
      const burst = 0.45 * env(tt, 0.006, 0.02) + 0.5 * env(tt - 0.012, 0.006, 0.16);
      add(m, s0 + i, F(rnd(), 1800, 0.9).bp * burst * 0.6 + 0.2 * Math.sin(TAU * 210 * tt) * env(tt, 0.001, 0.07)); } }
  { const s0 = f2s(K.logo); const notes = [60, 64, 67, 71, 74, 79]; const ph = notes.map(() => 0); const F = svf();
    for (let i = 0; i < SR * 1.2 && s0 + i < N; i++) { const tt = i / SR; let y = 0;
      notes.forEach((n, j) => { const fr = mtof(n); ph[j] += fr / SR; ph[j] -= Math.floor(ph[j]); y += (2 * ph[j] - 1) - blep(ph[j], fr / SR); });
      add(m, s0 + i, F(y, 4200 * env(tt, 0.01, 0.22) + 600, 0.8).lp * 0.15 * env(tt, 0.06, 0.5)); } }
  { const s0 = f2s(840); const notes = [48, 55, 60, 64, 67, 71]; const ph = notes.map(() => 0); const F = svf();
    for (let i = 0; s0 + i < N; i++) { const tt = i / SR; let y = 0;
      notes.forEach((n, j) => { const fr = mtof(n); ph[j] += fr / SR; ph[j] -= Math.floor(ph[j]); y += (2 * ph[j] - 1) - blep(ph[j], fr / SR); });
      const v = F(y, 2400 * env(tt, 0.002, 0.3) + 400, 0.8).lp * 0.032 * env(tt, 0.003, 0.7); add(m, s0 + i, v); } }

  reverb(m, 0.22, 1.1);
  // A 30 Hz high-pass on the bus keeps the sub from piling up under the kick.
  for (const ch of ['L', 'R']) {
    const F = svf(), B = svf(), Hs = svf(); const x = m[ch];
    for (let i = 0; i < N; i++) { let y = F(x[i], 30, 0.7).hp; y -= 0.2 * B(y, 80, 1.0).bp; y += 1.25 * Hs(y, 5000, 0.7).hp; x[i] = y * busGain(i); }
  }
  const fade = Math.round(0.15 * SR), ramp = Math.round(0.008 * SR);
  for (let i = 0; i < fade; i++) { const g = i / fade; m.L[N - 1 - i] *= g; m.R[N - 1 - i] *= g; }
  for (let i = 0; i < ramp; i++) { const g = i / ramp; m.L[i] *= g; m.R[i] *= g; }   // no click at t = 0
  return m;
}

// The arc: the music sits a little lower under the hook and rides up ~3 dB from the NUI to the riser.
function busGain(i) { const f = i / SPF; return f < K.send ? 0.9 : f < SC.checks[0] ? 0.93 : f < SC.board[0] ? 0.86 : f < K.riser[0] ? 0.86 + 0.34 * (f - SC.board[0]) / (K.riser[0] - SC.board[0]) : f < K.logo - 3 ? 1.2 : f < K.logo - 2 ? 1.2 - 0.95 * (f - K.logo + 3) : f < K.logo ? 0.25 : f < K.logo + 10 ? 0.95 : 0.9; }   // two frames of air before the hit

// ── effects: only for things that happen on screen, each in its own range ──
function sfx(transitions = true) {
  const s = stereo();
  // every voice ends with a 40 ms fade, so nothing stops mid-waveform
  const voice = (f, len, fn, pan = 0) => {
    const s0 = f2s(f), n = Math.round(len * SR), fo = Math.round(0.04 * SR);
    for (let i = 0; i < n && s0 + i < N; i++) {
      const y = fn(i / SR) * (i > n - fo ? (n - i) / fo : 1); add(s, s0 + i, y * (1 - pan), y * (1 + pan));
    }
  };
  // Keys: softer than round 1 and low-passed, one tick every 3–5 frames while the prompt types.
  const keyF = svf(), keyLP = svf();
  for (let f = K.typeStart + 2; f < K.typeEnd; ) {
    voice(f, 0.03, tt => keyLP(keyF(rnd(), 4200, 1.4).bp, 9000, 0.7).lp * 0.07 * env(tt, 0.0003, 0.004)
      + 0.015 * Math.sin(TAU * 2600 * tt) * env(tt, 0.0003, 0.003), rnd() * 0.3);
    f += 2 + Math.floor((rnd() + 1) * 1.2);
  }
  // Button presses: 6 dB lower than round 1, a short soft-clipped transient + body.
  const click = f => voice(f, 0.1, tt => Math.tanh(1.6 * (0.16 * Math.sin(TAU * 1250 * tt) * env(tt, 0.0006, 0.01)
    + 0.1 * Math.sin(TAU * (520 - 1800 * tt) * tt) * env(tt, 0.001, 0.025) + 0.1 * Math.sin(TAU * 1600 * tt) * env(tt, 0.0004, 0.006) + 0.12 * Math.sin(TAU * 3400 * tt) * env(tt, 0.0003, 0.004))) * 0.6);
  click(K.send);
  if (transitions) {
    // 112 — plan: an airy swish upward as the card grows out of the composer
    { const F = svf(); voice(K.send, 0.16, tt => F(rnd(), 5200 - 9000 * tt, 1.1).bp * 0.2 * env(tt, 0.002, 0.04)); }
    // 252 — files: a downward swish as the names leave the plan
    // 588 — board: the camera pulls back (a falling filtered swell) and four tiles settle
    { const F = svf(); voice(K.boardIn - 6, 0.5, tt => { const p = tt / 0.5; return F(rnd(), 3000 - 2400 * p, 1.4).bp * 0.13 * Math.sin(Math.PI * Math.min(1, p * 1.4)) ** 2; }); }
    [K.boardIn, ...K.boardTiles].forEach((f, n) => voice(f + 13, 0.1, tt => 0.11 * Math.sin(TAU * (2637 + 330 * n) * tt) * env(tt, 0.0008, 0.03)));
    // 364 — code: a low thunk as the row opens into the panel
    { const F = svf(); voice(K.codeIn, 0.3, tt => 0.16 * Math.sin(TAU * (140 * tt + 80 * (1 - Math.exp(-tt * 25)) / 25)) * env(tt, 0.002, 0.06)
      + F(rnd(), 700, 1.2).bp * 0.16 * env(tt, 0.001, 0.03) + 0.06 * Math.sin(TAU * 1800 * tt) * env(tt, 0.0005, 0.012)); }
    // 476 — NUI: a glassy rising sweep into the panel landing
    { const len = (A_NUI_LAND - K.nuiIn) / T.fps, F = svf(); voice(K.nuiIn, len, tt => { const p = tt / len; return (F(rnd(), 1500 + 4500 * p, 4).bp * 0.09 + 0.018 * Math.sign(Math.sin(TAU * (300 + 900 * p) * tt))) * Math.sin(Math.PI * p); }); }
    voice(K.nuiLand, 0.12, tt => 0.08 * Math.sin(TAU * 880 * tt) * env(tt, 0.001, 0.03));
    // 588 — checks: a soft swoosh as the panel rises
    { const F = svf(); voice(K.checksIn - 10, 0.22, tt => { const p = tt / 0.22; return F(rnd(), 2400 - 1600 * p, 2.2).bp * 0.12 * Math.sin(Math.PI * p); });
      voice(K.checksIn, 0.12, tt => 0.14 * Math.sin(TAU * (330 - 400 * tt) * tt) * env(tt, 0.001, 0.035) + 0.05 * Math.sin(TAU * 2200 * tt) * env(tt, 0.0004, 0.008)); }
    // 754–784 — the square flies to the mark: a rising whoosh that ends on the drop
    { const F = svf(), len = 0.55; voice(K.logo - len * T.fps, len, tt => { const p = tt / len; return F(rnd(), 600 + 5000 * p * p, 1.8).bp * 0.17 * p * p * Math.min(1, (len - tt) * T.fps / 2); }); }
  }
  // Price highlight: a dry marker tick.
  voice(K.priceMark, 0.06, tt => 0.08 * Math.sin(TAU * 2100 * tt) * env(tt, 0.0005, 0.012));
  voice(K.priceNote, 0.12, tt => 0.12 * (Math.sin(TAU * 1568 * tt) + 0.4 * Math.sin(TAU * 2352 * tt)) * env(tt, 0.001, 0.04));
  // Nine file ticks as the rows land, rising pentatonic.
  const penta = [0, 2, 4, 7, 9, 12, 14, 16, 19];
  K.fileLand.forEach((f, n) => {
    const fr = 1320 * 2 ** (penta[n] / 12);
    voice(f, 0.14, tt => 0.1 * (Math.sin(TAU * fr * tt) + 0.25 * Math.sin(TAU * 2 * fr * tt)) * env(tt, 0.001, 0.035), n % 2 ? 0.25 : -0.25);
  });
  // NUI rows: five quiet ticks, low-mid.
  K.nuiRows.forEach((f, n) => voice(f, 0.08, tt => 0.09 * Math.sin(TAU * (1760 + 220 * n) * tt) * env(tt, 0.001, 0.02)));
  // Check chimes: bell partials, pitch rising with each check.
  const bell = [0, 2, 4, 7, 9];
  K.checks.forEach((f, n) => { const fr = 1760 * 2 ** (bell[n] / 12);
    voice(f, 0.4, tt => 0.045 * (Math.sin(TAU * fr * tt) * env(tt, 0.001, 0.12) + 0.45 * Math.sin(TAU * fr * 2.76 * tt) * env(tt, 0.001, 0.05) + 0.25 * Math.sin(TAU * fr * 5.4 * tt) * env(tt, 0.001, 0.025))); });
  // No issues found: a resolved three-note chord.
  voice(K.clean, 1.1, tt => [1568, 1976, 2349].reduce((a, fr, i) =>
    a + (tt > i * 0.04 ? 0.06 * Math.sin(TAU * fr * (tt - i * 0.04)) * env(tt - i * 0.04, 0.002, 0.3) : 0), 0));
  // Logo impact, layered: a 60–120 Hz punch, a 1–4 kHz transient for small speakers, a sub tail tuned to the drop's low C.
  const trF = svf(), hp = svf();
  voice(K.logo, 1.2, tt => 0.1 * Math.sin(TAU * (65.4 * tt + 55 * (1 - Math.exp(-tt * 30)) / 30)) * env(tt, 0.0015, 0.12)
    + trF(rnd(), 2400, 0.8).bp * 0.4 * env(tt, 0.004, 0.05)
    + hp(0.06 * Math.sin(TAU * 65.4 * tt) * env(tt, 0.01, 0.5), 40, 0.7).hp);
  // URL and offer: two bright ticks, up where the music isn't.
  voice(K.url, 0.1, tt => 0.14 * Math.sin(TAU * 3136 * tt) * env(tt, 0.0005, 0.025));
  voice(K.cta, 0.1, tt => 0.11 * Math.sin(TAU * 3520 * tt) * env(tt, 0.0005, 0.025));
  return s;
}

function writeWav(file, buf) {
  const n = N, b = Buffer.alloc(44 + n * 8);
  b.write('RIFF', 0); b.writeUInt32LE(36 + n * 8, 4); b.write('WAVEfmt ', 8);
  b.writeUInt32LE(16, 16); b.writeUInt16LE(3, 20); b.writeUInt16LE(2, 22);
  b.writeUInt32LE(SR, 24); b.writeUInt32LE(SR * 8, 28); b.writeUInt16LE(8, 32); b.writeUInt16LE(32, 34);
  b.write('data', 36); b.writeUInt32LE(n * 8, 40);
  for (let i = 0; i < n; i++) { b.writeFloatLE(buf.L[i], 44 + i * 8); b.writeFloatLE(buf.R[i], 48 + i * 8); }
  fs.writeFileSync(file, b);
}

writeWav(path.join(OUT, 'music.wav'), music());
writeWav(path.join(OUT, 'sfx.wav'), sfx());
// The event hits alone, for measuring sync (a transition swell would mask the click under it).
writeWav(path.join(OUT, 'sfx-events.wav'), sfx(false));
// The kick alone, for measuring the beat grid.
{ const k = stereo(); addKicks(k); writeWav(path.join(OUT, 'kick.wav'), k); }
fs.writeFileSync(path.join(OUT, 'cues.json'), JSON.stringify({ kicks, transitions: T.transitions, act: T.act }, null, 1));
console.log(`stems: ${OUT}/music.wav, ${OUT}/sfx.wav (${T.duration}s @ ${SR} Hz)`);
