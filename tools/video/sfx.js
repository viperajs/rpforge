/**
 * Синтезира саундтрак от списъка със звукови сигнали на сцената (window.SFX).
 *
 * Всичко е генерирано математически — без семпли, без музика от библиотека,
 * значи без copyright claim-ове. Изходът е 16-bit стерео WAV.
 *
 * Сигнал: { t: <сек>, k: <вид> } — видовете са ключовете на VOICES по-долу,
 * плюс { k: 'beat', t, end, bpm } за ритъма отдолу.
 *
 * Two more kinds (see synth()): { k: 'music', ... }, a whole bed on a tempo
 * grid, and { k: 'voice', src }, a recorded voice track the rest ducks under.
 */
const fs = require('fs');
const path = require('path');
const SR = 44100;

// Детерминиран шум — същото видео, същият звук при всяко пускане.
let seed = 1;
const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 2 ** 32 * 2 - 1; };

const env = (x, a, d) => (x < a ? x / a : Math.exp(-(x - a) / d));

// Всеки глас: (x = секунди от началото на сигнала, e = сигналът) → семпъл, или
// null след края си. `len` е колко да се рендерира.
const VOICES = {
  // Тежък удар: sine, който пада от 150 към 38 Hz, + кратък шумов изблик.
  impact: { len: 1.3, fn: x => {
    const ph = 2 * Math.PI * (38 * x + 112 * (1 - Math.exp(-x * 22)) / 22);
    return .95 * Math.sin(ph) * env(x, .002, .38) + .5 * rnd() * env(x, .001, .05); } },
  hit: { len: 2.6, fn: x => {
    const ph = 2 * Math.PI * (42 * x + 100 * (1 - Math.exp(-x * 18)) / 18);
    return .9 * Math.sin(ph) * env(x, .002, .9) + .35 * rnd() * env(x, .001, .12); } },
  stamp: { len: .35, fn: x => .7 * Math.sin(2 * Math.PI * 90 * x) * env(x, .001, .07) + .45 * rnd() * env(x, .001, .03) },
  thump: { len: .6, fn: x => {
    const ph = 2 * Math.PI * (55 * x + 90 * (1 - Math.exp(-x * 30)) / 30);
    return .75 * Math.sin(ph) * env(x, .002, .16) + .25 * rnd() * env(x, .001, .025); } },
  // Нарастващ шум + тон — води към среза в 2.0s.
  riser: { len: .6, fn: (x, e) => { const d = e.d || .5, p = Math.min(1, x / d);
    return x > d ? null : (.35 * rnd() * p * p + .25 * Math.sin(2 * Math.PI * (200 * x + 900 * x * x / d / 2)) * p) * p; } },
  // Цифров „глич“: квадратна вълна, която скача по честота на всеки 15 ms.
  glitch: { len: .28, fn: x => { const f = 180 + 1400 * ((Math.floor(x / .015) * 7919) % 13) / 13;
    return .16 * Math.sign(Math.sin(2 * Math.PI * f * x)) * env(x, .002, .09); } },
  whoosh: { len: .45, fn: x => { const p = x / .45; return .4 * rnd() * Math.sin(Math.PI * p) ** 2; } },
  key: { len: .04, fn: x => .22 * rnd() * env(x, .0005, .006) + .12 * Math.sin(2 * Math.PI * 2400 * x) * env(x, .0005, .004) },
  pop: { len: .25, fn: x => .55 * Math.sin(2 * Math.PI * (500 * x + 1400 * x * x)) * env(x, .002, .06) },
  // Кратко „блип“ за всеки готов файл; всеки следващ е по-висок (пентатоника).
  blip: { len: .22, fn: (x, e) => { const f = 660 * 2 ** ([0, 2, 4, 7, 9, 12, 14, 16][e.n % 8] / 12);
    return .3 * (Math.sin(2 * Math.PI * f * x) + .3 * Math.sin(4 * Math.PI * f * x)) * env(x, .002, .05); } },
  chime: { len: 1.2, fn: x => [880, 1108.73, 1318.51].reduce((s, f, i) =>
    s + (x > i * .06 ? .18 * Math.sin(2 * Math.PI * f * (x - i * .06)) * env(x - i * .06, .003, .35) : 0), 0) },
  kick: { len: .35, fn: x => { const ph = 2 * Math.PI * (48 * x + 110 * (1 - Math.exp(-x * 35)) / 35);
    return .5 * Math.sin(ph) * env(x, .001, .1); } },
  hat: { len: .06, fn: x => .09 * rnd() * env(x, .0005, .012) },
  // Hammer on an anvil: inharmonic partials that ring out, plus the strike.
  clang: { len: 1.5, fn: x => [587, 1481, 2217, 3520, 4699].reduce((s, f, i) =>
    s + .16 / (i + 1) ** .6 * Math.sin(2 * Math.PI * f * x) * Math.exp(-x * (3.5 + 2.6 * i)), 0) + .35 * rnd() * env(x, .0005, .012) },
  // A screen switching off: a tone that falls from 900 Hz to 40 Hz.
  powerdown: { len: .32, fn: x => { const d = .32, q = 1 - x / d;
    return .4 * Math.sin(2 * Math.PI * (40 * x + 860 * d / 3 * (1 - q * q * q))) * Math.min(1, x / .01) * q; } },
  coin: { len: .5, fn: (x, e) => { const f = (x < .07 ? 1568 : 2093) * 2 ** ((e.n || 0) / 12);
    return .2 * (Math.sin(2 * Math.PI * f * x) + .25 * Math.sin(6 * Math.PI * f * x)) * env(x < .07 ? x : x - .07, .002, .14); } },
  tick: { len: .03, fn: x => .1 * Math.sin(2 * Math.PI * 3200 * x) * env(x, .0005, .005) },
};

const SR_NOTE = m => 440 * 2 ** ((m - 69) / 12);
// name → [bass note, three chord tones] as MIDI numbers.
const CHORDS = { Fm: [29, 65, 68, 72], Db: [37, 65, 68, 73], Ab: [32, 63, 68, 72], Eb: [39, 63, 67, 70], Cm: [36, 63, 67, 72] };

/**
 * A music bed made of the same maths as the cues: kick, clap, hats, a bass, a
 * plucked arpeggio and a pad, on a grid of `bpm`.
 *
 *   { k: 'music', bpm: 120, gain: 1,
 *     chords: 'Fm Fm Db Db ...',          one per beat
 *     parts: [{ t, end, drums, bass, arp, pad, lift }] }   what plays when
 *
 * drums: 'full' (kick on every beat, clap on 2 and 4, hats), 'kick', 'hats'
 * or none; arp/pad/bass are levels (0..1); lift plays the arpeggio an octave up.
 */
function music(e, L, R, n) {
  const beat = 60 / e.bpm, six = beat / 4, chords = e.chords.trim().split(/\s+/), g0 = e.gain ?? 1;
  const chordAt = t => CHORDS[chords[Math.min(chords.length - 1, Math.max(0, Math.floor(t / beat + 1e-6)))]];
  const put = (t, len, pan, fn) => {
    const s0 = Math.round(t * SR), m = Math.round(len * SR);
    for (let i = 0; i < m && s0 + i < n; i++) { if (s0 + i < 0) continue;
      const y = fn(i / SR) * g0; L[s0 + i] += y * (1 - pan); R[s0 + i] += y * (1 + pan); }
  };
  const kicks = [];
  for (const p of e.parts) {
    const steps = Math.round((p.end - p.t) / six);
    for (let s = 0; s < steps; s++) {
      const t = p.t + s * six, gs = Math.round(t / six), onBeat = gs % 4 === 0, bt = Math.round(gs / 4);
      if (p.drums === 'full' || p.drums === 'kick') {
        if (onBeat) { kicks.push(t); put(t, .35, 0, VOICES.kick.fn); }
      }
      if (p.drums === 'full') {
        if (onBeat && bt % 2 === 1) put(t, .22, 0, x => [0, .011, .023].reduce((a, d) =>
          a + (x >= d ? .17 * rnd() * Math.exp(-(x - d) / .035) : 0), 0));
        if (gs % 4 === 2) put(t, .06, .3, x => .12 * rnd() * env(x, .0005, .014));
        else if (gs % 2 === 1) put(t, .04, -.3, x => .04 * rnd() * env(x, .0005, .007));
      }
      if (p.drums === 'hats' && gs % 2 === 0) put(t, .05, gs % 4 ? .3 : -.3, x => .07 * rnd() * env(x, .0005, .01));
      const c = chordAt(t);
      if (p.bass && gs % 2 === 0) {                      // eighth notes on the root
        const f = SR_NOTE(c[0]);
        put(t, six * 2, 0, x => p.bass * .34 * Math.tanh(1.8 * Math.sin(2 * Math.PI * f * x)
          + .5 * Math.sin(4 * Math.PI * f * x)) * Math.min(1, x / .004) * Math.exp(-x / .16));
      }
      if (p.arp) {                                       // sixteenths up and down the chord
        const tones = [c[1], c[3], c[2], c[3], c[1] + 12, c[3], c[2], c[3]];
        const f = SR_NOTE(tones[gs % 8] + (p.lift ? 12 : 0)), lvl = p.arp * (gs % 4 === 0 ? .075 : .055);
        put(t, .5, gs % 2 ? .45 : -.45, x => { let y = 0;
          for (let h = 1; h <= 5; h++) y += Math.sin(2 * Math.PI * f * h * x) / h * Math.exp(-x * (5 + 4.5 * h));
          return lvl * y * Math.min(1, x / .003); });
      }
      if (p.pad && onBeat) {                             // one soft chord per beat, overlapping
        put(t, beat * 2, 0, x => { let y = 0;
          for (let i = 1; i <= 3; i++) { const f = SR_NOTE(c[i] - 12);
            y += Math.sin(2 * Math.PI * f * x) + .6 * Math.sin(2 * Math.PI * f * 1.004 * x + i); }
          return p.pad * .016 * y * Math.sin(Math.PI * Math.min(1, x / (beat * 2))) ** 2; });
      }
    }
  }
  return kicks;
}

// A mono 16-bit WAV as float samples (the voice track voice.js writes).
function readWav(file) {
  const b = fs.readFileSync(file), ch = b.readUInt16LE(22);
  let o = 12; while (b.toString('ascii', o, o + 4) !== 'data') o += 8 + b.readUInt32LE(o + 4);
  const len = b.readUInt32LE(o + 4) / 2 / ch, out = new Float32Array(len);
  for (let i = 0; i < len; i++) out[i] = b.readInt16LE(o + 8 + i * 2 * ch) / 32768;
  return out;
}

/**
 * cues: the scene's window.SFX. Besides the one-shot voices it may hold one
 * { k: 'music', ... } bed (see music()), one { k: 'voice', src, gain } — a
 * WAV beside the scene (opts.baseDir) that everything else ducks under — and
 * { k: 'mix', fx } for the level of the one-shot cues under a voice.
 * Without those two the output is what it always was.
 */
function synth(cues, duration, opts = {}) {
  seed = 1;
  const n = Math.ceil(duration * SR);
  const L = new Float32Array(n), R = new Float32Array(n);
  const ML = new Float32Array(n), MR = new Float32Array(n);
  let voice = null, voiceGain = 1, fxGain = 1, kicks = [];
  const add = (t, k, e, pan = 0) => {
    const v = VOICES[k]; if (!v) throw new Error('непознат звук: ' + k);
    const s0 = Math.round(t * SR), len = Math.round(v.len * SR);
    for (let i = 0; i < len && s0 + i < n; i++) {
      const y = v.fn(i / SR, e); if (y === null) break;
      L[s0 + i] += y * (1 - pan); R[s0 + i] += y * (1 + pan);
    }
  };
  for (const e of cues) {
    if (e.k === 'voice') { voice = readWav(path.resolve(opts.baseDir || '.', e.src)); voiceGain = e.gain ?? 1; continue; }
    if (e.k === 'music') { kicks = music(e, ML, MR, n); continue; }
    if (e.k === 'mix') { fxGain = e.fx ?? 1; continue; }
    if (e.k === 'beat') {
      const step = 60 / e.bpm;
      for (let t = e.t; t < e.end - .01; t += step) { add(t, 'kick', e); add(t + step / 2, 'hat', e, .3); }
      continue;
    }
    // Клавишите леко наляво-надясно, за да не звучат като машина.
    add(e.t, e.k, e, e.k === 'key' ? rnd() * .4 : 0);
  }
  // The bed pumps with its own kick and, like the cues, steps back under the voice.
  if (kicks.length || voice || fxGain !== 1) {
    let k = 0, follow = 0;
    const up = 1 - Math.exp(-1 / (.015 * SR)), down = 1 - Math.exp(-1 / (.22 * SR));
    for (let i = 0; i < n; i++) {
      const t = i / SR;
      while (k + 1 < kicks.length && kicks[k + 1] <= t) k++;
      const sinceKick = kicks.length && t >= kicks[k] ? t - kicks[k] : 9;
      const pump = 1 - .5 * Math.exp(-sinceKick / .11);
      const v = voice && i < voice.length ? voice[i] * voiceGain : 0;
      const lvl = Math.min(1, Math.abs(v) / .12);
      follow += (lvl - follow) * (lvl > follow ? up : down);
      // The kick itself is in the bed, so the pump is applied a little late to let it through.
      const bed = (sinceKick < .03 ? 1 : pump) * (1 - .45 * follow), fx = fxGain * (1 - .3 * follow);
      L[i] = L[i] * fx + ML[i] * bed + v;
      R[i] = R[i] * fx + MR[i] * bed + v;
    }
  }
  // Мек лимитер (tanh), за да не клипне там, където сигналите се застъпват.
  const buf = Buffer.alloc(44 + n * 4);
  buf.write('RIFF', 0); buf.writeUInt32LE(36 + n * 4, 4); buf.write('WAVEfmt ', 8);
  buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(2, 22);
  buf.writeUInt32LE(SR, 24); buf.writeUInt32LE(SR * 4, 28); buf.writeUInt16LE(4, 32); buf.writeUInt16LE(16, 34);
  buf.write('data', 36); buf.writeUInt32LE(n * 4, 40);
  const fadeOut = Math.round(.6 * SR);
  for (let i = 0; i < n; i++) {
    const g = i > n - fadeOut ? (n - i) / fadeOut : 1;
    buf.writeInt16LE(Math.round(Math.tanh(L[i] * 1.1) * g * 32000), 44 + i * 4);
    buf.writeInt16LE(Math.round(Math.tanh(R[i] * 1.1) * g * 32000), 46 + i * 4);
  }
  return buf;
}

module.exports = { synth };
