#!/usr/bin/env node
/**
 * Times a voiceover take recorded anywhere (the voice app, a connector, a
 * studio) so the video can use it: transcribes it with word timestamps and
 * maps them onto the script's own words.
 *
 *   node scripts/align.mjs <take.mp3> [--voice <voice id>] [--note "..."]
 *
 * Copies the take to public/vo/forge-vo.DRAFT.mp3 and writes
 * public/vo/forge-vo.DRAFT.json in the format scripts/vo.mjs writes
 * ({text, start[], end[]} per character of the spoken script). Then run
 * scripts/place-cut.mjs and `npm run audio`.
 *
 * The transcript's words are matched to the script's in order (an edit-distance
 * alignment that knows "RP" is "R P" and "5M" is "Five M"); a script word the
 * transcript missed takes the time between its neighbours. Across every real
 * pause the edges are then moved to where the sound actually stops and starts
 * (scripts/envelope.mjs) — the transcript had "Five" 0.24 s late — and each
 * word's span is spread over its letters. Key handling as in scripts/vo.mjs.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { SPOKEN } from './script.mjs';
import { envelope, fallBefore, pauseIn, riseAfter } from './envelope.mjs';

const HERE = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const args = process.argv.slice(2);
const opt = k => { const i = args.indexOf(k); return i >= 0 ? args.splice(i, 2)[1] : null; };
const voice = opt('--voice'), note = opt('--note');
const src = args[0];
if (!src) { console.error('usage: align.mjs <take.mp3> [--voice id] [--note "..."]'); process.exit(1); }

function readKey() {
  for (const f of [path.join(HERE, '.env.local'), path.join(HERE, '..', '..', '.env.local')]) {
    if (!fs.existsSync(f)) continue;
    const m = fs.readFileSync(f, 'utf8').match(/^\s*ELEVENLABS_API_KEY\s*=\s*["']?([^"'\s]+)/m);
    if (m) return m[1];
  }
  return process.env.ELEVENLABS_API_KEY || 'placeholder';
}

const audio = fs.readFileSync(src);
const form = new FormData();
form.append('model_id', 'scribe_v1');
form.append('timestamps_granularity', 'word');
form.append('language_code', 'en');
form.append('file', new Blob([audio], { type: 'audio/mpeg' }), 'take.mp3');
const res = await fetch('https://api.elevenlabs.io/v1/speech-to-text', { method: 'POST', headers: { 'xi-api-key': readKey() }, body: form });
if (!res.ok) { console.error(`transcription failed: HTTP ${res.status} ${(await res.text()).slice(0, 300)}`); process.exit(1); }
const heard = (await res.json()).words.filter(w => w.type === 'word');

// The transcript's words, split the way the script spells them.
const norm = s => s.toLowerCase().replace(/[^a-z0-9']/g, '');
const T = [];
for (const w of heard) {
  const n = norm(w.text);
  const parts = n === 'rp' ? ['r', 'p'] : n === 'rpforge' ? ['r', 'p', 'forge'] : /^(5m|fivem)$/.test(n) ? ['five', 'm'] : n === '5' ? ['five'] : [n];
  const d = (w.end - w.start) / parts.length;
  parts.forEach((p, k) => T.push({ n: p, start: w.start + k * d, end: w.start + (k + 1) * d }));
}
const S = [...SPOKEN.matchAll(/\S+/g)].map(m => ({ n: norm(m[0]), index: m.index, len: m[0].length }));

// Edit-distance alignment of the script's words (S) with the heard ones (T).
const D = Array.from({ length: S.length + 1 }, (_, i) => Array.from({ length: T.length + 1 }, (_, j) => (i === 0 ? j : j === 0 ? i : 0)));
for (let i = 1; i <= S.length; i++) for (let j = 1; j <= T.length; j++)
  D[i][j] = Math.min(D[i - 1][j] + 1, D[i][j - 1] + 1, D[i - 1][j - 1] + (S[i - 1].n === T[j - 1].n ? 0 : 1));
const at = new Array(S.length).fill(null);
for (let i = S.length, j = T.length; i > 0 && j > 0;) {
  if (D[i][j] === D[i - 1][j - 1] + (S[i - 1].n === T[j - 1].n ? 0 : 1)) { at[i - 1] = T[j - 1]; i--; j--; }
  else if (D[i][j] === D[i - 1][j] + 1) i--;
  else j--;
}
const missed = S.filter((_, i) => !at[i]).map(s => s.n);
// A word the transcript missed takes the time between its neighbours.
for (let i = 0; i < S.length; i++) if (!at[i]) {
  const prev = at.slice(0, i).reverse().find(Boolean), next = at.slice(i + 1).find(Boolean);
  const a = prev ? prev.end : 0, b = next ? next.start : a + 0.3;
  at[i] = { start: a, end: Math.max(a + 0.05, b) };
}
// The transcriber's word edges are only roughly right, so where two words have a
// real pause between them, both edges move to where the sound actually stops
// and starts again.
const db = envelope(src);
for (let i = 0; i + 1 < S.length; i++) {
  const p = pauseIn(db, at[i].end - 0.12, at[i + 1].start + 0.12);
  if (!p) continue;
  const rise = riseAfter(db, p.t, at[i + 1].end), fall = fallBefore(db, p.t, at[i].start);
  if (rise !== null && rise < at[i + 1].end) at[i + 1] = { ...at[i + 1], start: rise };
  if (fall !== null && fall > at[i].start) at[i] = { ...at[i], end: fall };
}
const start = new Array(SPOKEN.length).fill(0), end = new Array(SPOKEN.length).fill(0);
S.forEach((s, i) => {
  const { start: a, end: b } = at[i], d = (b - a) / s.len;
  for (let k = 0; k < s.len; k++) { start[s.index + k] = a + k * d; end[s.index + k] = a + (k + 1) * d; }
  // the space after the word runs to the next word's start
  if (i + 1 < S.length) for (let c = s.index + s.len; c < S[i + 1].index; c++) { start[c] = b; end[c] = at[i + 1].start; }
});

const out = path.join(HERE, 'public', 'vo');
if (path.resolve(src) !== path.join(out, 'forge-vo.DRAFT.mp3')) fs.copyFileSync(src, path.join(out, 'forge-vo.DRAFT.mp3'));
fs.writeFileSync(path.join(out, 'forge-vo.DRAFT.json'), JSON.stringify({
  draft: note || 'DRAFT: re-record on a paid plan and re-render before publishing.',
  voice, timing: 'scripts/align.mjs: transcript word times mapped onto the script',
  spoken: SPOKEN, text: SPOKEN,
  start: start.map(v => +v.toFixed(3)), end: end.map(v => +v.toFixed(3)),
}));
console.log(`${S.length} script words, ${heard.length} heard, ${missed.length ? `missed: ${missed.join(' ')}` : 'all matched'}; take ${heard.at(-1).end.toFixed(2)} s`);
