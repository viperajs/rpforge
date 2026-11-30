/**
 * Soundtrack for a looping scene (scenes/build-loop.html): every sound is made
 * here in code, nothing sampled or licensed. 48 kHz stereo, 16-bit WAV.
 *
 * The scene lists its contacts in window.CUES ({t, k, n}) and its music in
 * window.MUSIC ({bpm, bars}); this renders the hits on those times and a 4-bar
 * loop under them: kick on 1 and 3, closed hat on eighths, a plucked bass in
 * A minor.
 *
 * Levels: the music is brought to MUSIC_LUFS (measured with ffmpeg's ebur128),
 * the hits to a peak of HIT_PEAK_DB, and the music drops DUCK_DB under every
 * hit except the key taps (sixteen a second would hold it down for the whole
 * typing run).
 *
 * The film loops, so the audio does too: a sound that rings past the end
 * continues at the start, and the last bar leads into the first.
 */
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const SR = 48000;
const MUSIC_LUFS = -18, HIT_PEAK_DB = -3, DUCK_DB = -4;
const TAU = 2 * Math.PI;
const db = x => Math.pow(10, x / 20);

// Deterministic noise: the same film gives the same file on every run.
function noise(seed) {
  let s = (seed * 2654435761) >>> 0 || 1;
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 2 ** 31 - 1; };
}
const voice = (seconds, fn) => { const n = Math.round(seconds * SR), a = new Float32Array(n); for (let i = 0; i < n; i++) a[i] = fn(i / SR, i); return a; };
const decay = (x, tau, attack = 0.0008) => (x < attack ? x / attack : Math.exp(-(x - attack) / tau));
// One-pole high-pass over a finished voice (in place).
function highpass(a, hz) { const k = Math.exp(-TAU * hz / SR); let lp = 0; for (let i = 0; i < a.length; i++) { lp = k * lp + (1 - k) * a[i]; a[i] -= lp; } return a; }
function lowpass(a, hz) { const k = Math.exp(-TAU * hz / SR); let lp = 0; for (let i = 0; i < a.length; i++) { lp = k * lp + (1 - k) * a[i]; a[i] = lp; } return a; }
const semis = n => Math.pow(2, n / 12);
const A_MINOR_PENTA = [0, 3, 5, 7, 10, 12, 15, 17];

/* ------------------------------------------------------------------ hits */
const HITS = {
  // Cursor press: a soft, low click.
  click: () => { const r = noise(11); const a = voice(0.09, x => 0.55 * Math.sin(TAU * (210 * x + 380 * 0.008 * (1 - Math.exp(-x / 0.008)))) * decay(x, 0.016) + 0.35 * r() * decay(x, 0.0025)); return lowpass(a, 3200); },
  // Ball landing: a short wooden tick — three inharmonic partials that die fast.
  wood: () => { const r = noise(23); return voice(0.16, x =>
    0.62 * Math.sin(TAU * 780 * x) * decay(x, 0.028) + 0.34 * Math.sin(TAU * 2140 * x + 0.4) * decay(x, 0.014) +
    0.16 * Math.sin(TAU * 4210 * x) * decay(x, 0.007) + 0.22 * r() * decay(x, 0.0015)); },
  // Key: a light tap, a touch different each time.
  key: e => { const r = noise(101 + e.i), f = 1700 + 420 * ((e.i * 7919) % 13) / 13; return highpass(voice(0.04, x =>
    0.5 * r() * decay(x, 0.0035, 0.0003) + 0.4 * Math.sin(TAU * f * x) * decay(x, 0.006, 0.0003)), 900); },
  // File row: a small pitched tick that climbs the scale with the counter.
  row: e => { const f = 440 * semis(A_MINOR_PENTA[e.n % 8]); return voice(0.3, x =>
    (0.8 * Math.sin(TAU * f * x) + 0.22 * Math.sin(TAU * 2 * f * x)) * decay(x, 0.05, 0.0015)); },
  // Check pill: a higher tick.
  tick: e => { const f = 880 * semis([0, 3, 5, 7, 10][e.n % 5]); return voice(0.28, x =>
    (0.8 * Math.sin(TAU * f * x) + 0.2 * Math.sin(TAU * 3 * f * x)) * decay(x, 0.04, 0.001)); },
  // The finding: an amber buzz — two low saws a semitone apart.
  buzz: () => { const saw = (f, x) => { let s = 0; for (let k = 1; k <= 14; k++) s += Math.sin(TAU * k * f * x) / k; return s; };
    return lowpass(voice(0.26, x => 0.5 * (saw(110, x) + saw(116.54, x)) * Math.min(1, x / 0.006) * (x < 0.19 ? 1 : Math.exp(-(x - 0.19) / 0.02))), 2600); },
  // The fix and the result: a bright two-note chime, the second a sixteenth later.
  chime: e => { const [f1, f2] = e.n ? [880, 1318.51] : [659.26, 880];
    const bell = (f, x) => (x < 0 ? 0 : (Math.sin(TAU * f * x) * decay(x, 0.3, 0.002) + 0.38 * Math.sin(TAU * 2 * f * x) * decay(x, 0.16, 0.002) + 0.16 * Math.sin(TAU * 3.01 * f * x) * decay(x, 0.08, 0.002)));
    return voice(1.5, x => 0.6 * bell(f1, x) + 0.7 * bell(f2, x - 0.125)); },
};
const HIT_GAIN = { click: 0.6, wood: 1, key: 0.2, row: 0.42, tick: 0.45, buzz: 0.62, chime: 0.7 };

/* ----------------------------------------------------------------- music */
const kick = () => { const r = noise(5); return voice(0.32, x =>
  Math.sin(TAU * (54 * x + 130 * 0.03 * (1 - Math.exp(-x / 0.03)))) * decay(x, 0.1, 0.001) + 0.2 * r() * decay(x, 0.002)); };
const hat = seed => { const r = noise(seed); return highpass(highpass(voice(0.09, x => r() * decay(x, 0.016, 0.0005)), 7000), 7000); };
// Plucked string (Karplus-Strong) with a sine under it, so the bass still reads on a phone speaker.
function pluck(freq, seconds, seed) {
  const r = noise(seed), n = Math.round(SR / freq), buf = new Float32Array(n);
  let lp = 0; for (let i = 0; i < n; i++) { lp = 0.55 * lp + 0.45 * r(); buf[i] = lp; }
  let j = 0;
  return voice(seconds, (x, i) => {
    const cur = buf[j], nxt = buf[(j + 1) % n]; buf[j] = 0.4985 * (cur + nxt); j = (j + 1) % n;
    const rel = x > seconds - 0.04 ? (seconds - x) / 0.04 : 1;
    return (1.5 * cur + 0.55 * Math.sin(TAU * freq * x) * decay(x, 0.2, 0.004) + 0.3 * Math.sin(TAU * 2 * freq * x) * decay(x, 0.12, 0.004)) * rel;
  });
}
const NOTE = { E2: 82.41, F2: 87.31, G2: 98, A2: 110, B2: 123.47, C3: 130.81, D3: 146.83, E3: 164.81 };
// One bar is eight eighths. Am, Am, F, G -> E, which leads back to A.
const BASS = {
  1: ['A2', null, 'A2', 'E3', 'A2', null, 'C3', 'E3'],
  2: ['A2', null, 'A2', 'G2', 'A2', null, 'C3', 'D3'],
  3: ['F2', null, 'F2', 'C3', 'F2', null, 'A2', 'C3'],
  4: ['G2', null, 'G2', 'D3', 'E2', null, 'B2', 'E3'],
};

/* ------------------------------------------------------------------- mix */
function render({ cues, music, duration, ffmpeg }) {
  const N = Math.round(duration * SR);
  const stem = () => ({ L: new Float32Array(N), R: new Float32Array(N) });
  // A sound that runs past the end carries on at the start: the film loops.
  const add = (s, t, a, gain = 1, pan = 0) => { const s0 = Math.round(t * SR);
    for (let i = 0; i < a.length; i++) { const k = ((s0 + i) % N + N) % N; s.L[k] += a[i] * gain * (1 - pan); s.R[k] += a[i] * gain * (1 + pan); } };

  const mus = stem(), beat = 60 / music.bpm, eighth = beat / 2, bar = 4 * beat;
  const K = kick();
  music.bars.forEach((which, b) => {
    const t0 = b * bar;
    add(mus, t0, K, 0.55); add(mus, t0 + 2 * beat, K, 0.55);                       // kick on 1 and 3
    for (let e = 0; e < 8; e++) {
      add(mus, t0 + e * eighth, hat(31 + b * 8 + e), e % 2 ? 0.4 : 0.26, e % 2 ? 0.18 : -0.12);   // closed hat on eighths
      const n = BASS[which][e];
      if (n) add(mus, t0 + e * eighth, pluck(NOTE[n], BASS[which][e + 1] === null ? 0.46 : 0.24, 700 + b * 8 + e), 0.62);
    }
  });

  const hits = stem();
  let keyIndex = 0;
  for (const c of cues) {
    const e = { ...c, i: c.k === 'key' ? keyIndex++ : 0 };
    const a = HITS[c.k](e);
    add(hits, c.t, a, HIT_GAIN[c.k], c.k === 'key' ? 0.25 * (((e.i * 37) % 9) / 4 - 1) : 0);
  }

  // Music to its loudness, hits to their peak.
  const peakOf = s => { let p = 0; for (let i = 0; i < N; i++) p = Math.max(p, Math.abs(s.L[i]), Math.abs(s.R[i])); return p; };
  const scale = (s, g) => { for (let i = 0; i < N; i++) { s.L[i] *= g; s.R[i] *= g; } };
  scale(mus, 0.5 / peakOf(mus));
  scale(mus, db(MUSIC_LUFS - loudness(wav(mus, N), ffmpeg)));
  scale(hits, db(HIT_PEAK_DB) / peakOf(hits));

  // Duck the music under each hit: down in 4 ms, held 70 ms, back over 150 ms.
  const duck = new Float32Array(N).fill(1), depth = 1 - db(DUCK_DB);
  const A = 0.004, HOLD = 0.07, REL = 0.15;
  for (const c of cues) {
    if (c.k === 'key') continue;
    for (let i = Math.round(-A * SR); i < (HOLD + REL) * SR; i++) {
      const x = i / SR, d = x < 0 ? 1 + x / A : x < HOLD ? 1 : 0.5 * (1 + Math.cos(Math.PI * (x - HOLD) / REL));
      const k = ((Math.round(c.t * SR) + i) % N + N) % N;
      duck[k] = Math.min(duck[k], 1 - depth * d);
    }
  }
  const out = stem();
  for (let i = 0; i < N; i++) { out.L[i] = mus.L[i] * duck[i] + hits.L[i]; out.R[i] = mus.R[i] * duck[i] + hits.R[i]; }
  let peak = peakOf(out);
  const rawPeak = peak, musicPeak = peakOf(mus);
  if (peak > db(-1)) { scale(out, db(-1) / peak); peak = db(-1); }      // never clip

  const file = wav(out, N);
  const report = {
    sampleRate: SR, seconds: N / SR,
    musicLufs: +loudness(wav(mus, N), ffmpeg).toFixed(2),
    hitPeakDb: +(20 * Math.log10(peakOf(hits))).toFixed(2),
    musicPeakDb: +(20 * Math.log10(musicPeak)).toFixed(2),
    mixPeakBeforeCapDb: +(20 * Math.log10(rawPeak)).toFixed(2),
    mixPeakDb: +(20 * Math.log10(peak)).toFixed(2),
    mixLufs: +loudness(file, ffmpeg).toFixed(2),
    duckDb: DUCK_DB, hits: cues.length,
  };
  return { wav: file, report };
}

function wav(s, N) {
  const buf = Buffer.alloc(44 + N * 4);
  buf.write('RIFF', 0); buf.writeUInt32LE(36 + N * 4, 4); buf.write('WAVEfmt ', 8);
  buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(2, 22);
  buf.writeUInt32LE(SR, 24); buf.writeUInt32LE(SR * 4, 28); buf.writeUInt16LE(4, 32); buf.writeUInt16LE(16, 34);
  buf.write('data', 36); buf.writeUInt32LE(N * 4, 40);
  const q = x => Math.round(Math.max(-1, Math.min(1, x)) * 32767);
  for (let i = 0; i < N; i++) { buf.writeInt16LE(q(s.L[i]), 44 + i * 4); buf.writeInt16LE(q(s.R[i]), 46 + i * 4); }
  return buf;
}

// Integrated loudness (EBU R 128) of a WAV buffer, measured by ffmpeg.
function loudness(buffer, ffmpeg) {
  const tmp = path.join(os.tmpdir(), `loop-sound-${process.pid}-${Date.now()}.wav`);
  fs.writeFileSync(tmp, buffer);
  // The loop is short, so measure three passes of it: the gate needs the run-up.
  const r = spawnSync(ffmpeg, ['-hide_banner', '-nostats', '-stream_loop', '2', '-i', tmp, '-af', 'ebur128', '-f', 'null', '-'], { encoding: 'utf8' });
  fs.unlinkSync(tmp);
  const m = /Integrated loudness:\s*I:\s*(-?[\d.]+) LUFS/.exec(r.stderr || '');
  if (!m) throw new Error('could not measure loudness: ' + (r.stderr || '').slice(-400));
  return Number(m[1]);
}

module.exports = { render, SR };

if (require.main === module) {
  // node loop-sound.js <cues.json> <out.wav> — cues.json is {cues, music, duration}
  const [src, out] = process.argv.slice(2);
  const { wav: file, report } = render({ ...JSON.parse(fs.readFileSync(src, 'utf8')), ffmpeg: path.join(__dirname, 'bin', 'ffmpeg') });
  fs.writeFileSync(out, file); console.log(report);
}
