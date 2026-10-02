/**
 * Синтезира саундтрак от списъка със звукови сигнали на сцената (window.SFX).
 *
 * Всичко е генерирано математически — без семпли, без музика от библиотека,
 * значи без copyright claim-ове. Изходът е 16-bit стерео WAV.
 *
 * Сигнал: { t: <сек>, k: <вид> } — видовете са ключовете на VOICES по-долу,
 * плюс { k: 'beat', t, end, bpm } за ритъма отдолу и
 * { k: 'pad', t, end, bpm, chords: [[midi, ...], ...] } за акордите под гласа
 * зад кадър (по един акорд на такт, в кръг). `g` по избор усилва/заглушава
 * всеки сигнал (1 по подразбиране).
 */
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
};

const midiHz = m => 440 * 2 ** ((m - 69) / 12);

// Един тон от акорд: две леко разстроени синусоиди + тих обертон, бавна атака
// и затихване — мек фон, който не се бие с гласа.
function padNote(x, len, f) {
  const a = Math.min(1, x / .35), r = x > len - .5 ? Math.max(0, (len - x) / .5) : 1;
  return a * r * (Math.sin(2 * Math.PI * f * x) + Math.sin(2 * Math.PI * f * 1.004 * x) +
    .25 * Math.sin(4 * Math.PI * f * x)) / 2.25;
}

function synth(cues, duration) {
  seed = 1;
  const n = Math.ceil(duration * SR);
  const L = new Float32Array(n), R = new Float32Array(n);
  const add = (t, k, e, pan = 0) => {
    const v = VOICES[k]; if (!v) throw new Error('непознат звук: ' + k);
    const s0 = Math.round(t * SR), len = Math.round(v.len * SR), g = e.g ?? 1;
    for (let i = 0; i < len && s0 + i < n; i++) {
      const y = v.fn(i / SR, e); if (y === null) break;
      L[s0 + i] += g * y * (1 - pan); R[s0 + i] += g * y * (1 + pan);
    }
  };
  const pad = e => {
    const bar = 4 * 60 / e.bpm, g = e.g ?? 1;
    for (let b = 0, t = e.t; t < e.end - .01; b++, t += bar) {
      const len = Math.min(bar + .4, e.end - t), s0 = Math.round(t * SR), m = Math.round(len * SR);
      const notes = e.chords[b % e.chords.length];
      for (const [j, note] of notes.entries()) {
        const f = midiHz(note), pan = (j / Math.max(1, notes.length - 1) - .5) * .5;
        for (let i = 0; i < m && s0 + i < n; i++) {
          const y = .07 * g * padNote(i / SR, len, f);
          L[s0 + i] += y * (1 - pan); R[s0 + i] += y * (1 + pan);
        }
      }
      // Бас: коренът на акорда две октави по-ниско.
      const fb = midiHz(notes[0] - 24);
      for (let i = 0; i < m && s0 + i < n; i++) {
        const y = .12 * g * padNote(i / SR, len, fb);
        L[s0 + i] += y; R[s0 + i] += y;
      }
    }
  };
  for (const e of cues) {
    if (e.k === 'beat') {
      const step = 60 / e.bpm;
      for (let t = e.t; t < e.end - .01; t += step) { add(t, 'kick', e); add(t + step / 2, 'hat', e, .3); }
      continue;
    }
    if (e.k === 'pad') { pad(e); continue; }
    // Клавишите леко наляво-надясно, за да не звучат като машина.
    add(e.t, e.k, e, e.k === 'key' ? rnd() * .4 : 0);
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
