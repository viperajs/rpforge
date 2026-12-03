// The voice-over: one ElevenLabs take (text-to-speech with timestamps), cached,
// then cut at the pauses between its lines and laid on the video's timeline.
//
//   node scripts/vo.mjs            generate (or reuse the cache), retime, write
//   node scripts/vo.mjs --fresh    ask the API for a new take even if one is cached
//                                  (the final take, once the key is a paid plan's)
//   node scripts/vo.mjs --natural  print the take's own timing and stop
//   node scripts/vo.mjs --offline  never call the API (fail if no take is cached)
//
// Writes  vo/cache/<hash>.mp3 + .json   the take as the API returned it (committed:
//                                       a re-render never bills again)
//         public/audio/vo.wav           the retimed voice, 48 kHz mono
//         src/data/vo.json              words, characters and loudness on the
//                                       video's clock — captions and lip-sync
//
// The key comes from ELEVENLABS_API_KEY in .env.local and goes into one request
// header. It is never printed, logged or written anywhere.
//
// A take made in the ElevenLabs app is filed into the same cache by
// vo-import.mjs; this script then uses it like any other.
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { elevenLabsKey, paths } from './lib/env.mjs';
import { cacheFiles, cached as cachedTake, readScript, silences } from './lib/take.mjs';
import { readWav, writeWav } from './lib/wav.mjs';

const FPS = 30;
const RATE = 48000;
const VIDEO_SECONDS = 15;

const args = new Set(process.argv.slice(2));
const { script, words, spoken, request } = readScript();
const cached = (voice) => cachedTake(script, request, voice);

mkdirSync(paths.voCache, { recursive: true });
mkdirSync(paths.audio, { recursive: true });
mkdirSync(paths.data, { recursive: true });
mkdirSync(paths.work, { recursive: true });

// The configured voice's take when it is cached; else ask for one. A cached
// stand-in is used only when the configured voice cannot be had (see below).
let files = args.has('--fresh') ? null : cached(script.voice);
let standIn = false;
if (files) {
  console.log(`vo: reusing the cached take vo/cache/${files.hash}.mp3 (no API call)`);
} else if (args.has('--offline')) {
  files = script.standIn ? cached(script.standIn) : null;
  if (!files) fail('No take is cached and --offline was given.');
  standIn = true;
  console.log(`vo: reusing the cached STAND-IN take vo/cache/${files.hash}.mp3 (no API call)`);
} else {
  const key = elevenLabsKey();
  if (!key) {
    fail('ELEVENLABS_API_KEY is missing: add it to marketing/video/.env.local (or the repository\'s .env.local).');
  }
  let got = await requestTake(script.voice, key);
  if (got.refused && cached(script.voice)) {
    // --fresh on a plan that may not use the voice: the take that is cached
    // stays the film's voice. Never trade it for a stand-in, never bill for one.
    fail(`${script.voice.name} was refused (${got.refused}). Nothing was changed and nothing was billed: `
      + `the cached take vo/cache/${cached(script.voice).hash}.mp3 is still the film's voice. `
      + '--fresh needs a key from a paid ElevenLabs plan.');
  }
  if (got.refused && script.standIn) {
    // A free ElevenLabs plan cannot use library voices through the API.
    console.warn(`vo: ${script.voice.name} was refused (${got.refused}).`);
    files = cached(script.standIn);
    if (files) {
      console.warn(`vo: reusing the cached STAND-IN take vo/cache/${files.hash}.mp3 (${script.standIn.name}).`);
    } else {
      console.warn(`vo: generating a STAND-IN take with ${script.standIn.name}. It is a scratch track, not the final voice.`);
      got = await requestTake(script.standIn, key);
    }
    standIn = true;
  }
  if (!files) {
    if (got.refused) fail(`ElevenLabs refused the request: ${got.refused}`);
    files = got.files;
  }
}
const { hash, mp3, meta } = files;

/** One take from the API, written to the cache. `refused` instead when the
 * plan may not use this voice. */
async function requestTake(voice, key) {
  const url = `https://api.elevenlabs.io/v1/text-to-speech/${voice.id}/with-timestamps`
    + `?output_format=${script.outputFormat}`;
  console.log(`vo: requesting a take (${spoken.length} characters, ${script.model}, voice ${voice.id})`);
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'xi-api-key': key, 'content-type': 'application/json', accept: 'application/json' },
    body: JSON.stringify(request),
  });
  const body = await res.text();
  if (res.status === 402) {
    let why = 'payment required';
    try { why = JSON.parse(body).detail?.message ?? why; } catch { /* keep the default */ }
    return { refused: why };
  }
  if (!res.ok) fail(`ElevenLabs answered ${res.status}: ${body.slice(0, 600)}`);
  const json = JSON.parse(body);
  if (!json.audio_base64 || !json.alignment) fail('ElevenLabs returned no audio or no alignment for this model.');
  const out = cacheFiles(script, request, voice);
  writeFileSync(out.mp3, Buffer.from(json.audio_base64, 'base64'));
  writeFileSync(out.meta, JSON.stringify({
    voice, model: script.model, output_format: script.outputFormat,
    text: spoken, created: new Date().toISOString(),
    alignment: json.alignment, normalized_alignment: json.normalized_alignment ?? null,
  }, null, 1));
  console.log(`vo: cached the take as vo/cache/${out.hash}.mp3`);
  return { files: out };
}

// ── The take's own timing.
const take = JSON.parse(readFileSync(meta, 'utf8'));
const al = take.alignment;
const chars = al.characters.map((c, i) => ({
  c, start: al.character_start_times_seconds[i], end: al.character_end_times_seconds[i],
}));
const index = locate(chars.map((c) => c.c), spoken);
for (const w of words) {
  const mine = [];
  for (let i = w.from; i < w.to; i++) if (index[i] !== -1) mine.push(chars[index[i]]);
  if (!mine.length) fail(`The alignment has no characters for "${w.said}".`);
  w.chars = mine;
  w.start = mine[0].start;
  w.end = mine[mine.length - 1].end;
}

const wavIn = join(paths.work, 'vo-take.wav');
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', mp3, '-ac', '1', '-ar', String(RATE), '-c:a', 'pcm_s16le', wavIn]);
const takeAudio = readWav(wavIn).channels[0];
const takeSeconds = takeAudio.length / RATE;

const lines = script.lines.map((line) => {
  const mine = words.filter((w) => w.line === line.id);
  return { id: line.id, at: line.at, start: mine[0].start, end: mine[mine.length - 1].end, words: mine };
});
// Where a line really stops is where the recording goes quiet: an alignment's
// last character can run on through the pause after it.
const quiet = silences(takeAudio, RATE, { min: 0.08 });
for (const line of lines) {
  const last = line.words[line.words.length - 1];
  const pause = quiet.find(([from, to]) => from > last.start + 0.05 && from < line.end && to > line.end - 0.02);
  if (pause) {
    line.end = pause[0] + 0.03;
    last.end = Math.min(last.end, line.end);
    last.chars = last.chars.map((c) => ({ ...c, start: Math.min(c.start, line.end), end: Math.min(c.end, line.end) }));
  }
}

if (args.has('--natural')) {
  console.log(`take: ${takeSeconds.toFixed(2)} s`);
  for (const l of lines) {
    console.log(`  ${l.id.padEnd(9)} ${l.start.toFixed(2)} → ${l.end.toFixed(2)}  (${(l.end - l.start).toFixed(2)} s)  `
      + l.words.map((w) => `${w.text}@${w.start.toFixed(2)}`).join(' '));
  }
  process.exit(0);
}

// ── Cut the take between its lines and lay each line where the video wants it.
// A cut sits in the pause between two lines; each piece keeps up to PAD of the
// silence around it (its breath and its tail) and gets a short fade.
const PAD_BEFORE = 0.06;
const PAD_AFTER = 0.22;
const FADE = 0.012;
const out = new Float32Array(VIDEO_SECONDS * RATE);
const placed = [];
lines.forEach((line, i) => {
  const prevEnd = i ? lines[i - 1].end : 0;
  const nextStart = i < lines.length - 1 ? lines[i + 1].start : takeSeconds;
  const from = Math.max(line.start - PAD_BEFORE, (prevEnd + line.start) / 2, 0);
  let to = Math.min(line.end + PAD_AFTER, (line.end + nextStart) / 2 + 0.04, takeSeconds);
  const shift = line.at - line.start;
  // Never run into the next line or past the end of the video.
  const limit = i < lines.length - 1 ? lines[i + 1].at - PAD_BEFORE : VIDEO_SECONDS - 0.02;
  if (line.end + shift > limit) {
    fail(`Line "${line.id}" ends at ${(line.end + shift).toFixed(2)} s, after ${limit.toFixed(2)} s: move its "at" or the next line's.`);
  }
  to = Math.min(to, limit - shift);
  const a = Math.round(from * RATE);
  const b = Math.round(to * RATE);
  const fade = Math.round(FADE * RATE);
  const dst = Math.round((from + shift) * RATE);
  for (let n = 0; n < b - a; n++) {
    const gain = Math.min(1, n / fade, (b - a - 1 - n) / fade);
    if (dst + n >= 0 && dst + n < out.length) out[dst + n] += takeAudio[a + n] * gain;
  }
  placed.push({ id: line.id, shift, start: line.start + shift, end: line.end + shift });
});
writeWav(join(paths.audio, 'vo.wav'), [out], RATE);

// ── What the video reads: words and characters on its own clock, and how loud
// the voice is in every frame (the mouth opens with it).
const shiftOf = Object.fromEntries(placed.map((p) => [p.id, p.shift]));
const r3 = (x) => Math.round(x * 1000) / 1000;
const envelope = [];
const win = Math.round(RATE / FPS);
let peak = 0;
for (let f = 0; f < VIDEO_SECONDS * FPS * 2; f++) {      // two samples a frame
  const a = Math.round((f / 2) * win);
  let sum = 0;
  for (let n = a; n < a + win && n < out.length; n++) sum += out[n] * out[n];
  const rms = Math.sqrt(sum / win);
  envelope.push(rms);
  peak = Math.max(peak, rms);
}
const data = {
  fps: FPS,
  seconds: VIDEO_SECONDS,
  // nonCommercial: made on a free plan — a draft, not a take an ad may run with.
  take: { hash, model: take.model, voice: take.voice, wanted: script.voice, standIn, nonCommercial: standIn || take.non_commercial === true, source: take.source ?? 'ElevenLabs API (with timestamps)', text: spoken },
  lines: placed.map((p) => ({ id: p.id, start: r3(p.start), end: r3(p.end) })),
  words: words.map((w) => ({
    line: w.line, text: w.text, said: w.said,
    start: r3(w.start + shiftOf[w.line]), end: r3(w.end + shiftOf[w.line]),
    chars: w.chars.map((c) => [c.c, r3(c.start + shiftOf[w.line]), r3(c.end + shiftOf[w.line])]),
  })),
  // Loudness, 60 values a second, 0..1 against the take's loudest moment.
  loudness: envelope.map((v) => Math.round(Math.min(1, v / (peak || 1)) * 1000) / 1000),
};
writeFileSync(join(paths.data, 'vo.json'), JSON.stringify(data));
console.log('vo: wrote public/audio/vo.wav and src/data/vo.json');
for (const p of placed) console.log(`  ${p.id.padEnd(9)} ${p.start.toFixed(2)} → ${p.end.toFixed(2)}`);

/** Where each character of `text` is in the alignment's character list (-1
 * when the API dropped or changed it). The API returns the input's own
 * characters, so this is usually the identity. */
function locate(got, text) {
  const map = new Array(text.length).fill(-1);
  let j = 0;
  for (let i = 0; i < text.length; i++) {
    for (let k = j; k < Math.min(got.length, j + 6); k++) {
      if (got[k] === text[i]) { map[i] = k; j = k + 1; break; }
    }
  }
  return map;
}

function fail(message) {
  console.error(`vo: ${message}`);
  process.exit(1);
}
