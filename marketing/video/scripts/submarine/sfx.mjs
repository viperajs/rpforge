#!/usr/bin/env node
/**
 * Synthesises the submarine short's sound effects into public/submarine/sfx/
 * (mono WAV, 44.1 kHz). Nothing is sampled: every sound is built from sines
 * and seeded noise, so the files are the same on every run.
 *
 *   node scripts/submarine/sfx.mjs
 *
 *   hum.wav      17 s of low underwater drone under scenes 1–5
 *   alarm.wav    a muffled pulse every 0.8 s from 0 s, in step with the red light
 *   click.wav    the hose's connector latching into the valve
 *   hiss.wav     air filling the suit
 *   rush.wav     the chamber flooding: a swell of water with bubbles
 *   ratchet.wav  the hatch wheel turning
 *   clunk.wav    the hatch opening: a heavy metal clunk
 *   whoosh.wav   the ascent: a rising swell, at its peak about 0.75 s in
 *   low-hit.wav  one deep hit under the logo
 */
import fs from 'node:fs';
import path from 'node:path';
import { band, buf, highpass, lowpass, rng, save, SR } from '../lib/synth.mjs';
import { FILES } from './script.mjs';

fs.mkdirSync(FILES.sfx, { recursive: true });
const out = name => path.join(FILES.sfx, name);
const env = (t, a, d) => Math.min(1, t / a) * Math.exp(-t * d);

// ---- hum: a low drone that slowly beats, and a soft rumble of water ----
{
  const r = rng(3), x = buf(17);
  let br = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR;
    br = (br + (r() * 2 - 1) * 0.02) * 0.996;
    x[i] = 0.55 * Math.sin(2 * Math.PI * 46 * t) * (0.75 + 0.25 * Math.sin(2 * Math.PI * 0.21 * t))
      + 0.35 * Math.sin(2 * Math.PI * 69.3 * t + 0.7) * (0.6 + 0.4 * Math.sin(2 * Math.PI * 0.13 * t + 2))
      + 4 * br * (0.7 + 0.3 * Math.sin(2 * Math.PI * 0.09 * t));
  }
  save(out('hum.wav'), lowpass(lowpass(x, 260), 260), 0.8);
}

// ---- alarm: a two-tone pulse at k × 0.8 s, muffled as if through the hull ----
{
  const x = buf(8);
  for (let k = 0; k * 0.8 < 7.8; k++) {
    const s0 = Math.round(k * 0.8 * SR);
    for (let i = 0; i < 0.34 * SR && s0 + i < x.length; i++) {
      const t = i / SR, e = Math.min(1, t / 0.015) * Math.exp(-t * 9);
      x[s0 + i] += e * (Math.sin(2 * Math.PI * 640 * t) + 0.45 * Math.sin(2 * Math.PI * 960 * t) + 0.2 * Math.sin(2 * Math.PI * 1280 * t));
    }
  }
  save(out('alarm.wav'), lowpass(lowpass(x, 1700), 2400), 0.85);
}

// ---- click: two quick metallic snaps 30 ms apart ----
{
  const r = rng(5), x = buf(0.5);
  for (const [at, amp] of [[0.0, 1], [0.03, 0.7]]) {
    const s0 = Math.round(at * SR);
    for (let i = 0; i < 0.12 * SR; i++) {
      const t = i / SR;
      x[s0 + i] += amp * ((r() * 2 - 1) * Math.exp(-t * 400) + 0.6 * Math.sin(2 * Math.PI * 3100 * t) * Math.exp(-t * 60) + 0.4 * Math.sin(2 * Math.PI * 1870 * t) * Math.exp(-t * 45));
    }
  }
  save(out('click.wav'), highpass(x, 600), 0.85);
}

// ---- hiss: air through a valve, with a little flutter ----
{
  const r = rng(9), n = buf(1.8);
  for (let i = 0; i < n.length; i++) n[i] = r() * 2 - 1;
  const air = band(n, 1800, 9000), body = band(n, 400, 1600), x = buf(1.8);
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, e = Math.min(1, t / 0.06) * (t < 1.15 ? 1 : Math.exp(-(t - 1.15) * 5));
    x[i] = e * (air[i] * (0.85 + 0.15 * Math.sin(2 * Math.PI * 23 * t)) + 0.35 * body[i]);
  }
  save(out('hiss.wav'), x, 0.8);
}

// ---- rush: water pouring in — a low swell, a splash on top, bubbles rising through it ----
{
  const r = rng(13), n = buf(3.4);
  for (let i = 0; i < n.length; i++) n[i] = r() * 2 - 1;
  const low = lowpass(lowpass(n, 700), 700), splash = band(n, 900, 5000), x = buf(3.4);
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, e = Math.min(1, t / 0.25) * (t < 2.6 ? 1 : Math.exp(-(t - 2.6) * 4));
    x[i] = e * (2.2 * low[i] * (0.8 + 0.2 * Math.sin(2 * Math.PI * 1.3 * t)) + 0.35 * splash[i] * Math.exp(-t * 0.9));
  }
  for (let t = 0.1; t < 3.0; t += 0.025 + r() * 0.09) {
    const s0 = Math.round(t * SR), f0 = 300 + r() * 700, len = Math.round((0.02 + r() * 0.04) * SR), amp = 0.15 + 0.25 * r();
    let ph = 0;
    for (let i = 0; i < len && s0 + i < x.length; i++) {
      const tt = i / SR; ph += 2 * Math.PI * f0 * (1 + 3 * tt / 0.06) / SR;
      x[s0 + i] += amp * Math.sin(ph) * Math.sin(Math.PI * i / len);
    }
  }
  save(out('rush.wav'), x, 0.85);
}

// ---- ratchet: the wheel's pawl, a click every 55 ms, slowing at the end ----
{
  const r = rng(17), x = buf(0.7);
  for (let t = 0, k = 0; t < 0.52; t += 0.05 + 0.012 * k * k / 10, k++) {
    const s0 = Math.round(t * SR), amp = 0.7 + 0.3 * r();
    for (let i = 0; i < 0.04 * SR && s0 + i < x.length; i++) {
      const tt = i / SR;
      x[s0 + i] += amp * ((r() * 2 - 1) * Math.exp(-tt * 300) + 0.5 * Math.sin(2 * Math.PI * 2400 * tt) * Math.exp(-tt * 90));
    }
  }
  save(out('ratchet.wav'), band(x, 900, 7000), 0.8);
}

// ---- clunk: a heavy hatch unseating — a low thud and ringing steel ----
{
  const r = rng(19), x = buf(1.4);
  const partials = [[173, 1, 6], [409, 0.6, 8], [731, 0.35, 11], [1168, 0.2, 15], [1702, 0.1, 20]];
  for (let i = 0; i < x.length; i++) {
    const t = i / SR;
    let v = 1.4 * Math.sin(2 * Math.PI * (78 - 24 * t) * t) * env(t, 0.002, 9);
    for (const [f, a, d] of partials) v += 0.55 * a * Math.sin(2 * Math.PI * f * t) * env(t, 0.001, d);
    v += 0.8 * (r() * 2 - 1) * Math.exp(-t * 120);
    x[i] = v;
  }
  save(out('clunk.wav'), lowpass(x, 4000), 0.9);
}

// ---- whoosh: noise through a band that sweeps up as it swells, then falls away ----
{
  const r = rng(23), x = buf(2.2);
  let lo = 0, bp = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, f = 260 + 2300 * Math.pow(Math.min(1, t / 1.1), 1.6);
    const g = 2 * Math.sin(Math.PI * f / SR), q = 0.9;     // a state-variable band-pass
    const hp = (r() * 2 - 1) - lo - q * bp;
    bp += g * hp; lo += g * bp;
    const e = Math.pow(Math.min(1, t / 0.75), 2) * (t < 0.75 ? 1 : Math.exp(-(t - 0.75) * 2.6));
    x[i] = e * bp;
  }
  save(out('whoosh.wav'), x, 0.85);
}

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
console.log(`${path.relative(process.cwd(), FILES.sfx)}: hum alarm click hiss rush ratchet clunk whoosh low-hit`);
