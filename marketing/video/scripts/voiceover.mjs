// Voiceover for the Script Checker promo: one normalized WAV per script line
// in public/audio/ plus timing.json (durations, origin of each line).
//
// Sources, in order:
//   1. assets/voiceover.mp3 — one recording of the whole script. Split into
//      the 7 lines at the 6 longest pauses ffmpeg's silencedetect finds.
//   2. assets/vo/lineN.mp3 — one clip per line (any lines already present
//      are kept as they are).
//   3. ElevenLabs API — for lines still missing, with ELEVENLABS_API_KEY from
//      .env.local (never printed). Voice Noah, model eleven_v4, falling back to
//      eleven_multilingual_v2 if the model is refused.
//   4. Silence of an estimated length, so the video still renders; the
//      report names such lines so they can be replaced.
//
// Every line is loudness-normalized to -14 LUFS (two-pass ffmpeg loudnorm).

import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync, copyFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SCRIPT, TTS_TEXT, SHOWREEL_SCRIPT, SHOWREEL_TTS, VOICE_ID } from '../src/script.mjs';
import { GAP } from '../src/timeline.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const assets = join(root, 'assets');
// `--set showreel` builds the 15-second cut's audio from assets/vo/showreel
// into public/audio/showreel; the default is the main 30–35 s video.
const SET = process.argv.includes('--set') ? process.argv[process.argv.indexOf('--set') + 1] : 'main';
const showreel = SET === 'showreel';
const vo = join(assets, 'vo', ...(showreel ? ['showreel'] : []));
const out = join(root, 'public', 'audio', ...(showreel ? ['showreel'] : []));
const audioPrefix = showreel ? 'audio/showreel' : 'audio';
const LINES = showreel ? SHOWREEL_SCRIPT : SCRIPT;
const TTS = showreel ? SHOWREEL_TTS : TTS_TEXT;
mkdirSync(vo, { recursive: true });
mkdirSync(out, { recursive: true });

const includeScene6 = !process.argv.includes('--no-scene-6');
// `--fresh` ignores the per-line clips already in assets/vo and generates
// every line again through the API (the one recording, voiceover.mp3, still wins).
const fresh = process.argv.includes('--fresh');
const lines = LINES.filter((l) => showreel || includeScene6 || l.id !== 6);

function ffmpeg(args) {
  const r = spawnSync('ffmpeg', ['-hide_banner', '-nostdin', '-y', ...args], { encoding: 'utf8' });
  if (r.status !== 0) throw new Error(`ffmpeg failed: ${args.join(' ')}\n${r.stderr}`);
  return r.stderr;
}

function duration(file) {
  const r = execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', file], { encoding: 'utf8' });
  return parseFloat(r.trim());
}

/** Two-pass loudnorm to -14 LUFS, -1.5 dBTP, LRA 11; mono 48 kHz WAV. */
function normalize(src, dst, tempo = 1) {
  const pre = tempo > 1.001 ? `atempo=${tempo.toFixed(4)},` : '';
  const first = ffmpeg(['-i', src, '-af', `${pre}loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json`, '-f', 'null', '-']);
  const json = first.slice(first.lastIndexOf('{'));
  const m = JSON.parse(json);
  ffmpeg([
    '-i', src,
    '-af', `${pre}loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=${m.input_i}:measured_TP=${m.input_tp}:measured_LRA=${m.input_lra}:measured_thresh=${m.input_thresh}:offset=${m.target_offset}:linear=true`,
    '-ar', '48000', '-ac', '1', dst,
  ]);
}

/** Soft, royalty-free-by-construction sound effects synthesized with ffmpeg:
 * a filtered noise whoosh for the cuts and a short click for the Check button. */
function makeSfx() {
  const dir = join(root, 'public', 'sfx');
  mkdirSync(dir, { recursive: true });
  ffmpeg(['-f', 'lavfi', '-i', 'anoisesrc=color=pink:amplitude=0.6:duration=0.42:seed=7',
    '-af', 'bandpass=f=900:width_type=o:w=1.4,afade=t=in:st=0:d=0.12:curve=qsin,afade=t=out:st=0.14:d=0.28:curve=qsin,volume=0.7', '-ar', '48000', join(dir, 'whoosh.wav')]);
  ffmpeg(['-f', 'lavfi', '-i', 'anoisesrc=color=white:amplitude=0.5:duration=0.06:seed=3', '-f', 'lavfi', '-i', 'sine=frequency=1400:duration=0.06',
    '-filter_complex', '[0]highpass=f=2500,afade=t=out:st=0.005:d=0.05[n];[1]afade=t=out:st=0:d=0.04,volume=0.5[s];[n][s]amix=inputs=2:normalize=0,volume=0.9', '-ar', '48000', join(dir, 'click.wav')]);
}

/** Trim leading/trailing silence so each scene starts on the first word. */
function trimSilence(src, dst) {
  ffmpeg([
    '-i', src,
    // Leading silence off, pauses inside the line longer than 0.3 s shortened
    // to 0.18 s, trailing silence off (keeping 0.04 s; the scene gap is the breath).
    '-af', 'silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05'
      + ':stop_periods=-1:stop_duration=0.3:stop_threshold=-42dB:stop_silence=0.18'
      + ',areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04,areverse',
    dst,
  ]);
}

/** The whole video should land in 30–35 s. When the spoken lines run long,
 * every line is sped up by the same small factor (never more than 1.12×). */
const TARGET_SECONDS = showreel ? 14.6 : 33.8;
const MAX_TEMPO = 1.2;

/** Split one recording into N lines at the N-1 longest pauses. */
function splitRecording(file, n) {
  const log = ffmpeg(['-i', file, '-af', 'silencedetect=noise=-35dB:d=0.25', '-f', 'null', '-']);
  const pauses = [];
  const re = /silence_end: ([\d.]+) \| silence_duration: ([\d.]+)/g;
  let m;
  while ((m = re.exec(log))) {
    const end = parseFloat(m[1]);
    const d = parseFloat(m[2]);
    pauses.push({ start: end - d, end, d });
  }
  const total = duration(file);
  // Ignore silence at the very start/end of the file; they are not pauses.
  const inner = pauses.filter((p) => p.start > 0.2 && p.end < total - 0.2);
  if (inner.length < n - 1) {
    throw new Error(`voiceover.mp3: found ${inner.length} pauses, need ${n - 1} to split ${n} lines. Check the recording or lower the threshold.`);
  }
  const cuts = inner.sort((a, b) => b.d - a.d).slice(0, n - 1).sort((a, b) => a.start - b.start);
  const bounds = [0, ...cuts.map((c) => (c.start + c.end) / 2), total];
  const files = [];
  for (let i = 0; i < n; i++) {
    const dst = join(vo, `split${i + 1}.wav`);
    ffmpeg(['-i', file, '-ss', String(bounds[i]), '-to', String(bounds[i + 1]), dst]);
    files.push(dst);
  }
  return files;
}

function readEnvLocal() {
  const p = join(root, '.env.local');
  if (!existsSync(p)) return {};
  const env = {};
  for (const line of readFileSync(p, 'utf8').split('\n')) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$/);
    if (m) env[m[1]] = m[2].replace(/^["']|["']$/g, '');
  }
  return env;
}

async function elevenLabs(text, key, dst) {
  for (const model of ['eleven_v4', 'eleven_multilingual_v2']) {
    const r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${VOICE_ID}?output_format=mp3_44100_128`, {
      method: 'POST',
      headers: { 'xi-api-key': key, 'Content-Type': 'application/json', Accept: 'audio/mpeg' },
      body: JSON.stringify({ text, model_id: model }),
    });
    if (r.ok) {
      writeFileSync(dst, Buffer.from(await r.arrayBuffer()));
      return model;
    }
    const body = await r.text().catch(() => '');
    // A refused model: try the next. Anything else is an error worth seeing
    // (without the key, which is never in the response).
    if (r.status === 400 || r.status === 422) { console.warn(`  ${model} refused (${r.status}); trying the next model`); continue; }
    throw new Error(`ElevenLabs ${r.status}: ${body.slice(0, 300)}`);
  }
  throw new Error('ElevenLabs refused both models');
}

/** Rough length of a line spoken by a narrator: ~15 characters a second. */
const estimate = (text) => Math.max(1.5, text.length / 15 + 0.4);

async function main() {
  const timing = { source: null, lines: [] };
  const whole = join(assets, 'voiceover.mp3');
  let sources = {};
  if (existsSync(whole)) {
    timing.source = 'assets/voiceover.mp3 split at the 6 longest pauses';
    const parts = splitRecording(whole, lines.length);
    lines.forEach((l, i) => { sources[l.id] = { file: parts[i], origin: 'voiceover.mp3' }; });
  } else {
    const env = readEnvLocal();
    // The key from .env.local, or from the environment. When the network
    // proxy injects the real key (a saved network secret), any placeholder
    // value works here: the proxy overwrites the header.
    const key = env.ELEVENLABS_API_KEY || process.env.ELEVENLABS_API_KEY;
    for (const l of lines) {
      const clip = join(vo, `line${l.id}.mp3`);
      if (existsSync(clip) && !fresh) { sources[l.id] = { file: clip, origin: 'assets/vo clip' }; continue; }
      if (key) {
        console.log(`generating line ${l.id} with ElevenLabs…`);
        try {
          const model = await elevenLabs(TTS[l.id], key, clip);
          sources[l.id] = { file: clip, origin: `ElevenLabs API (${model})` };
          await new Promise((r) => setTimeout(r, 600)); // the API's concurrency limit
          continue;
        } catch (e) {
          console.warn(`  line ${l.id}: ${e.message}`);
        }
      }
      // A clip from an earlier run beats silence when a fresh API take failed.
      if (existsSync(clip)) { sources[l.id] = { file: clip, origin: 'assets/vo clip' }; continue; }
      sources[l.id] = { file: null, origin: 'MISSING — silence placeholder' };
    }
    timing.source = key ? 'per-line clips, missing ones from the ElevenLabs API' : 'per-line clips in assets/vo (no API key)';
  }

  // Pass 1: trim, then decide one tempo for every line from the total.
  const trimmed = {};
  for (const l of lines) {
    if (!sources[l.id].file) continue;
    trimmed[l.id] = join(vo, `trim${l.id}.wav`);
    trimSilence(sources[l.id].file, trimmed[l.id]);
  }
  const spoken = lines.reduce((a, l) => a + (trimmed[l.id] ? duration(trimmed[l.id]) : estimate(l.text)), 0);
  const budget = TARGET_SECONDS - lines.length * GAP;
  const tempo = Math.min(MAX_TEMPO, Math.max(1, spoken / budget));
  timing.tempo = +tempo.toFixed(4);
  if (tempo > 1.001) console.log(`lines run ${spoken.toFixed(1)} s; speeding every line up ${tempo.toFixed(3)}× to fit ${TARGET_SECONDS} s`);

  for (const l of lines) {
    const s = sources[l.id];
    const dst = join(out, `line${l.id}.wav`);
    if (s.file) normalize(trimmed[l.id], dst, tempo);
    else ffmpeg(['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=mono', '-t', String(estimate(l.text) / tempo), dst]);
    timing.lines.push({ id: l.id, text: l.text, file: `${audioPrefix}/line${l.id}.wav`, seconds: +duration(dst).toFixed(3), origin: s.origin });
  }
  makeSfx();
  writeFileSync(join(out, 'timing.json'), JSON.stringify(timing, null, 2));
  console.log(JSON.stringify(timing, null, 2));
  const missing = timing.lines.filter((l) => l.origin.startsWith('MISSING'));
  if (missing.length) console.warn(`\n${missing.length} line(s) have no audio yet: ${missing.map((l) => l.id).join(', ')}. Add assets/voiceover.mp3 or assets/vo/lineN.mp3, or ELEVENLABS_API_KEY in .env.local, then rerun.`);
}

main().catch((e) => { console.error(e); process.exit(1); });
