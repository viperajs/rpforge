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
// A minor → relative major. Bars of 112 frames. Chords: [bass midi, pad notes].
const CH = {
  Am9: [45, [57, 60, 64, 67, 71]],
  Fmaj9: [41, [53, 57, 60, 64, 67]],
  Cadd9: [48, [55, 60, 62, 64, 67]],
  G6: [43, [55, 59, 62, 64, 67]],
  Cmaj9: [36, [60, 64, 67, 71, 74]],
};
// [start frame, end frame, chord]
const PROG = [
  [0, 112, 'Am9'], [112, 224, 'Fmaj9'], [224, 336, 'Cadd9'], [336, 448, 'G6'],
  [448, 560, 'Am9'], [560, 672, 'Fmaj9'], [672, 728, 'G6'], [728, 900, 'Cmaj9'],
];
const chordAt = f => PROG.find(([a, b]) => f >= a && f < b)[2];

const K = T.act;
const kicks = [];
for (let f = T.scenes.plan[0]; f < K.clean; f += T.beatFrames) kicks.push(f);
for (let f = K.logo; f < K.logo + 2 * T.beatFrames; f += T.beatFrames) kicks.push(f);

// Kick-driven sidechain gain (0.35 at the hit → 1 within ~a beat).
const duck = new Float32Array(N).fill(1);
for (const f of kicks) {
  const s0 = f2s(f);
  for (let i = 0; i < BEAT_S && s0 + i < N; i++) duck[s0 + i] = Math.min(duck[s0 + i], 1 - 0.65 * Math.exp(-i / (SR * 0.09)));
}

function music() {
  const m = stereo();

  // Pad: four detuned saws per note, slow attack, lowpass that opens over the film.
  const padF = [svf(), svf()];
  for (const [a, b, name] of PROG) {
    const notes = CH[name][1], s0 = f2s(a), len = f2s(b) - s0 + f2s(18);
    const phases = notes.map(() => [0, 0.31, 0.57, 0.83]);
    for (let i = 0; i < len && s0 + i < N; i++) {
      const tt = i / SR, x0 = (s0 + i) / N;
      const att = Math.min(1, tt / 0.12), rel = i > len - f2s(18) ? (len - i) / f2s(18) : 1;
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
      const fc = 650 + 2400 * Math.pow(x0, 1.4) + (a >= K.logo ? 1800 : 0);
      const g = 0.024 * att * rel * duck[s0 + i];
      add(m, s0 + i, padF[0](l, fc, 0.8).lp * g, padF[1](r, fc, 0.8).lp * g);
    }
  }

  // Plucked arp: 16ths over the chord tones, an octave up, ping-ponged.
  const arpF = svf();
  const pattern = [0, 2, 4, 1, 3, 4, 2, 1];
  for (let f = 0, k = 0; f < T.frames - 30; f += 7, k++) {
    if (f >= K.riser[0] && f < K.logo) continue;              // the riser owns this stretch
    if (f >= K.logo && k % 2) continue;                       // sparser at the end
    const notes = CH[chordAt(f)][1];
    const n = notes[pattern[k % 8] % notes.length] + 12;
    const s0 = f2s(f), freq = mtof(n), pan = (k % 2 ? 0.35 : -0.35);
    const open = 900 + 3800 * Math.min(1, f / 600);
    let ph = 0;
    for (let i = 0; i < SR * 0.32 && s0 + i < N; i++) {
      const tt = i / SR, dt = freq / SR;
      ph += dt; ph -= Math.floor(ph);
      const s = (2 * ph - 1) - blep(ph, dt);
      const y = arpF(s, open * env(tt, 0.001, 0.06) + 300, 0.9).lp;
      const g = 0.15 * env(tt, 0.002, 0.11) * (f < T.scenes.plan[0] ? 1.1 : 1) * (0.55 + 0.45 * duck[s0 + i]);
      add(m, s0 + i, y * g * (1 - pan), y * g * (1 + pan));
    }
  }

  // Bass: 8ths on the root from the drop of the drums, saw through a lowpass, ducked.
  const bassF = svf();
  for (let f = T.scenes.plan[0]; f < K.clean + 56; f += 14) {
    if (f >= K.riser[0] + 28) break;
    const root = CH[chordAt(f)][0], s0 = f2s(f), freq = mtof(root);
    let ph = 0;
    for (let i = 0; i < 14 * SPF && s0 + i < N; i++) {
      const tt = i / SR, dt = freq / SR; ph += dt; ph -= Math.floor(ph);
      const s = (2 * ph - 1) - blep(ph, dt) + 0.6 * Math.sin(TAU * ph);
      const y = bassF(s, 380 + 900 * env(tt, 0.002, 0.05), 1.1).lp;
      add(m, s0 + i, y * 0.15 * env(tt, 0.003, 0.16) * duck[s0 + i]);
    }
  }
  // Final low C under the drop, long.
  { const s0 = f2s(K.logo), freq = mtof(36); let ph = 0;
    for (let i = 0; s0 + i < N; i++) { const tt = i / SR; ph += freq / SR;
      add(m, s0 + i, Math.sin(TAU * ph) * 0.16 * env(tt, 0.004, 1.1) * duck[s0 + i]); } }

  // Kick.
  for (const f of kicks) {
    const s0 = f2s(f);
    for (let i = 0; i < SR * 0.4 && s0 + i < N; i++) {
      const tt = i / SR, ph = TAU * (46 * tt + 120 * (1 - Math.exp(-tt * 32)) / 32);
      add(m, s0 + i, 0.42 * Math.sin(ph) * env(tt, 0.0015, 0.13) + 0.08 * rnd() * env(tt, 0.0005, 0.004));
    }
  }
  // Clap on 2 and 4 from the code scene to the clean stamp.
  const clapF = svf();
  for (let f = K.codeIn + 28; f < K.clean; f += 56) {
    const s0 = f2s(f);
    for (let i = 0; i < SR * 0.25 && s0 + i < N; i++) {
      const tt = i / SR;
      const burst = env(tt, 0.0005, 0.006) + 0.8 * env(tt - 0.011, 0.0005, 0.006) + 0.7 * env(tt - 0.022, 0.0005, 0.05);
      const y = clapF(rnd(), 1500, 1.2).bp;
      add(m, s0 + i, y * burst * 0.33, y * burst * 0.3);
    }
  }
  // Hats: offbeat 8ths from the files scene, 16ths in the checks.
  const hatF = svf();
  for (let f = T.scenes.files[0] + 14; f < K.riser[0]; f += (f >= T.scenes.checks[0] ? 7 : 28)) {
    const s0 = f2s(f), acc = (f - T.scenes.files[0]) % 28 === 14 ? 1 : 0.55;
    for (let i = 0; i < SR * 0.05 && s0 + i < N; i++) {
      const tt = i / SR, y = hatF(rnd(), 9000, 0.8).hp;
      add(m, s0 + i, y * 0.07 * acc * env(tt, 0.0003, 0.012), y * 0.08 * acc * env(tt, 0.0003, 0.012));
    }
  }
  // Riser into the drop: noise through a rising band-pass + a snare roll that speeds up.
  const riseF = svf();
  { const s0 = f2s(K.riser[0]), len = f2s(K.riser[1]) - s0;
    for (let i = 0; i < len; i++) {
      const p = i / len, y = riseF(rnd(), 400 + 7000 * p * p, 2).bp;
      add(m, s0 + i, y * 0.16 * p * p, y * 0.16 * p * p);
    }
    const snF = svf();
    for (const f of [672, 686, 700, 707, 714, 717.5, 721, 724.5]) {
      const a = f2s(f);
      for (let i = 0; i < SR * 0.12 && a + i < f2s(K.logo); i++) {
        const tt = i / SR, y = snF(rnd(), 2200, 0.9).bp;
        const p = (f - 672) / 56;
        add(m, a + i, (y * 0.5 + 0.25 * Math.sin(TAU * 190 * tt)) * env(tt, 0.0005, 0.04) * (0.12 + 0.2 * p));
      }
    }
  }
  // Crash on the drop: long, high-passed noise.
  const crF = svf();
  { const s0 = f2s(K.logo);
    for (let i = 0; s0 + i < N; i++) {
      const tt = i / SR, y = crF(rnd(), 6500, 0.6).hp;
      add(m, s0 + i, y * 0.09 * env(tt, 0.001, 0.9), crF(rnd(), 6500, 0.6).hp * 0.09 * env(tt, 0.001, 0.9));
    }
  }

  reverb(m, 0.22, 1.1);
  // Tail fade over the last 0.25 s so the file ends clean.
  const fade = Math.round(0.25 * SR);
  for (let i = 0; i < fade; i++) { const g = i / fade; m.L[N - 1 - i] *= g; m.R[N - 1 - i] *= g; }
  return m;
}

// ── effects: only for things that happen on screen ──────────────────────
function sfx(whooshes = true) {
  const s = stereo();
  const voice = (f, len, fn, pan = 0) => {
    const s0 = f2s(f);
    for (let i = 0; i < len * SR && s0 + i < N; i++) {
      const y = fn(i / SR); add(s, s0 + i, y * (1 - pan), y * (1 + pan));
    }
  };
  // Keys: one tick roughly every 3–5 frames while the prompt types (seeded jitter).
  const keyF = svf();
  for (let f = K.typeStart + 2; f < K.typeEnd; ) {
    voice(f, 0.03, tt => keyF(rnd(), 5200, 1.4).bp * 0.11 * env(tt, 0.0003, 0.004)
      + 0.025 * Math.sin(TAU * 3100 * tt) * env(tt, 0.0003, 0.003), rnd() * 0.3);
    f += 3 + Math.floor((rnd() + 1) * 1.2);
  }
  // Button presses: a dry click + a short body.
  const click = f => voice(f, 0.12, tt => 0.32 * Math.sin(TAU * 1250 * tt) * env(tt, 0.0004, 0.012)
    + 0.2 * Math.sin(TAU * (520 - 1800 * tt) * tt) * env(tt, 0.001, 0.03) + 0.06 * rnd() * env(tt, 0.0002, 0.002));
  click(K.send); click(K.generatePress);
  // One soft whoosh per scene change, peaking on the cut.
  for (const f of whooshes ? T.whooshes : []) {
    const F = svf(), len = 0.42, pre = 0.26;
    voice(f - pre * T.fps, len, tt => {
      const p = tt / len, a = Math.sin(Math.PI * Math.min(1, tt / (pre * 2))) ** 2;
      return F(rnd(), 500 + 2600 * Math.sin(Math.PI * p), 1.6).bp * 0.24 * a;
    });
  }
  // Nine file blips, rising pentatonic, high-mid so they sit above the arp.
  const penta = [0, 2, 4, 7, 9, 12, 14, 16, 19];
  K.fileDrops.forEach((f, n) => {
    const fr = 1320 * 2 ** (penta[n] / 12);
    voice(f, 0.14, tt => 0.1 * (Math.sin(TAU * fr * tt) + 0.25 * Math.sin(TAU * 2 * fr * tt)) * env(tt, 0.001, 0.035), n % 2 ? 0.25 : -0.25);
  });
  // Check ticks: glassy, 2.6 kHz with a fifth on top.
  for (const f of K.checks) voice(f, 0.25, tt => 0.11 * (Math.sin(TAU * 2637 * tt) + 0.5 * Math.sin(TAU * 3951 * tt)) * env(tt, 0.0008, 0.06));
  // Clean stamp: a three-note bell.
  voice(K.clean, 1.1, tt => [1568, 1976, 2637].reduce((a, fr, i) =>
    a + (tt > i * 0.045 ? 0.07 * Math.sin(TAU * fr * (tt - i * 0.045)) * env(tt - i * 0.045, 0.002, 0.28) : 0), 0));
  // Logo impact: a low thump and a breath of air.
  const airF = svf();
  voice(K.logo, 1.4, tt => 0.5 * Math.sin(TAU * (38 * tt + 70 * (1 - Math.exp(-tt * 18)) / 18)) * env(tt, 0.002, 0.32)
    + airF(rnd(), 3500, 0.7).bp * 0.05 * env(tt, 0.004, 0.25));
  // URL and call to action: two quiet ticks as they land.
  for (const f of [K.url, K.cta]) voice(f, 0.08, tt => 0.06 * Math.sin(TAU * 1760 * tt) * env(tt, 0.0005, 0.02));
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
// The event hits alone, for measuring sync (a whoosh's rise would mask the click under it).
writeWav(path.join(OUT, 'sfx-events.wav'), sfx(false));
fs.writeFileSync(path.join(OUT, 'cues.json'), JSON.stringify({ kicks, whooshes: T.whooshes, act: T.act }, null, 1));
console.log(`stems: ${OUT}/music.wav, ${OUT}/sfx.wav (${T.duration}s @ ${SR} Hz)`);
