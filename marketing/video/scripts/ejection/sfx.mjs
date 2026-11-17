#!/usr/bin/env node
/**
 * Synthesises the ejection short's sound effects into public/ejection/sfx/
 * (mono WAV, 44.1 kHz). Nothing is sampled: every sound is built from sines
 * and seeded noise, so the files are the same on every run.
 *
 *   node scripts/ejection/sfx.mjs
 *
 *   alarm.wav     the cockpit's warning: two beeps every 0.8 s from 0 s, in step with the red light
 *   wind.wav      17 s of rushing air under scenes 1–5
 *   bang.wav      the canopy blowing off: a sharp crack and a thump
 *   rocket.wav    the seat's rocket: a roar that dies away
 *   snap.wav      the small chute opening: a fabric snap and its flutter
 *   snap-big.wav  the main parachute opening: a deeper whump and a longer flutter
 *   low-hit.wav   one deep hit under the logo
 */
import fs from 'node:fs';
import path from 'node:path';
import { band, buf, highpass, lowpass, rng, save, SR } from '../lib/synth.mjs';
import { FILES } from './script.mjs';

fs.mkdirSync(FILES.sfx, { recursive: true });
const out = name => path.join(FILES.sfx, name);
const noise = (r, s) => { const x = buf(s); for (let i = 0; i < x.length; i++) x[i] = r() * 2 - 1; return x; };

// ---- alarm: "bip-bip" at 0 and 0.2 s of every 0.8 s ----
{
  const x = buf(8);
  for (let k = 0; k * 0.8 < 7.8; k++) {
    for (const at of [0, 0.2]) {
      const s0 = Math.round((k * 0.8 + at) * SR);
      for (let i = 0; i < 0.13 * SR && s0 + i < x.length; i++) {
        const t = i / SR, e = Math.min(1, t / 0.006) * Math.min(1, (0.13 - t) / 0.02);
        x[s0 + i] += e * (Math.sin(2 * Math.PI * 1046 * t) + 0.35 * Math.sin(2 * Math.PI * 2092 * t) + 0.15 * Math.sin(2 * Math.PI * 3138 * t));
      }
    }
  }
  save(out('alarm.wav'), lowpass(x, 5000), 0.8);
}

// ---- wind: rushing air with slow gusts and a low rumble ----
{
  const r = rng(41), n = noise(r, 17), air = band(n, 250, 1400), hiss = band(n, 1800, 5000), x = buf(17);
  let br = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR;
    br = (br + (r() * 2 - 1) * 0.02) * 0.997;
    const gust = 0.65 + 0.25 * Math.sin(2 * Math.PI * 0.23 * t) + 0.1 * Math.sin(2 * Math.PI * 0.61 * t + 1);
    x[i] = gust * (air[i] + 0.25 * hiss[i]) + 3 * br;
  }
  save(out('wind.wav'), lowpass(x, 3000), 0.75);
}

// ---- bang: a sharp crack, a crunch and a thump ----
{
  const r = rng(43), n = noise(r, 1.2), crack = highpass(n, 1200), crunch = band(n, 300, 2200), x = buf(1.2);
  for (let i = 0; i < x.length; i++) {
    const t = i / SR;
    x[i] = 1.4 * crack[i] * Math.min(1, t / 0.0015) * Math.exp(-t * 55)
      + 0.9 * crunch[i] * Math.exp(-t * 9)
      + 1.3 * Math.sin(2 * Math.PI * (72 - 20 * t) * t) * Math.min(1, t / 0.003) * Math.exp(-t * 7)
      + 0.25 * Math.sin(2 * Math.PI * 1180 * t) * Math.exp(-t * 14);
  }
  save(out('bang.wav'), x, 0.92);
}

// ---- rocket: a roar with crackle that holds, then dies away ----
{
  const r = rng(47), n = noise(r, 2.2), roar = lowpass(lowpass(n, 1400), 1400), x = buf(2.2);
  let crackle = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, e = Math.min(1, t / 0.02) * (t < 0.55 ? 1 : Math.exp(-(t - 0.55) * 2.4));
    if (r() < 0.004) crackle = 0.6 + 0.4 * r();
    crackle *= 0.985;
    x[i] = e * (2.2 * roar[i] + 0.35 * crackle * (r() * 2 - 1) + 0.9 * Math.sin(2 * Math.PI * 48 * t) * (0.6 + 0.4 * r()));
  }
  save(out('rocket.wav'), x, 0.88);
}

// ---- snaps: a fabric crack, a whump under it, a flutter after ----
function snap(seed, seconds, whumpHz, flutterLen, file) {
  const r = rng(seed), n = noise(r, seconds), crack = band(n, 900, 4500), cloth = band(n, 300, 2400), x = buf(seconds);
  for (let i = 0; i < x.length; i++) {
    const t = i / SR;
    x[i] = 1.2 * crack[i] * Math.min(1, t / 0.003) * Math.exp(-t * 38)
      + 0.7 * cloth[i] * (0.5 + 0.5 * Math.sin(2 * Math.PI * 34 * t)) * Math.exp(-t * (3 / flutterLen))
      + 1.1 * Math.sin(2 * Math.PI * whumpHz * t) * Math.min(1, t / 0.008) * Math.exp(-t * 10);
  }
  save(out(file), x, 0.88);
}
snap(53, 0.8, 130, 0.3, 'snap.wav');
snap(59, 1.2, 74, 0.6, 'snap-big.wav');

// ---- low hit: one deep falling boom ----
{
  const r = rng(31), x = buf(1.8);
  let ph = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, f = 38 + 34 * Math.exp(-t * 6);
    ph += 2 * Math.PI * f / SR;
    x[i] = Math.sin(ph) * Math.min(1, t / 0.008) * Math.exp(-t * 2.4) + 0.25 * (r() * 2 - 1) * Math.exp(-t * 40);
  }
  save(out('low-hit.wav'), lowpass(x, 900), 0.9);
}
console.log(`${path.relative(process.cwd(), FILES.sfx)}: alarm wind bang rocket snap snap-big low-hit`);
