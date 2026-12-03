// "Listens" to the finished film: sends its soundtrack — voice, music and
// effects together — to ElevenLabs speech-to-text and compares what comes back
// with the captions. Two questions, answered by a machine that only has the
// sound: can every word be understood over the music, and is each word heard
// when its caption appears?
//
//   node scripts/listen.mjs      exits 1 when a word is lost or a caption is
//                                more than 200 ms from its word
//
// Not part of `npm run build`: it calls the API (a 15-second transcription).
// The key comes from ELEVENLABS_API_KEY in .env.local, as in vo.mjs, and is
// never printed.
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { elevenLabsKey, paths } from './lib/env.mjs';

const video = join(paths.out, 'rpforge-unaware-15s.mp4');
if (!existsSync(video)) fail('out/rpforge-unaware-15s.mp4 is missing — run scripts/render.mjs first.');
const key = elevenLabsKey();
if (!key) fail('ELEVENLABS_API_KEY is missing: add it to marketing/video/.env.local (or the repository\'s .env.local).');

mkdirSync(paths.work, { recursive: true });
const mp3 = join(paths.work, 'listen.mp3');
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', video, '-vn', '-ac', '1', '-ar', '44100', '-b:a', '128k', mp3]);

const form = new FormData();
form.append('file', new Blob([readFileSync(mp3)], { type: 'audio/mpeg' }), 'soundtrack.mp3');
form.append('model_id', 'scribe_v1');
form.append('language_code', 'en');
form.append('timestamps_granularity', 'word');
form.append('tag_audio_events', 'false');
const res = await fetch('https://api.elevenlabs.io/v1/speech-to-text', { method: 'POST', headers: { 'xi-api-key': key }, body: form });
if (!res.ok) fail(`ElevenLabs answered ${res.status}: ${(await res.text()).slice(0, 400)}`);
const heard = await res.json();
writeFileSync(join(paths.work, 'listen.json'), JSON.stringify(heard));

// Letters only: the voice says "RP Forge dot co" and the recogniser writes
// "RPForge.co"; the caption shows "rpforge.co". The letters are what compare.
const letters = (text) => [...text.toLowerCase()].filter((c) => /[a-z0-9]/.test(c));
const vo = JSON.parse(readFileSync(join(paths.data, 'vo.json'), 'utf8'));
const want = [];           // every letter the captions show, with its word
vo.words.forEach((w, i) => letters(w.text).forEach((c, n) => want.push({ c, word: i, first: n === 0 })));
const got = [];            // every letter heard, with the time it is heard
for (const w of heard.words.filter((x) => (x.type ?? 'word') === 'word')) {
  const mine = letters(w.text);
  mine.forEach((c, n) => got.push({ c, t: w.start + ((w.end - w.start) * n) / mine.length }));
}
// The longest run of letters both have, in order.
const L = Array.from({ length: want.length + 1 }, () => new Uint16Array(got.length + 1));
for (let i = want.length - 1; i >= 0; i--) {
  for (let j = got.length - 1; j >= 0; j--) L[i][j] = want[i].c === got[j].c ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
}
const heardAt = new Array(vo.words.length).fill(null);
const lost = new Array(vo.words.length).fill(0);
for (let i = 0, j = 0; i < want.length;) {
  if (j < got.length && want[i].c === got[j].c) {
    if (want[i].first) heardAt[want[i].word] = got[j].t;
    i++; j++;
  } else if (j >= got.length || L[i + 1][j] >= L[i][j + 1]) { lost[want[i].word]++; i++; } else j++;
}

console.log(`listen: heard  "${heard.text.trim()}"`);
let failed = 0;
let worst = 0;
const rows = vo.words.map((w, i) => {
  const missing = lost[i] > letters(w.text).length / 2;
  const off = heardAt[i] === null ? null : heardAt[i] - w.start;
  if (missing) failed++;
  if (off !== null) worst = Math.max(worst, Math.abs(off));
  if (off !== null && Math.abs(off) > 0.2) failed++;
  return `${missing ? 'LOST ' : ''}${w.text} ${off === null ? '—' : (off >= 0 ? '+' : '') + Math.round(off * 1000)}`;
});
console.log('listen: each word, and how many ms after its caption it is heard:');
console.log('        ' + rows.join(' · '));
const all = want.length - lost.reduce((a, b) => a + b, 0);
console.log(`listen: ${all} of ${want.length} letters of the captions were heard; the caption furthest from its word is ${Math.round(worst * 1000)} ms off`);
if (failed) fail('a word was not understood, or a caption is more than 200 ms from its word.');

function fail(message) {
  console.error(`listen: ${message}`);
  process.exit(1);
}
