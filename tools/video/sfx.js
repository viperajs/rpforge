/**
 * Синтезира саундтрак от списъка със звукови сигнали на сцената (window.SFX).
 *
 * Всичко е генерирано математически — без семпли, без музика от библиотека,
 * значи без copyright claim-ове. Изходът е 16-bit стерео WAV.
 *
 * Сигнал: { t: <сек>, k: <вид> } — видовете са ключовете на VOICES по-долу,
 * плюс { k: 'beat', t, end, bpm } за ритъма отдолу. По избор: v — сила
 * (множител, 1 по подразбиране), p — панорама от -1 (ляво) до 1 (дясно).
 */
const SR = 44100;

// Детерминиран шум — същото видео, същият звук при всяко пускане.
let seed = 1;
const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 2 ** 32 * 2 - 1; };

const env = (x, a, d) => (x < a ? x / a : Math.exp(-(x - a) / d));
const TAU = 2 * Math.PI;
const midi = n => 440 * 2 ** ((n - 69) / 12);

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

  // ---- Музика: { t, k, n: MIDI нота(и), d: секунди, g: сила } ----
  // Пад: акорд от леко разстроени синуси с бавна атака — топъл, не крещи под гласа.
  pad: { len: e => e.d + 1.2, fn: (x, e) => {
    const a = Math.min(1, x / (e.a ?? .4)), r = x > e.d ? Math.exp(-(x - e.d) / .4) : 1;
    let s = 0;
    for (const n of e.n) { const f = midi(n);
      s += Math.sin(TAU * f * x) + .55 * Math.sin(TAU * f * 1.0035 * x + 1.3) + .2 * Math.sin(TAU * 2 * f * x + .4) + .07 * Math.sin(TAU * 3 * f * .998 * x); }
    return (e.g ?? .035) * s * a * r * (1 + .12 * Math.sin(TAU * .35 * x)); } },
  // Бас: синус + малко втори хармоник, кратка атака.
  bass: { len: e => e.d + .3, fn: (x, e) => { const f = midi(e.n);
    const a = Math.min(1, x / .015), r = x > e.d ? Math.exp(-(x - e.d) / .08) : Math.exp(-x / (e.d * 2.5));
    return (e.g ?? .22) * (Math.sin(TAU * f * x) + .3 * Math.sin(TAU * 2 * f * x)) * a * r; } },
  // Щипната нота (pluck) за арпеджиото.
  pluck: { len: .6, fn: (x, e) => { const f = midi(e.n);
    return (e.g ?? .07) * (Math.sin(TAU * f * x) + .45 * Math.sin(TAU * 2 * f * x) + .2 * Math.sin(TAU * 3 * f * x)) * env(x, .003, .14); } },
  // Дълбоко спадане: удар, който се разлива — за куката и края.
  drop: { len: 2.4, fn: x => {
    const ph = 2 * Math.PI * (30 * x + 140 * (1 - Math.exp(-x * 6)) / 6);
    return .8 * Math.sin(ph) * env(x, .004, .8) + .3 * rnd() * env(x, .001, .06); } },
  // Тихо „тик“ за всеки ред код.
  tick: { len: .03, fn: (x, e) => (e.g ?? .08) * Math.sin(TAU * 3100 * x) * env(x, .0003, .005) },
  // Метален удар: шасито на сървъра приема папката.
  clunk: { len: .9, fn: x => [[180, .5, .12], [523, .22, .09], [1340, .12, .05], [2210, .07, .03]]
    .reduce((s, [f, a, d]) => s + a * Math.sin(TAU * f * x) * env(x, .001, d), 0) + .3 * rnd() * env(x, .001, .02) },
  // Сканиращ лъч: шум + тон, който се качва за e.d секунди.
  scan: { len: e => e.d + .05, fn: (x, e) => { const p = Math.min(1, x / e.d);
    return x > e.d ? null : (.12 * rnd() + .1 * Math.sin(TAU * (600 * x + 1800 * x * x / e.d))) * Math.sin(Math.PI * p); } },
  // Искрица: високи тонове, които се разпиляват (логото, LED-овете).
  sparkle: { len: 1.4, fn: x => [2093, 2637, 3136, 4186].reduce((s, f, i) =>
    s + (x > i * .05 ? .06 * Math.sin(TAU * f * (x - i * .05)) * env(x - i * .05, .002, .25) : 0), 0) },
};

function synth(cues, duration) {
  seed = 1;
  const n = Math.ceil(duration * SR);
  const L = new Float32Array(n), R = new Float32Array(n);
  const add = (t, k, e, pan = 0) => {
    const v = VOICES[k]; if (!v) throw new Error('непознат звук: ' + k);
    const vol = e.v ?? 1;
    const s0 = Math.round(t * SR), len = Math.round((typeof v.len === 'function' ? v.len(e) : v.len) * SR);
    for (let i = 0; i < len && s0 + i < n; i++) {
      const y = v.fn(i / SR, e); if (y === null) break;
      L[s0 + i] += y * vol * (1 - pan); R[s0 + i] += y * vol * (1 + pan);
    }
  };
  for (const e of cues) {
    if (e.k === 'beat') {
      const step = 60 / e.bpm;
      for (let t = e.t; t < e.end - .01; t += step) { add(t, 'kick', e); add(t + step / 2, 'hat', e, .3); }
      continue;
    }
    // Клавишите леко наляво-надясно, за да не звучат като машина; e.p е изрично панорамиране.
    add(e.t, e.k, e, e.p ?? (e.k === 'key' ? rnd() * .4 : 0));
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
