// Files a take that was generated in the ElevenLabs app (or through its
// connector) as the cached take of the configured voice, so the build uses it
// like one the API returned.
//
//   node scripts/vo-import.mjs <take.mp3> <timing.json> [--free-plan]
//
// Why this exists: the API refuses library voices such as Noah to free plans
// (402 paid_plan_required), so the with-timestamps endpoint cannot return this
// take, while the app generates it. The timing then comes from a second file:
// a transcription of the take with character timestamps (the speech-to-text
// endpoint, timestamps_granularity=character), or the word list the app
// returns with the audio. This script matches it to vo/script.json letter by
// letter, corrects it on the recording itself (a word that follows a pause
// starts where the pause ends), and writes the alignment in the shape the
// with-timestamps endpoint returns, a character at a time.
//
// --free-plan marks the take as made on a free plan: non-commercial. The check
// keeps saying so until a take from a paid plan replaces it.
import { execFileSync } from 'node:child_process';
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { paths } from './lib/env.mjs';
import { cacheFiles, readScript, silences } from './lib/take.mjs';
import { readWav } from './lib/wav.mjs';

const args = process.argv.slice(2);
const [mp3, wordsFile] = args.filter((a) => !a.startsWith('--'));
if (!mp3 || !wordsFile) fail('Usage: node scripts/vo-import.mjs <take.mp3> <timing.json> [--free-plan]');
const { script, spoken, request } = readScript();

const given = JSON.parse(readFileSync(wordsFile, 'utf8'));
const heard = (given.words ?? given).filter((w) => (w.type ?? 'word') === 'word');
const letters = (text) => text.toLowerCase().replace(/[^a-z0-9]/g, '');
if (letters(heard.map((w) => w.text).join('')).length < letters(spoken).length * 0.9) {
  fail('This timing file does not look like the script:\n  file:   ' + heard.map((w) => w.text).join(' ') + '\n  script: ' + spoken);
}

mkdirSync(paths.work, { recursive: true });
mkdirSync(paths.voCache, { recursive: true });
const wav = join(paths.work, 'vo-import.wav');
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', mp3, '-ac', '1', '-ar', '48000', '-c:a', 'pcm_s16le', wav]);
const audio = readWav(wav).channels[0];
const seconds = audio.length / 48000;

// ── A start and an end for every character of the script's text.
// What was heard, a letter at a time: its own time when the file has one
// (a transcription with character timestamps), else its share of its word
// (a vowel takes half as long again as a consonant).
const weight = (c) => (/[aeiouy]/i.test(c) ? 1.5 : 1);
const heardLetters = [];
let perCharacter = true;
for (const w of heard) {
  if (Array.isArray(w.characters) && w.characters.length) {
    for (const c of w.characters) if (/[a-z0-9]/i.test(c.text)) heardLetters.push({ c: c.text.toLowerCase(), start: c.start, end: c.end });
    continue;
  }
  perCharacter = false;
  const mine = [...w.text].filter((c) => /[a-z0-9]/i.test(c));
  const total = mine.reduce((sum, c) => sum + weight(c), 0);
  let t = w.start;
  for (const c of mine) {
    const d = ((w.end - w.start) * weight(c)) / total;
    heardLetters.push({ c: c.toLowerCase(), start: t, end: t + d });
    t += d;
  }
}
// The script's letters matched to the heard ones in order (the longest common
// run of both): a transcription writes "RPforge.co" where the voice was given
// "RP Forge dot co.", and every letter they share still lines up.
const chars = [...spoken].map((c) => ({ c, start: null, end: null }));
const mineIdx = chars.map((x, i) => (/[a-z0-9]/i.test(x.c) ? i : -1)).filter((i) => i >= 0);
{
  const A = mineIdx.map((i) => chars[i].c.toLowerCase());
  const B = heardLetters.map((h) => h.c);
  const L = Array.from({ length: A.length + 1 }, () => new Uint16Array(B.length + 1));
  for (let i = A.length - 1; i >= 0; i--) {
    for (let j = B.length - 1; j >= 0; j--) L[i][j] = A[i] === B[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  }
  let i = 0;
  let j = 0;
  let matched = 0;
  while (i < A.length && j < B.length) {
    if (A[i] === B[j]) { chars[mineIdx[i]].start = heardLetters[j].start; chars[mineIdx[i]].end = heardLetters[j].end; i++; j++; matched++; }
    else if (L[i + 1][j] >= L[i][j + 1]) i++;
    else j++;
  }
  if (matched < A.length * 0.9) fail(`Only ${matched} of the script's ${A.length} letters were found in the timing file.`);
}
// Whatever has no time of its own (a space, a mark, a letter the file lacks)
// shares the gap between its neighbours.
for (let i = 0; i < chars.length;) {
  if (chars[i].start !== null) { i++; continue; }
  let k = i;
  while (k < chars.length && chars[k].start === null) k++;
  const from = i ? chars[i - 1].end : 0;
  const to = k < chars.length ? Math.max(from, chars[k].start) : Math.max(from, seconds);
  // A run that holds letters takes the gap; one of spaces and marks stays short.
  const span = to - from;
  for (let n = i; n < k; n++) {
    chars[n].start = from + (span * (n - i)) / (k - i);
    chars[n].end = from + (span * (n - i + 1)) / (k - i);
  }
  i = k;
}

// ── A pause in the recording is a fact; the timing file is an estimate. The
// word nearest the end of a pause starts there, and the one before it ends
// where the pause begins.
const words = [];
{
  let at = 0;
  for (const text of spoken.split(' ')) {
    words.push({ text, from: at, to: at + text.length });
    at += text.length + 1;
  }
}
const startOf = (w) => chars[w.from].start;
const moved = [];
for (const [from, to] of silences(audio, 48000, { min: 0.08 })) {
  if (to >= seconds - 0.01) continue;
  let best = -1;
  words.forEach((w, i) => {
    if (Math.abs(startOf(w) - to) <= 0.3 && (best < 0 || Math.abs(startOf(w) - to) < Math.abs(startOf(words[best]) - to))) best = i;
  });
  if (best < 0) continue;
  const w = words[best];
  if (Math.abs(startOf(w) - to) >= 0.03) moved.push(`${w.text} ${startOf(w).toFixed(2)} → ${to.toFixed(2)}`);
  chars[w.from].start = to;
  chars[w.from].end = Math.max(chars[w.from].end, to + 0.01);
  if (best > 0) {
    const prev = words[best - 1];
    for (let n = prev.from; n < w.from; n++) {
      chars[n].start = Math.min(chars[n].start, from);
      chars[n].end = Math.min(chars[n].end, from);
    }
    chars[w.from - 1].start = Math.min(chars[w.from - 1].start, from);   // the space is the pause
    chars[w.from - 1].end = to;
  }
}
for (let n = 1; n < chars.length; n++) {
  if (chars[n].start < chars[n - 1].start) chars[n].start = chars[n - 1].start;
  if (chars[n].end < chars[n].start) chars[n].end = chars[n].start;
}

const r3 = (x) => Math.round(x * 1000) / 1000;
const characters = chars.map((x) => x.c);
const starts = chars.map((x) => r3(x.start));
const ends = chars.map((x) => r3(x.end));

const files = cacheFiles(script, request, script.voice);
copyFileSync(mp3, files.mp3);
writeFileSync(files.meta, JSON.stringify({
  voice: script.voice, model: script.model, output_format: script.outputFormat,
  text: spoken, created: new Date().toISOString(),
  source: 'ElevenLabs app (text to speech): the API refuses this voice to free plans',
  alignment_from: (perCharacter
    ? 'a transcription of the take with character timestamps, matched to the script letter by letter'
    : 'the word list that came with the take, its letters spread within each word')
    + '; a word after a pause starts where the recording\'s pause ends',
  non_commercial: args.includes('--free-plan'),
  words: words.map((w) => ({ text: w.text, start: r3(chars[w.from].start), end: r3(chars[w.to - 1].end) })),
  alignment: { characters, character_start_times_seconds: starts, character_end_times_seconds: ends },
  normalized_alignment: null,
}, null, 1));
console.log(`vo-import: filed the take as vo/cache/${files.hash}.mp3 (${seconds.toFixed(2)} s, ${words.length} words)`);
if (moved.length) console.log('vo-import: moved onto the recording\'s pauses: ' + moved.join(', '));

function fail(message) {
  console.error(`vo-import: ${message}`);
  process.exit(1);
}
