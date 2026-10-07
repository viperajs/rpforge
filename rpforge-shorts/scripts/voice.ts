// Generates the voiceover in src/config.ts (VOICE) with Kokoro-82M, an
// Apache-2.0 text-to-speech model, on the CPU.
//
//   npm run voice                   both versions
//   npm run voice -- VersionB       one version
//   npm run voice -- --keep-audio   keep the WAVs already in public/voice/
//                                   (e.g. your own recordings, same names)
//                                   and only re-measure them
//   npm run voice -- --say "A line." ["Another."]
//                                   audition lines: writes .cache/kokoro/say-N.wav
//
// Writes public/voice/<Version>/<nn>.wav and public/voice/manifest.json, which
// the compositions read. The model (92 MB) and the voice (0.5 MB) download once
// from Hugging Face into .cache/kokoro/.

import {createHash} from 'node:crypto';
import {existsSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import path from 'node:path';
import * as ort from 'onnxruntime-node';
import {phonemize} from 'phonemizer';
import {VOICE} from '../src/config';
import {VIDEO} from '../src/theme';
import {DURATIONS, type VersionId} from '../src/timeline';

const ROOT = process.cwd();
const CACHE = path.join(ROOT, '.cache', 'kokoro');
const OUT = path.join(ROOT, 'public', 'voice');

const HF = 'https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main';
const MODEL = {file: 'model_quantized.onnx', url: `${HF}/onnx/model_quantized.onnx`};
/** The model the committed voice files were made with (Kokoro-82M v1.0, q8). */
const MODEL_SHA256 = 'fbae9257e1e05ffc727e951ef9b9c98418e6d79f1c9b6b13bd59f5c9028a1478';

const SAMPLE_RATE = 24000;
/** Silence kept between a line's end and the next line's start. */
const GAP_SECONDS = 0.08;
/** Speech level (RMS of the voiced samples), calibrated so a version's whole
 *  narration measures about -16.5 LUFS on its own (VOICE.volume then puts the
 *  video near -14 LUFS: platforms turn loud videos down, never quiet ones up).
 *  Peaks above the ceiling go through a limiter. */
const TARGET_RMS = 0.22;
const PEAK_CEILING = 0.84; // -1.5 dBFS, headroom for the AAC encode

// Kokoro v1.0's phoneme vocabulary (hexgrad/Kokoro-82M config.json). Symbols
// outside it are dropped; id 0 pads both ends.
const VOCAB: Record<string, number> = {
  ';': 1, ':': 2, ',': 3, '.': 4, '!': 5, '?': 6, '—': 9, '…': 10, '"': 11, '(': 12, ')': 13, '“': 14,
  '”': 15, ' ': 16, '\u0303': 17, 'ʣ': 18, 'ʥ': 19, 'ʦ': 20, 'ʨ': 21, 'ᵝ': 22, 'ꭧ': 23, A: 24, I: 25,
  O: 31, Q: 33, S: 35, T: 36, W: 39, Y: 41, 'ᵊ': 42, a: 43, b: 44, c: 45, d: 46, e: 47, f: 48, h: 50,
  i: 51, j: 52, k: 53, l: 54, m: 55, n: 56, o: 57, p: 58, q: 59, r: 60, s: 61, t: 62, u: 63, v: 64,
  w: 65, x: 66, y: 67, z: 68, 'ɑ': 69, 'ɐ': 70, 'ɒ': 71, 'æ': 72, 'β': 75, 'ɔ': 76, 'ɕ': 77, 'ç': 78,
  'ɖ': 80, 'ð': 81, 'ʤ': 82, 'ə': 83, 'ɚ': 85, 'ɛ': 86, 'ɜ': 87, 'ɟ': 90, 'ɡ': 92, 'ɥ': 99, 'ɨ': 101,
  'ɪ': 102, 'ʝ': 103, 'ɯ': 110, 'ɰ': 111, 'ŋ': 112, 'ɳ': 113, 'ɲ': 114, 'ɴ': 115, 'ø': 116, 'ɸ': 118,
  'θ': 119, 'œ': 120, 'ɹ': 123, 'ɾ': 125, 'ɻ': 126, 'ʁ': 128, 'ɽ': 129, 'ʂ': 130, 'ʃ': 131, 'ʈ': 132,
  'ʧ': 133, 'ʊ': 135, 'ʋ': 136, 'ʌ': 138, 'ɣ': 139, 'ɤ': 140, 'χ': 142, 'ʎ': 143, 'ʒ': 147, 'ʔ': 148,
  'ˈ': 156, 'ˌ': 157, 'ː': 158, 'ʰ': 162, 'ʲ': 164, '↓': 169, '→': 171, '↗': 172, '↘': 173, 'ᵻ': 177,
};

type Clip = {file: string; at: number; duration: number; text: string; speed: number | null};
/** `voice` is "recorded" when the WAVs are someone's own recordings. */
type Manifest = Partial<Record<VersionId, {voice: string; speed: number; model: string; clips: Clip[]}>>;

// ─── Text → phonemes → token ids (as kokoro-js does it) ─────────────────────

const PUNCTUATION = ';:,.!?¡¿—…"«»“”(){}[]';
const PUNCTUATION_RUN = new RegExp(`(\\s*[${PUNCTUATION.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}]+\\s*)+`, 'g');

async function toPhonemes(text: string, language: 'en-us' | 'en'): Promise<string> {
  const clean = text.replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/\s+/g, ' ').trim();
  // espeak drops punctuation, but Kokoro reads it as pauses and intonation:
  // phonemize the words between punctuation runs and keep the runs as they are.
  let out = '';
  let last = 0;
  for (const m of clean.matchAll(PUNCTUATION_RUN)) {
    const at = m.index ?? 0;
    if (at > last) out += (await phonemize(clean.slice(last, at), language)).join(' ');
    out += m[0];
    last = at + m[0].length;
  }
  if (last < clean.length) out += (await phonemize(clean.slice(last), language)).join(' ');
  // espeak's symbols → the ones Kokoro was trained on.
  out = out
    .replace(/ʲ/g, 'j')
    .replace(/r/g, 'ɹ')
    .replace(/x/g, 'k')
    .replace(/ɬ/g, 'l')
    .replace(/(?<=[a-zɹː])(?=hˈʌndɹɪd)/g, ' ')
    .replace(/ z(?=[;:,.!?¡¿—…"«»“” ]|$)/g, 'z');
  if (language === 'en-us') out = out.replace(/(?<=nˈaɪn)ti(?!ː)/g, 'di');
  return out.trim();
}

const toIds = (phonemes: string) => [0, ...[...phonemes].flatMap((p) => (p in VOCAB ? [VOCAB[p]] : [])), 0];

// ─── Model, voice, synthesis ─────────────────────────────────────────────────

async function cached(file: string, url: string): Promise<Buffer> {
  const target = path.join(CACHE, file);
  if (existsSync(target)) return readFileSync(target);
  console.log(`Downloading ${url} …`);
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Download failed (${res.status} ${res.statusText}): ${url}`);
  const data = Buffer.from(await res.arrayBuffer());
  mkdirSync(path.dirname(target), {recursive: true});
  writeFileSync(target, data);
  return data;
}

async function loadModel() {
  const data = await cached(MODEL.file, MODEL.url);
  const sha = createHash('sha256').update(data).digest('hex');
  if (sha !== MODEL_SHA256) {
    console.warn(`Note: this model (sha256 ${sha.slice(0, 12)}…) is not the one the committed voice files were made with (${MODEL_SHA256.slice(0, 12)}…); new lines may sound slightly different.`);
  }
  return ort.InferenceSession.create(path.join(CACHE, MODEL.file));
}

async function loadVoice(voice: string): Promise<Float32Array> {
  if (!/^[a-z]{2}_[a-z]+$/.test(voice)) throw new Error(`Not a Kokoro voice id: "${voice}"`);
  const data = await cached(`voices/${voice}.bin`, `${HF}/voices/${voice}.bin`);
  // 510 style vectors of 256 floats, one per input length.
  return new Float32Array(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength));
}

async function synthesize(
  session: ort.InferenceSession,
  voiceData: Float32Array,
  language: 'en-us' | 'en',
  text: string,
  speed: number,
): Promise<Float32Array> {
  const ids = toIds(await toPhonemes(text, language));
  if (ids.length > 512) throw new Error(`Line too long for one pass, split it: "${text}"`);
  const row = Math.min(Math.max(ids.length - 2, 0), 509) * 256;
  const result = await session.run({
    input_ids: new ort.Tensor('int64', BigInt64Array.from(ids.map(BigInt)), [1, ids.length]),
    style: new ort.Tensor('float32', voiceData.slice(row, row + 256), [1, 256]),
    speed: new ort.Tensor('float32', Float32Array.from([speed]), [1]),
  });
  return finish(result.waveform.data as Float32Array);
}

/** Trims the silence around the speech, levels it and fades the edges. */
function finish(pcm: Float32Array): Float32Array {
  const threshold = 0.006; // about -44 dBFS
  let start = 0;
  let end = pcm.length - 1;
  while (start < end && Math.abs(pcm[start]) < threshold) start++;
  while (end > start && Math.abs(pcm[end]) < threshold) end--;
  const pad = Math.round(0.03 * SAMPLE_RATE);
  const out = pcm.slice(Math.max(0, start - pad), Math.min(pcm.length, end + pad + 1));

  let sum = 0;
  let voiced = 0;
  for (const v of out) {
    if (Math.abs(v) > 0.02) {
      sum += v * v;
      voiced++;
    }
  }
  const gain = TARGET_RMS / Math.max(1e-4, Math.sqrt(sum / Math.max(1, voiced)));

  const fade = Math.round(0.006 * SAMPLE_RATE);
  for (let i = 0; i < out.length; i++) out[i] *= gain * Math.min(1, i / fade, (out.length - 1 - i) / fade);
  return limit(out, PEAK_CEILING);
}

/**
 * Look-ahead peak limiter: the gain starts dipping 5 ms before a peak, so it
 * is exactly at the ceiling when the peak arrives, then recovers over ~80 ms.
 */
function limit(x: Float32Array, ceiling: number): Float32Array {
  const n = x.length;
  const look = Math.round(0.005 * SAMPLE_RATE);
  const release = 1 - Math.exp(-1 / (0.08 * SAMPLE_RATE));
  // The gain each sample needs, held over the look-ahead window.
  const need = new Float32Array(n);
  for (let i = 0; i < n; i++) need[i] = Math.min(1, ceiling / Math.max(1e-9, Math.abs(x[i])));
  const held = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    let m = 1;
    for (let j = i; j < Math.min(n, i + look); j++) m = Math.min(m, need[j]);
    held[i] = m;
  }
  // Drop at once, recover slowly…
  let g = 1;
  for (let i = 0; i < n; i++) {
    g = held[i] < g ? held[i] : g + (held[i] - g) * release;
    held[i] = g;
  }
  // …and average over the look-ahead (gain 1 before the start), which turns
  // the drop into a 5 ms ramp that bottoms out on the peak: every value in the
  // window ending at a peak already holds that peak's gain.
  const out = new Float32Array(n);
  let acc = 0;
  for (let i = 0; i < n; i++) {
    acc += held[i] - (i >= look ? held[i - look] : 0);
    out[i] = x[i] * ((acc + Math.max(0, look - 1 - i)) / look);
  }
  return out;
}

// ─── WAV ─────────────────────────────────────────────────────────────────────

function wav(pcm: Float32Array): Buffer {
  const data = Buffer.alloc(pcm.length * 2);
  pcm.forEach((v, i) => data.writeInt16LE(Math.round(Math.max(-1, Math.min(1, v)) * 32767), i * 2));
  const header = Buffer.alloc(44);
  header.write('RIFF', 0);
  header.writeUInt32LE(36 + data.length, 4);
  header.write('WAVEfmt ', 8);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20); // PCM
  header.writeUInt16LE(1, 22); // mono
  header.writeUInt32LE(SAMPLE_RATE, 24);
  header.writeUInt32LE(SAMPLE_RATE * 2, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write('data', 36);
  header.writeUInt32LE(data.length, 40);
  return Buffer.concat([header, data]);
}

/** Duration of a PCM WAV file, from its header. */
function wavSeconds(file: string): number {
  const b = readFileSync(file);
  if (b.toString('ascii', 0, 4) !== 'RIFF' || b.toString('ascii', 8, 12) !== 'WAVE') throw new Error(`Not a WAV file: ${file}`);
  let byteRate = 0;
  for (let p = 12; p + 8 <= b.length; ) {
    const id = b.toString('ascii', p, p + 4);
    const size = b.readUInt32LE(p + 4);
    if (id === 'fmt ') byteRate = b.readUInt32LE(p + 16);
    if (id === 'data') return size / byteRate;
    p += 8 + size + (size % 2);
  }
  throw new Error(`No audio data in ${file}`);
}

// ─── Main ────────────────────────────────────────────────────────────────────

const round = (s: number) => Math.round(s * 1000) / 1000;

async function main() {
  if (!existsSync(path.join(ROOT, 'src', 'config.ts'))) throw new Error('Run this from rpforge-shorts/ (npm run voice).');
  const args = process.argv.slice(2);

  // Audition lines without touching the videos: --say "line" ["line" …]
  if (args[0] === '--say') {
    const session = await loadModel();
    const voiceData = await loadVoice(VOICE.voice);
    const language = VOICE.voice.startsWith('b') ? 'en' : 'en-us';
    for (const [i, text] of args.slice(1).entries()) {
      const file = path.join(CACHE, `say-${i + 1}.wav`);
      const pcm = await synthesize(session, voiceData, language, text, 1);
      writeFileSync(file, wav(pcm));
      console.log(`${path.relative(ROOT, file)}  ${(pcm.length / SAMPLE_RATE).toFixed(2)}s  ${await toPhonemes(text, language)}`);
    }
    return;
  }

  const keepAudio = args.includes('--keep-audio');
  const versions = (['VersionA', 'VersionB'] as const).filter((v) => !args.some((a) => !a.startsWith('--')) || args.includes(v));

  const manifestPath = path.join(OUT, 'manifest.json');
  const manifest: Manifest = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8')) : {};

  const session = keepAudio ? null : await loadModel();
  const voiceData = keepAudio ? null : await loadVoice(VOICE.voice);
  const language = VOICE.voice.startsWith('b') ? 'en' : 'en-us';
  let problems = 0;

  for (const version of versions) {
    const cfg = VOICE[version];
    const lines = [...cfg.lines].sort((a, b) => a.at - b.at);
    const videoEnd = DURATIONS[version] / VIDEO.fps;
    mkdirSync(path.join(OUT, version), {recursive: true});
    const clips: Clip[] = [];
    const voice = keepAudio ? 'recorded' : VOICE.voice;
    console.log(`\n${version} (${videoEnd}s, voice: ${voice})`);

    for (const [i, line] of lines.entries()) {
      const file = `voice/${version}/${String(i + 1).padStart(2, '0')}.wav`;
      const slot = (i + 1 < lines.length ? lines[i + 1].at - GAP_SECONDS : videoEnd - 0.15) - line.at;
      let speed: number | null = null;
      let seconds: number;

      if (keepAudio) {
        seconds = wavSeconds(path.join(ROOT, 'public', file));
      } else {
        // Natural pace first; if the line would run into the next one, speed
        // it up in small steps, never past VOICE.maxSpeed.
        speed = cfg.speed;
        let pcm = await synthesize(session!, voiceData!, language, line.text, speed);
        while (pcm.length / SAMPLE_RATE > slot && speed < VOICE.maxSpeed) {
          speed = Math.min(VOICE.maxSpeed, round(speed + 0.05));
          pcm = await synthesize(session!, voiceData!, language, line.text, speed);
        }
        writeFileSync(path.join(ROOT, 'public', file), wav(pcm));
        seconds = pcm.length / SAMPLE_RATE;
      }

      const fits = seconds <= slot + 1e-6;
      if (!fits) problems++;
      clips.push({file, at: line.at, duration: round(seconds), text: line.text, speed});
      console.log(
        `  ${line.at.toFixed(2).padStart(6)}s  ${seconds.toFixed(2)}s of ${slot.toFixed(2)}s` +
          `${speed && speed !== cfg.speed ? `  (sped up to ${speed}×)` : ''}${fits ? '' : '  ✗ TOO LONG — shorten it or move the next line'}  ${line.text}`,
      );
    }
    manifest[version] = {voice, speed: cfg.speed, model: keepAudio ? 'none' : 'onnx-community/Kokoro-82M-v1.0-ONNX (q8)', clips};
  }

  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
  console.log(`\nWrote ${path.relative(ROOT, manifestPath)}.`);
  if (problems) {
    console.error(`${problems} line(s) don't fit before the next one starts; they will overlap.`);
    process.exitCode = 1;
  }
}

main().catch((err) => {
  console.error(err instanceof Error ? err.message : err);
  process.exit(1);
});
