#!/usr/bin/env node
/**
 * The "Why wait?" ad's soundtrack, synthesised: no samples, no voice, nothing
 * to license. It runs on the picture's clock (src/whywait/cues.json, 120 BPM,
 * G minor), so every hit in the mix is a cut or a word on screen.
 *
 *   0–2    a low hit under "GTA 6"; on "NOT ON PC." a slam and the power going down
 *   2–4    cold: a clock ticking, a thud a line, the padlock, a riser into…
 *   4–16   …the drop: four on the floor, claps, hats, a pumping bass and chord
 *          stabs on the words (Gm · E♭ · B♭ · F, two seconds a chord), an
 *          arpeggio from the build on, and the interface on top — keys, a pop
 *          a file, a tick a check, a chime on "Script ready", a pop a tile
 *   16–20  two hits ("DON'T WAIT." / "START BUILDING."), the wipe, one low
 *          hit on the logo and a chord that rings out under a soft pulse
 *
 * Writes public/whywait/audio/track.wav (stereo, 16-bit, 44.1 kHz) and prints
 * each bus's level and the mix's loudness.
 *
 *   node scripts/whywait/track.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import { loudness } from '../lib/check.mjs';
import { HERE } from '../lib/key.mjs';
import { rng, SR } from '../lib/synth.mjs';
import * as S from './synth.mjs';

const cues = JSON.parse(fs.readFileSync(path.join(HERE, 'src/whywait/cues.json'), 'utf8'));
const CUT = cues.cut, CUE = cues.cue, DUR = cues.duration, BEAT = 60 / cues.bpm, BAR = 4 * BEAT;
const N = Math.round(DUR * SR), E = BEAT / 2, X = BEAT / 4;                  // an eighth, a sixteenth
const MASTER = S.db(-4.6), CEIL = S.db(-2.4), LOW = S.db(-3), HIGH = S.db(3.5);

// ---- buses
const bus = () => ({ L: new Float64Array(N), R: new Float64Array(N) });
const B = { drums: bus(), bass: bus(), music: bus(), hits: bus(), fx: bus(), ui: bus(), verb: bus(), echo: bus() };      // verb and echo collect the sends
/** Adds a mono voice at `at` seconds: gain, pan (-1..1), and how much of it goes to the reverb and the echo. */
function put(b, at, x, gain = 1, pan = 0, { verb = 0, echo = 0 } = {}) {
  const s0 = Math.round(at * SR), a = (pan + 1) * Math.PI / 4, gl = Math.SQRT2 * Math.cos(a) * gain, gr = Math.SQRT2 * Math.sin(a) * gain;
  for (let i = Math.max(0, -s0); i < x.length && s0 + i < N; i++) {
    const l = x[i] * gl, r = x[i] * gr, k = s0 + i;
    b.L[k] += l; b.R[k] += r;
    if (verb) { B.verb.L[k] += l * verb; B.verb.R[k] += r * verb; }
    if (echo) { B.echo.L[k] += l * echo; B.echo.R[k] += r * echo; }
  }
}
function put2(b, at, [xl, xr], gain = 1, { verb = 0, echo = 0 } = {}) {
  const s0 = Math.round(at * SR);
  for (let i = Math.max(0, -s0); i < xl.length && s0 + i < N; i++) {
    const l = xl[i] * gain, r = xr[i] * gain, k = s0 + i;
    b.L[k] += l; b.R[k] += r;
    if (verb) { B.verb.L[k] += l * verb; B.verb.R[k] += r * verb; }
    if (echo) { B.echo.L[k] += l * echo; B.echo.R[k] += r * echo; }
  }
}
/** A mono voice that travels from one side to the other as it plays. */
function sweep(b, at, x, gain, from, to, send = {}) {
  const s0 = Math.round(at * SR);
  for (let i = Math.max(0, -s0); i < x.length && s0 + i < N; i++) {
    const a = (from + (to - from) * i / x.length + 1) * Math.PI / 4, l = x[i] * Math.SQRT2 * Math.cos(a) * gain, r = x[i] * Math.SQRT2 * Math.sin(a) * gain, k = s0 + i;
    b.L[k] += l; b.R[k] += r;
    if (send.verb) { B.verb.L[k] += l * send.verb; B.verb.R[k] += r * send.verb; }
  }
}
const grid = (from, to, step) => { const out = []; for (let t = from; t < to - 1e-6; t += step) out.push(+t.toFixed(4)); return out; };
const chance = rng(20261119);

// ---- harmony: a chord every bar from the drop; the last bar holds F for a beat pair and lands on G minor at the logo
const G = { bass: 43, chord: [55, 58, 62, 67], arp: [67, 70, 74, 79] };      // G2 · G3 B♭3 D4 G4
const Eb = { bass: 39, chord: [55, 58, 63, 67], arp: [67, 70, 75, 79] };     // E♭2 · G3 B♭3 E♭4 G4
const Bb = { bass: 46, chord: [53, 58, 62, 65], arp: [65, 70, 74, 77] };     // B♭2 · F3 B♭3 D4 F4
const F = { bass: 41, chord: [53, 57, 60, 65], arp: [65, 69, 72, 77] };      // F2 · F3 A3 C4 F4
const BARS = [G, Eb, Bb, F, G, Eb];                                          // bars from CUT.turn (4 s) to CUT.cta (16 s)
const chordAt = t => (t >= CUE.logo ? G : t >= CUT.cta ? F : BARS[Math.min(BARS.length - 1, Math.max(0, Math.floor((t - CUT.turn) / BAR)))]);

// ---- 0–2: the hook
put(B.fx, 0, S.impact({ dur: 2, base: 31, sweep: 90, decay: 0.7, seed: 1 }), 0.9, 0, { verb: 0.5 });
put2(B.hits, 0, S.stab([31, 43, 50], 1.6, { bright: 1400, decay: 0.7, floor: 260, seed: 1 }), 0.55, { verb: 0.4 });           // a low, brassy blast
put2(B.music, 0, S.pad([43, 50, 55], 1.9, { cutoff: t => (t < 1 ? 520 + 260 * t : 780 * Math.exp(-(t - 1) * 4) + 90), attack: 0.05, release: 0.15,
  bend: t => (t < 1 ? 0 : -7 * Math.min(1, (t - 1) / 0.8) ** 1.5), seed: 2 }), 0.3, { verb: 0.3 });                               // droops when the power goes
for (const t of grid(0.25, 1, E)) put(B.bass, t, S.bass(31, 0.09), 0.26);                                                         // a pulse, cut off by the stamp
put(B.fx, CUE.coming - 0.22, S.whoosh(0.24, 500, 5200, { seed: 2, peak: 0.9 }), 0.22, 0, { verb: 0.3 });
put(B.fx, CUE.coming, S.impact({ dur: 0.8, base: 46, sweep: 60, decay: 0.2, noise: 0.4, crack: 0.5, seed: 2 }), 0.5, 0, { verb: 0.4 });
put(B.fx, CUE.stamp, S.impact({ dur: 1.2, base: 38, sweep: 140, decay: 0.3, noise: 0.9, crack: 0.9, seed: 3 }), 0.95, 0, { verb: 0.5 });
put(B.fx, CUE.stamp, S.clunk(1), 0.4, 0.1, { verb: 0.5 });
put(B.fx, CUE.stamp + 0.03, S.powerDown(0.95), 0.4, 0, { verb: 0.35 });
grid(CUE.glitchOut, CUT.wait, X / 2).forEach((t, k) => put(B.fx, t, S.glitch(k), 0.14, k % 2 ? 0.6 : -0.6));

// ---- 2–4: the wait
put2(B.music, CUT.wait, S.pad([67, 69, 74, 79], 2, { cutoff: t => 1800 + 700 * t, attack: 0.5, release: 0.08, hp: 700, seed: 3 }), 0.27, { verb: 0.6 });   // thin and cold
put2(B.music, CUT.wait, S.pad([31, 43], 1.96, { cutoff: () => 260, attack: 0.15, release: 0.05, seed: 4 }), 0.17);
[CUE.w1, CUE.w2, CUE.w3].forEach((t, k) => {
  put(B.fx, t - 0.16, S.whoosh(0.18, 700, 4200, { seed: 10 + k, peak: 0.92 }), 0.16, 0, { verb: 0.3 });
  put(B.fx, t, S.impact({ dur: 0.9, base: 44, sweep: 70, decay: 0.2, noise: 0.7, crack: 0.6, seed: 10 + k }), k === 2 ? 0.8 : 0.6, 0, { verb: 0.5 });
});
put(B.fx, CUE.w3 + 0.02, S.clunk(2), 0.42, 0.15, { verb: 0.5 });                       // the padlock
put(B.fx, CUE.w3 + 0.07, S.clunk(3), 0.24, 0.2, { verb: 0.4 });
grid(CUT.wait, CUT.turn - 0.2, E).forEach((t, k) => put(B.ui, t, S.tick(k % 2 ? 1900 : 2600, k), 0.22, k % 2 ? 0.3 : -0.3, { verb: 0.25 }));   // tick, tock
put(B.fx, CUE.riser, S.riser(CUT.turn - CUE.riser - 0.045, 1), 0.42, 0, { verb: 0.3 });
[3.5, 3.625, 3.75, 3.8125, 3.875, 3.90625].forEach((t, k) => put(B.drums, t, S.snare(20 + k, 0.07), 0.2 + 0.07 * k, 0, { verb: 0.25 }));

// ---- 4–16: the drop
const kicks = grid(CUT.turn, CUT.cta, BEAT).filter(t => t !== 10.5 && t !== 15.5);      // out while the prompt is typed, and for the last beat of the build-up
const KICK = S.kick();
for (const t of kicks) put(B.drums, t, KICK, 0.9);
grid(CUT.turn + BEAT, CUT.cta, 2 * BEAT).filter(t => t !== 10.5 && t !== 15.5).forEach((t, k) => put(B.drums, t, S.clap(30 + k), 0.56, 0, { verb: 0.22 }));
grid(CUT.turn + E, CUT.cta, BEAT).forEach((t, k) => put(B.drums, t, S.hat(t >= CUT.build ? 0.09 : 0.05, 60 + k), t >= 10 && t < 11 ? 0.1 : 0.24, 0.25));          // the off-beat
grid(CUT.build, CUT.cta, X).forEach((t, k) => { if (k % 2) put(B.drums, t, S.hat(0.018, 200 + k), 0.08 + 0.05 * chance(), -0.25); });                          // sixteenths between
put(B.fx, CUT.turn, S.impact({ dur: 1.4, base: 36, sweep: 100, decay: 0.4, noise: 0.7, crack: 0.6, seed: 4 }), 0.6, 0, { verb: 0.5 });
put(B.drums, CUT.turn, S.crash(2, 1), 0.26, -0.15, { verb: 0.3 });
put(B.drums, CUE.cityLit, S.crash(2, 2), 0.2, 0.15, { verb: 0.3 });
put(B.drums, CUE.builds, S.crash(1.6, 3), 0.18, -0.1, { verb: 0.3 });
// bass: every eighth, the off-beats leaning in; silent for the typing
for (const t of grid(CUT.turn, CUT.cta - 0.5, E)) {
  if (t >= 10.25 && t < 11) continue;
  const off = Math.round(t / E) % 2 === 1;
  put(B.bass, t, S.bass(chordAt(t).bass, off ? 0.2 : 0.14), off ? 0.44 : 0.28);
}
// the chord held under everything, pumping with the kick (out for the typing and for the last beat before the hit)
for (const [k, chord] of BARS.entries()) {
  const t = CUT.turn + k * BAR, dur = k === 3 ? 0.3 : k === 5 ? BAR - 0.5 : BAR;
  put2(B.music, t, S.pad(chord.chord, dur, { cutoff: s => 1500 + 900 * Math.sin(Math.PI * s / BAR) + (k >= 1 ? 500 : 0), attack: 0.03, release: 0.06, hp: 160, seed: 10 + k }), 0.5, { verb: 0.2 });
  if (k === 3) put2(B.music, t + BAR / 2, S.pad(chord.chord, BAR / 2, { cutoff: () => 2400, attack: 0.03, release: 0.06, hp: 160, seed: 30 }), 0.5, { verb: 0.2 });
}
// chord stabs on the words
const hit = (t, { gain = 0.4, up = 0, dur = 0.5, bright = 5200, decay = 0.24 } = {}) =>
  put2(B.hits, t, S.stab(chordAt(t).chord.map(m => m + up), dur, { bright, decay, seed: Math.round(t * 8) }), gain, { verb: 0.45, echo: 0.12 });
hit(CUE.why, { gain: 0.5, dur: 0.6 }); hit(CUE.wait, { gain: 0.5, up: 12, dur: 0.7, decay: 0.3 });
hit(CUE.next, { gain: 0.36 }); hit(CUE.level, { gain: 0.5, up: 12, dur: 0.7, decay: 0.3 }); hit(CUE.roleplay, { gain: 0.38 });
hit(CUT.build, { gain: 0.4 }); hit(CUE.perfect, { gain: 0.46, up: 12 }); hit(CUE.build, { gain: 0.36 }); hit(CUE.server, { gain: 0.48, up: 12 });
hit(CUE.cityLit, { gain: 0.52, dur: 1.4, decay: 0.6, bright: 6500 }); hit(CUE.create, { gain: 0.34 }); hit(CUE.like, { gain: 0.44 }); hit(CUE.experience, { gain: 0.48, up: 12, dur: 0.7, decay: 0.3 });
hit(CUT.product, { gain: 0.44, dur: 0.8, decay: 0.35 }); hit(CUE.builds, { gain: 0.5, up: 12, dur: 0.8, decay: 0.32 });
hit(CUE.chips, { gain: 0.42 }); hit(CUT.proof, { gain: 0.48, dur: 0.7, decay: 0.3 }); hit(CUT.proof + BAR / 2, { gain: 0.38 });
// the arpeggio: sixteenths up and down the chord, opening over the build
const ARP = [0, 1, 2, 3, 2, 1, 2, 3];
grid(CUT.build, CUT.cta, X).forEach((t, k) => {
  if (t >= 10 && t < 11) return;
  const open = Math.min(1, (t - CUT.build) / 2), late = t >= 15 ? t - 15 : 0;
  put(B.music, t, S.pluck(chordAt(t).arp[ARP[k % 8]], 0.2, 1800 + 3400 * open + 2500 * late), 0.22 + 0.1 * open + 0.1 * late, k % 2 ? 0.45 : -0.45, { echo: 0.5, verb: 0.2 });
});
// transitions
put(B.fx, CUE.sub - 0.1, S.whoosh(0.3, 400, 6000, { seed: 20, peak: 0.6, f2: 1200 }), 0.24, 0, { verb: 0.3 });                              // "WHY WAIT?" through the camera
sweep(B.fx, CUT.build - 0.22, S.whoosh(0.46, 300, 5200, { seed: 21, peak: 0.5, f2: 700, q: 1.3 }), 0.36, -0.9, 0.9, { verb: 0.25 });       // the slash, left to right
put(B.fx, CUE.cityLit - 0.3, S.powerUp(0.3), 0.26, 0, { verb: 0.4 });                                                                        // the lights
put(B.fx, CUT.product - 0.26, S.whoosh(0.28, 300, 7000, { seed: 22, peak: 0.95 }), 0.32, 0, { verb: 0.3 });                                 // the dive
put(B.fx, CUT.product, S.impact({ dur: 1, base: 40, sweep: 70, decay: 0.3, noise: 0.5, crack: 0.5, seed: 20 }), 0.5, 0, { verb: 0.4 });
sweep(B.fx, CUT.proof - 0.14, S.whoosh(0.3, 600, 5600, { seed: 23, peak: 0.45, f2: 900, q: 1.3 }), 0.34, 0.9, -0.9, { verb: 0.25 });        // the whip
put(B.fx, CUE.riser2, S.riser(CUT.cta - CUE.riser2 - 0.045, 2), 0.42, 0, { verb: 0.3 });
[15.5, 15.625, 15.75, 15.8125, 15.875, 15.90625].forEach((t, k) => put(B.drums, t, S.snare(40 + k, 0.07), 0.22 + 0.07 * k, 0, { verb: 0.25 }));
// the city going up: a few rising notes as the blocks rise
grid(CUT.build + 0.25, CUE.cityLit - 0.25, E).forEach((t, k) => put(B.ui, t + X, S.blip(chordAt(t).arp[k % 4] + 12, { decay: 0.04 }), 0.07, k % 2 ? 0.5 : -0.5, { echo: 0.4, verb: 0.3 }));
// the interface
[79, 82, 84, 86, 89, 91].forEach((m, k) => put(B.ui, CUE.cityLit + k * E, S.blip(m, { decay: 0.09 }), 0.2, (k % 2 ? 1 : -1) * 0.4, { verb: 0.5, echo: 0.3 }));      // a pin a roof
{ const r = rng(77); let t = CUE.typeFrom, k = 0; while (t < CUE.typeTo) { put(B.ui, t, S.key(k++), 0.13 + 0.06 * r(), (r() - 0.5) * 0.5); t += 0.034 + 0.03 * r(); } }
put(B.ui, CUE.builds - 0.09, S.key(99), 0.24, 0);                                                                                               // Generate
[77, 79, 81, 84, 86, 89, 91].forEach((m, k) => put(B.ui, CUE.builds + k * X, S.blip(m, { decay: 0.06 }), 0.2, -0.5 + k / 6, { verb: 0.4, echo: 0.25 }));         // a file a sixteenth
[[79, 86], [82, 89], [86, 91]].forEach(([a, b], k) => { const t = CUE.checks + k * E; put(B.ui, t, S.bell(a, 0.16), 0.2, -0.3, { verb: 0.5 }); put(B.ui, t + 0.05, S.bell(b, 0.2), 0.2, 0.3, { verb: 0.5 }); });
[82, 86, 89, 94].forEach((m, k) => put(B.ui, CUE.ready + k * 0.045, S.bell(m, 0.5), 0.24, -0.4 + k * 0.27, { verb: 0.7, echo: 0.3 }));           // "Script ready"
put(B.fx, CUE.ready, S.impact({ dur: 0.8, base: 44, sweep: 50, decay: 0.25, noise: 0.2, crack: 0.2, seed: 21 }), 0.4, 0, { verb: 0.3 });
[86, 89, 91, 94].forEach((m, k) => put(B.ui, CUE.chips + k * E, S.blip(m, { decay: 0.08 }), 0.2, (k % 2 ? 1 : -1) * 0.4, { verb: 0.5, echo: 0.3 }));              // a request an eighth
[75, 79, 82, 84, 87, 91].forEach((m, k) => {                                                                                                       // a tile an eighth
  const t = CUE.tiles + k * E;
  put(B.ui, t, S.blip(m, { decay: 0.08 }), 0.18, (k % 2 ? 1 : -1) * 0.45, { verb: 0.5, echo: 0.3 });
  if (k) put(B.fx, t, S.impact({ dur: 0.4, base: 70, sweep: 60, decay: 0.08, noise: 0.5, crack: 0.4, seed: 30 + k }), 0.2, (k % 2 ? 1 : -1) * 0.3, { verb: 0.3 });
});

// ---- 16–20: the call to action, the logo
put(B.fx, CUT.cta, S.impact({ dur: 1.4, base: 36, sweep: 110, decay: 0.4, noise: 0.8, crack: 0.8, seed: 40 }), 0.75, 0, { verb: 0.5 });
put(B.drums, CUT.cta, KICK, 0.9); put(B.drums, CUE.building, KICK, 0.9);
put(B.drums, CUT.cta, S.crash(2, 4), 0.26, 0.1, { verb: 0.3 });
put(B.drums, CUE.building, S.clap(50), 0.56, 0, { verb: 0.25 });
hit(CUT.cta, { gain: 0.54, dur: 0.6, decay: 0.26 }); hit(CUE.building, { gain: 0.54, up: 12, dur: 0.6, decay: 0.26 });
for (const t of grid(CUT.cta, CUE.logo, E)) put(B.bass, t, S.bass(F.bass, 0.16), Math.round(t / E) % 2 ? 0.44 : 0.28);
grid(CUT.cta + E, CUE.logo, BEAT).forEach((t, k) => put(B.drums, t, S.hat(0.09, 90 + k), 0.24, 0.25));
sweep(B.fx, CUE.logo - 0.3, S.whoosh(0.3, 400, 4200, { seed: 41, peak: 0.7, f2: 900, q: 1.3 }), 0.36, 0.9, -0.9, { verb: 0.25 });               // the dark slash, right to left
put(B.fx, CUE.logo, S.impact({ dur: 2.8, base: 34, sweep: 80, decay: 0.9, noise: 0.6, crack: 0.4, seed: 41 }), 0.85, 0, { verb: 0.6 });            // the one low hit on the logo
put2(B.hits, CUE.logo, S.stab([43, 55, 58, 62, 67, 69], 2.9, { bright: 4200, decay: 1.1, floor: 420, seed: 99, attack: 0.006 }), 0.5, { verb: 0.6, echo: 0.15 });
put2(B.music, CUE.logo, S.pad([55, 62, 67, 69, 74], DUR - CUE.logo - 0.05, { cutoff: t => 1400 + 2600 * Math.exp(-t / 1.6), attack: 0.3, release: 1.3, hp: 180, seed: 5 }), 0.24, { verb: 0.5 });
[[CUE.url, 86], [CUE.tag, 79], [CUE.today, 82]].forEach(([t, m], k) => {
  put(B.ui, t, S.bell(m, 0.45), 0.2, (k - 1) * 0.3, { verb: 0.7, echo: 0.3 });
  put(B.ui, t + 0.06, S.bell(m + 7, 0.5), 0.14, (1 - k) * 0.3, { verb: 0.7, echo: 0.3 });
});
const HEART = S.kick({ dur: 0.4, base: 44, sweep: 60, decay: 0.16, click: 0.05, drive: 1.2 });
grid(CUE.url, 19.4, BEAT).forEach((t, k) => put(B.drums, t, HEART, 0.5 * 0.8 ** k));                                                              // the end card's pulse

// ---- the mix
// the kick pushes the bass, the held chord and the arpeggio down for a moment (the pump) — not the stabs on the words, the effects or the interface
const duck = new Float64Array(N).fill(1);
for (const t of [...kicks, CUT.cta, CUE.building]) {
  const s0 = Math.round(t * SR);
  for (let i = 0; i < 0.45 * SR && s0 + i < N; i++) { const s = i / SR, g = 1 - 0.7 * Math.min(1, s / 0.004) * Math.exp(-Math.max(0, s - 0.004) / 0.1); if (g < duck[s0 + i]) duck[s0 + i] = g; }
}
for (const b of [B.bass, B.music, B.echo]) for (let i = 0; i < N; i++) { b.L[i] *= duck[i]; b.R[i] *= duck[i]; }
// the reverb hears no bass: a boom in the room would smear the whole mix
{ const a = new S.SVF(), b = new S.SVF(); for (let i = 0; i < N; i++) { a.tick(B.verb.L[i], 320, 0.707); b.tick(B.verb.R[i], 320, 0.707); B.verb.L[i] = a.high; B.verb.R[i] = b.high; } }
const [vl, vr] = S.reverb(B.verb.L, B.verb.R), [el, er] = S.pingPong(B.echo.L, B.echo.R, { time: 3 * X });
const GAIN = { drums: 1, bass: 1, music: 1.3, hits: 1.15, fx: 1, ui: 1.25, reverb: 1.1, echo: 0.9 };
const stems = { ...B, reverb: { L: vl, R: vr }, echo: { L: el, R: er } };
const L = new Float64Array(N), R = new Float64Array(N);
// each bus's level in every part of the ad: RMS / peak in dB, after its gain
const PARTS = [['hook', 0, 2], ['wait', 2, 4], ['turn', 4, 6], ['build', 6, 10], ['product', 10, 14], ['proof', 14, 16], ['cta', 16, 17], ['card', 17, 20]];
const measure = (l, r, from, to, g) => {
  let s = 0, pk = 0; const a = Math.round(from * SR), b = Math.round(to * SR);
  for (let i = a; i < b; i++) { s += l[i] * l[i] + r[i] * r[i]; pk = Math.max(pk, Math.abs(l[i]), Math.abs(r[i])); }
  const f = x => (x * g < 1e-5 ? '  --' : (20 * Math.log10(x * g)).toFixed(0).padStart(4));
  return `${f(Math.sqrt(s / (2 * (b - a))))}/${f(pk)}`;
};
console.log(`${''.padEnd(7)}${PARTS.map(p => p[0].padStart(10)).join('')}`);
for (const k of Object.keys(GAIN)) {
  console.log(`${k.padEnd(7)}${PARTS.map(([, a, b]) => measure(stems[k].L, stems[k].R, a, b, GAIN[k]).padStart(10)).join('')}`);
  for (let i = 0; i < N; i++) { L[i] += stems[k].L[i] * GAIN[k]; R[i] += stems[k].R[i] * GAIN[k]; }
}
console.log(`${'mix'.padEnd(7)}${PARTS.map(([, a, b]) => measure(L, R, a, b, MASTER).padStart(10)).join('')}`);
// 45 ms of nothing before each drop and before the logo, a rumble filter, a little saturation, the limiter, the fade
// (the tilt: a phone has no sub and little air, so a little less under 70 Hz and a little more over 3 kHz)
const chan = () => ({ rumble: new S.SVF(), low: new S.SVF(), high: new S.SVF() });
const tilt = (f, x) => { f.rumble.tick(x, 32, 0.707); const y = f.rumble.high; f.low.tick(y, 70, 0.6); f.high.tick(y, 3000, 0.6); return y + (LOW - 1) * f.low.low + (HIGH - 1) * f.high.high; };
const cl = chan(), cr = chan();
for (let i = 0; i < N; i++) {
  const t = i / SR; let g = MASTER;
  for (const drop of [CUT.turn, CUT.cta, CUE.logo]) if (t >= drop - 0.045 && t < drop) g *= Math.max(0, 1 - (t - (drop - 0.045)) / 0.006);
  g *= Math.min(1, Math.max(0, (DUR - 0.03 - t) / 0.55));                      // out over the last half second
  L[i] = Math.tanh(tilt(cl, L[i] * g) * 1.25) / 1.25; R[i] = Math.tanh(tilt(cr, R[i] * g) * 1.25) / 1.25;
}
const reduced = S.limit(L, R, CEIL);
let peak = 0; for (let i = 0; i < N; i++) peak = Math.max(peak, Math.abs(L[i]), Math.abs(R[i]));

// ---- the file
const file = path.join(HERE, 'public/whywait/audio/track.wav');
fs.mkdirSync(path.dirname(file), { recursive: true });
const wav = Buffer.alloc(44 + N * 4);
wav.write('RIFF', 0); wav.writeUInt32LE(36 + N * 4, 4); wav.write('WAVEfmt ', 8); wav.writeUInt32LE(16, 16); wav.writeUInt16LE(1, 20); wav.writeUInt16LE(2, 22);
wav.writeUInt32LE(SR, 24); wav.writeUInt32LE(SR * 4, 28); wav.writeUInt16LE(4, 32); wav.writeUInt16LE(16, 34); wav.write('data', 36); wav.writeUInt32LE(N * 4, 40);
for (let i = 0; i < N; i++) { wav.writeInt16LE(Math.round(L[i] * 32767), 44 + i * 4); wav.writeInt16LE(Math.round(R[i] * 32767), 46 + i * 4); }
fs.writeFileSync(file, wav);
const { lufs, truePeak } = loudness(file);
console.log(`\n${path.relative(HERE, file)}: ${DUR} s, peak ${(20 * Math.log10(peak)).toFixed(1)} dBFS, limiter working ${(reduced * 100).toFixed(0)}% of the time`);
console.log(`loudness ${lufs.toFixed(1)} LUFS, true peak ${truePeak.toFixed(1)} dBTP`);
