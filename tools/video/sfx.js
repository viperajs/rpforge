/**
 * Синтезира саундтрак от списъка със звукови сигнали на сцената (window.SFX).
 *
 * Всичко е генерирано математически — без семпли, без музика от библиотека,
 * значи без copyright claim-ове. Изходът е 16-bit стерео WAV.
 *
 * Сигнал: { t: <сек>, k: <вид> } — видовете са ключовете на VOICES по-долу,
 * плюс { k: 'beat', t, end, bpm } за ритъма отдолу. По избор: g (усилване),
 * pan (-1…1), rv (колко отива в реверба) и параметрите на самия глас.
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

  // ---- Музикален кит (scenes/launch.html). Гласовете с трети аргумент пазят
  // в него състоянието на филтрите си; тези, които връщат [l, r], са стерео. ----

  // Клубен kick: тон, който пада 185 → 45 Hz, клик от 3 ms, насищане за удар.
  kick2: { len: .5, fn: x => {
    const ph = 2 * Math.PI * (45 * x + 140 * (1 - Math.exp(-x * 28)) / 28);
    return .82 * Math.tanh(1.7 * (Math.sin(ph) * env(x, .001, .2) + .45 * rnd() * env(x, .0002, .003))); } },
  // Три бързи шумови изблика в лентата 900 Hz – 5 kHz, после кратка опашка.
  clap: { len: .45, fn: (x, e, s) => {
    const b = bandNoise(s, 900, 5000);
    let a = 0; for (const o of [0, .011, .023]) if (x >= o) a = Math.max(a, Math.exp(-(x - o) / .006));
    if (x > .023) a = Math.max(a, .5 * Math.exp(-(x - .023) / .1));
    return 1.5 * b * a; } },
  hat2: { len: .08, fn: (x, e, s) => .5 * hiNoise(s, 7000) * env(x, .0004, .016) },
  ohat: { len: .45, fn: (x, e, s) => .32 * hiNoise(s, 6500) * env(x, .002, .13) },
  snare: { len: .32, fn: (x, e, s) =>
    .45 * Math.sin(2 * Math.PI * 190 * x) * env(x, .001, .045) + .55 * hiNoise(s, 1600) * env(x, .001, .085) },
  crash: { len: 2.6, fn: (x, e, s) => {
    const a = env(x, .002, .65);
    s.r = s.r || {};
    return [.36 * hiNoise(s, 4200) * a, .36 * hiNoise(s.r, 4200) * a]; } },
  // Суб под големите удари: 150 → 28 Hz с дълга опашка.
  boom: { len: 2.8, fn: (x, e, s) => {
    const ph = 2 * Math.PI * (28 * x + 122 * (1 - Math.exp(-x * 5.5)) / 5.5);
    return .95 * Math.tanh(1.4 * Math.sin(ph) * env(x, .003, .75)) + .45 * loNoise(s, 400) * env(x, .001, .07); } },
  // Шум през лентов филтър, който се качва 300 Hz → 6.5 kHz, плюс растящ saw.
  riser2: { len: e => e.d, fn: (x, e, s) => {
    const p = x / e.d; if (p >= 1) return null;
    const fc = 300 * 2 ** (p * 4.45);
    const nz = svf(s, rnd(), fc, .32).bp;
    const f = 110 * 2 ** (p * 2.5);
    return (.55 * nz + .07 * saw(f * x * (1 + p * p * .5))) * p * p; } },
  // Обърнат чинел: висок шум, който набъбва до силното време и се реже.
  reverse: { len: e => e.d, fn: (x, e, s) => {
    const p = x / e.d; if (p >= 1) return null;
    s.r = s.r || {};
    const a = .5 * p ** 3.2;
    return [hiNoise(s, 3000) * a, hiNoise(s.r, 3000) * a]; } },
  // Удар по наковалня: нехармоничните модове на свободен прът (1, 2.756, 5.404,
  // 8.933), всеки удвоен с 1.7 Hz отгоре, за да трепти, върху глух удар на чук.
  clang: { len: 2.6, fn: (x, e, s) => {
    const f = e.f || 700, R = [1, 2.756, 5.404, 8.933], A = [1, .55, .34, .18], D = [1.5, .8, .45, .26];
    let y = 0;
    for (let k = 0; k < 4; k++) {
      const a = A[k] * env(x, .0006, D[k]);
      y += a * (Math.sin(2 * Math.PI * f * R[k] * x) + .5 * Math.sin(2 * Math.PI * (f * R[k] + 1.7) * x + 1));
    }
    return .13 * y + .5 * hiNoise(s, 2500) * env(x, .0003, .006) + .55 * Math.sin(2 * Math.PI * 85 * x) * env(x, .001, .09); } },
  // Saw акорд с рязко затварящ се филтър — по един удар на всеки срез в монтажа.
  stab: { len: .6, fn: (x, e, s) => {
    const fc = 300 + 5200 * Math.exp(-x / .06), a = env(x, .002, .13);
    let l = 0, r = 0;
    for (const m of e.n) { const f = mtof(m); l += saw(f * .996 * x) + .5 * saw(f * x); r += saw(f * 1.004 * x) + .5 * saw(f * x); }
    s.l = s.l || {}; s.r = s.r || {};
    return [.1 * lp2(s.l, l, fc) * a, .1 * lp2(s.r, r, fc) * a]; } },
  // Разстроен saw пад. e.n: MIDI ноти, e.d: дължина, e.a: атака, e.c0→e.c1:
  // филтърът се отваря по време на нотата, e.sc: {t0, b, end, depth} — side-chain
  // към kick-а на тази мрежа.
  pad: { len: e => e.d + 1.6, fn: (x, e, s) => {
    const d = e.d, a = e.a ?? .25;
    if (x > d + 1.6) return null;
    const amp = (x < a ? x / a : 1) * (x > d ? Math.exp(-(x - d) / .45) : 1);
    const fc = lerp1(e.c0 ?? 900, e.c1 ?? e.c0 ?? 900, Math.min(1, x / d));
    let l = 0, r = 0;
    for (const m of e.n) { const f = mtof(m); l += saw(f * .9965 * x) + .6 * saw(f * x + .3); r += saw(f * 1.0035 * x) + .6 * saw(f * x + .7); }
    s.l = s.l || {}; s.r = s.r || {};
    const g = .055 * amp * duck(e.sc, e.t + x);
    return [lp2(s.l, l, fc) * g, lp2(s.r, r, fc) * g]; } },
  // House бас на слабите времена: saw + sine, филтърна обвивка за всяка нота.
  bass: { len: e => e.d + .06, fn: (x, e, s) => {
    const f = mtof(e.n), d = e.d;
    const fc = 160 + 1500 * Math.exp(-x / .05);
    const a = (x < .004 ? x / .004 : 1) * (x > d ? Math.exp(-(x - d) / .015) : 1);
    return .34 * lp2(s, saw(f * x) + .9 * Math.sin(2 * Math.PI * f * x), fc) * a; } },
  sub: { len: e => e.d + .4, fn: (x, e) => {
    const d = e.d, a = (x < .02 ? x / .02 : 1) * (x > d ? Math.exp(-(x - d) / .12) : 1);
    return .3 * Math.sin(2 * Math.PI * mtof(e.n) * x) * a * duck(e.sc, e.t + x); } },
  tick: { len: .03, fn: (x, e, s) =>
    .22 * Math.sin(2 * Math.PI * (e.f || 3200) * x) * env(x, .0003, .004) + .12 * hiNoise(s, 6000) * env(x, .0002, .0015) },
  // Лентов шум, който се плъзга e.f0 → e.f1 Hz и се мести e.p0 → e.p1 в панорамата.
  sweep: { len: e => e.d, fn: (x, e, s) => {
    const p = x / e.d; if (p >= 1) return null;
    const y = .7 * svf(s, rnd(), (e.f0 || 400) * ((e.f1 || 4000) / (e.f0 || 400)) ** p, .45).bp * Math.sin(Math.PI * p) ** 1.5;
    const pan = lerp1(e.p0 || 0, e.p1 || 0, p);
    return [y * (1 - pan), y * (1 + pan)]; } },
  // Скенер: тон с тремоло върху бавно плъзгащ се шум.
  scan: { len: e => e.d, fn: (x, e, s) => {
    const p = x / e.d; if (p >= 1) return null;
    const fade = Math.min(1, x / .08, (e.d - x) / .15);
    return fade * (.05 * Math.sin(2 * Math.PI * 1320 * x) * (.5 + .5 * Math.sin(2 * Math.PI * 22 * x))
      + .14 * svf(s, rnd(), 700 * 2 ** (p * 2), .5).bp); } },
  // Високи пентатонични звънчета за блясък.
  shimmer: { len: 1.8, fn: (x, e) => {
    let y = 0;
    for (let k = 0; k < (e.c || 8); k++) {
      const o = k * (e.gap || .055); if (x < o) break;
      const f = mtof([80, 82, 84, 87, 89, 92, 94, 96, 99][(k * 5 + (e.seed || 0)) % 9]);
      y += Math.sin(2 * Math.PI * f * (x - o)) * env(x - o, .002, .22);
    }
    return .08 * y; } },
  // Нисък дрон през тишината преди логото.
  drone: { len: e => e.d, fn: (x, e, s) => {
    const p = x / e.d; if (p >= 1) return null;
    const fade = Math.min(1, x / .1, (e.d - x) / .05);
    return fade * (.22 * Math.sin(2 * Math.PI * mtof(e.n) * x) + .25 * loNoise(s, 180)); } },
};

const mtof = m => 440 * 2 ** ((m - 69) / 12);
const saw = ph => 2 * (ph - Math.floor(ph)) - 1;
const lerp1 = (a, b, p) => a + (b - a) * p;
const lpA = fc => 1 - Math.exp(-2 * Math.PI * fc / SR);
// Два еднополюсни нискочестотни филтъра последователно (12 dB/окт).
const lp2 = (s, x, fc) => { const a = lpA(fc); s.a = (s.a || 0) + a * (x - (s.a || 0)); s.b = (s.b || 0) + a * (s.a - (s.b || 0)); return s.b; };
const loNoise = (s, fc) => { s.n = (s.n || 0) + lpA(fc) * (rnd() - (s.n || 0)); return s.n * 2; };
const hiNoise = (s, fc) => { const x = rnd(); s.h = (s.h || 0) + lpA(fc) * (x - (s.h || 0)); return x - s.h; };
const bandNoise = (s, lo, hi) => { const x = rnd(); s.b1 = (s.b1 || 0) + lpA(hi) * (x - (s.b1 || 0)); s.b2 = (s.b2 || 0) + lpA(lo) * (s.b1 - (s.b2 || 0)); return s.b1 - s.b2; };
// Chamberlin state-variable филтър; q е затихването (по-малко = по-резонансно).
const svf = (s, x, fc, q) => {
  const f = 2 * Math.sin(Math.PI * Math.min(fc, SR / 7) / SR);
  s.lo = (s.lo || 0) + f * (s.bp || 0);
  const hi = x - s.lo - q * (s.bp || 0);
  s.bp = (s.bp || 0) + f * hi;
  return { lo: s.lo, bp: s.bp, hi };
};
// Side-chain: усилването пада на всеки kick от мрежата и се връща за ~0.2 s.
const duck = (sc, t) => {
  if (!sc || t < sc.t0 || t >= sc.end) return 1;
  const ph = (t - sc.t0) % sc.b;
  return 1 - (sc.depth ?? .6) * Math.min(1, ph / .004) * Math.exp(-ph * 11);
};

// Freeverb: 8 паралелни затихващи comb филтъра и после 4 allpass на канал.
function reverb(inL, inR) {
  const n = inL.length, out = [new Float32Array(n), new Float32Array(n)];
  [inL, inR].forEach((inp, ch) => {
    const o = out[ch], spread = ch * 23;
    for (const d0 of [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617]) {
      const d = d0 + spread, buf = new Float32Array(d); let idx = 0, store = 0;
      for (let i = 0; i < n; i++) {
        const y = buf[idx]; store = y * .72 + store * .28;
        buf[idx] = inp[i] * .03 + store * .86; o[i] += y; idx = idx + 1 === d ? 0 : idx + 1;
      }
    }
    for (const d0 of [556, 441, 341, 225]) {
      const d = d0 + spread, buf = new Float32Array(d); let idx = 0;
      for (let i = 0; i < n; i++) {
        const b = buf[idx]; buf[idx] = o[i] + b * .5; o[i] = b - o[i]; idx = idx + 1 === d ? 0 : idx + 1;
      }
    }
  });
  return out;
}

function synth(cues, duration) {
  seed = 1;
  const n = Math.ceil(duration * SR);
  const L = new Float32Array(n), R = new Float32Array(n);
  // Изпращане към реверба (e.rv) — заделя се само ако някой сигнал го иска,
  // затова сцените без реверб звучат точно както преди.
  let SL = null, SRv = null;
  const add = (t, k, e, pan = 0) => {
    const v = VOICES[k]; if (!v) throw new Error('непознат звук: ' + k);
    const s0 = Math.round(t * SR), len = Math.round((typeof v.len === 'function' ? v.len(e) : v.len) * SR);
    const st = {}, g = e.g ?? 1, send = e.rv || 0;
    if (send && !SL) { SL = new Float32Array(n); SRv = new Float32Array(n); }
    for (let i = 0; i < len && s0 + i < n; i++) {
      const y = v.fn(i / SR, e, st); if (y === null) break;
      if (s0 + i < 0) continue;
      // Гласът връща моно семпъл или [ляво, дясно] за стерео.
      const l = (typeof y === 'number' ? y : y[0]) * (1 - pan) * g;
      const r = (typeof y === 'number' ? y : y[1]) * (1 + pan) * g;
      L[s0 + i] += l; R[s0 + i] += r;
      if (send) { SL[s0 + i] += l * send; SRv[s0 + i] += r * send; }
    }
  };
  for (const e of cues) {
    if (e.k === 'beat') {
      const step = 60 / e.bpm;
      for (let t = e.t; t < e.end - .01; t += step) { add(t, 'kick', e); add(t + step / 2, 'hat', e, .3); }
      continue;
    }
    // Клавишите леко наляво-надясно, за да не звучат като машина.
    add(e.t, e.k, e, e.k === 'key' ? rnd() * .4 : (e.pan || 0));
  }
  if (SL) {
    const [wl, wr] = reverb(SL, SRv);
    for (let i = 0; i < n; i++) { L[i] += wl[i]; R[i] += wr[i]; }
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
