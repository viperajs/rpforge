#!/usr/bin/env node
/**
 * Synthesises the short's four sound effects into public/sfx/ (mono WAV,
 * 44.1 kHz). Nothing is sampled: every sound is built from sines and seeded
 * noise, so the files are the same on every run.
 *
 *   node scripts/sfx.mjs
 *
 *   crackle.wav  10 s of fire: a low roar with sparse pops (scenes 1–2)
 *   hit.wav      a hammer on hot steel over an anvil (every strike)
 *   hiss.wav     the quench: a sizzle that bubbles and dies away (scene 4)
 *   low-hit.wav  one deep hit under the logo (scene 5)
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const SR = 44100;

// Seeded noise (mulberry32), so a render never depends on Math.random.
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const lowpass = (x, hz) => { const k = 1 - Math.exp(-2 * Math.PI * hz / SR); let y = 0; return x.map(v => (y += k * (v - y))); };
const highpass = (x, hz) => { const lp = lowpass(x, hz); return x.map((v, i) => v - lp[i]); };

function write(name, x, peak = 0.9) {
  let m = 0; for (const v of x) m = Math.max(m, Math.abs(v));
  const g = m ? peak / m : 1, n = x.length, b = Buffer.alloc(44 + n * 2);
  b.write('RIFF', 0); b.writeUInt32LE(36 + n * 2, 4); b.write('WAVEfmt ', 8);
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(SR, 24); b.writeUInt32LE(SR * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34);
  b.write('data', 36); b.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) b.writeInt16LE(Math.round(Math.max(-1, Math.min(1, x[i] * g)) * 32767), 44 + i * 2);
  fs.writeFileSync(path.join(HERE, 'public', 'sfx', name), b);
}
const buf = s => new Float64Array(Math.round(s * SR));

// ---- fire: brown-noise roar, slowly breathing, with pops ----
{
  const r = rng(7), x = buf(10);
  let br = 0;
  for (let i = 0; i < x.length; i++) {
    br = (br + (r() * 2 - 1) * 0.02) * 0.995;
    const t = i / SR;
    x[i] = br * (0.7 + 0.3 * Math.sin(2 * Math.PI * 0.31 * t) * Math.sin(2 * Math.PI * 0.17 * t + 1));
  }
  const roar = lowpass(x, 500);
  const pops = buf(10);
  for (let t = 0.05; t < 9.9; t += 0.03 + r() * 0.22) {
    const s0 = Math.round(t * SR), amp = 0.25 + r() * 0.75, len = Math.round((0.004 + r() * 0.02) * SR);
    for (let i = 0; i < len; i++) pops[s0 + i] += amp * (r() * 2 - 1) * Math.exp(-i / (len / 4));
  }
  const pk = highpass(pops, 1800);
  write('crackle.wav', roar.map((v, i) => v * 6 + pk[i] * 0.55), 0.8);
}

// ---- hammer: inharmonic metal partials, a noise snap and a thud ----
{
  const r = rng(11), x = buf(1.3);
  const partials = [[523, 1, 7], [1378, .55, 9], [2207, .35, 12], [3151, .22, 16], [4410, .12, 22]];
  for (let i = 0; i < x.length; i++) {
    const t = i / SR;
    let v = 0;
    for (const [f, a, d] of partials) v += a * Math.sin(2 * Math.PI * f * t) * Math.exp(-t * d);
    v += 1.2 * Math.sin(2 * Math.PI * (95 - 30 * t) * t) * Math.exp(-t * 18);
    v += 0.9 * (r() * 2 - 1) * Math.exp(-t * 90);
    x[i] = v;
  }
  write('hit.wav', x, 0.9);
}

// ---- quench: a bright sizzle with bubbling, dying away ----
{
  const r = rng(23), n = buf(2.6);
  for (let i = 0; i < n.length; i++) n[i] = r() * 2 - 1;
  const hiss = highpass(n, 3000);
  const body = lowpass(highpass(n, 600), 2500);
  const x = buf(2.6);
  let bub = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR;
    if (i % 400 === 0) bub = 0.6 + 0.4 * r();
    const env = Math.min(1, t / 0.03) * (t < 0.4 ? 1 : Math.exp(-(t - 0.4) * 1.7));
    x[i] = env * (hiss[i] * 0.9 + body[i] * 0.5 * bub);
  }
  write('hiss.wav', x, 0.85);
}

// ---- logo: a deep falling boom ----
{
  const r = rng(31), x = buf(1.8);
  let ph = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / SR, f = 38 + 34 * Math.exp(-t * 6);
    ph += 2 * Math.PI * f / SR;
    x[i] = Math.sin(ph) * Math.min(1, t / 0.008) * Math.exp(-t * 2.4) + 0.25 * (r() * 2 - 1) * Math.exp(-t * 40);
  }
  write('low-hit.wav', lowpass(x, 900), 0.9);
}
console.log('public/sfx: crackle.wav hit.wav hiss.wav low-hit.wav');
