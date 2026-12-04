// The voice: one take of the film's lines read by an ElevenLabs voice, with the
// second every word is spoken on. Run by hand — it spends credits. The build
// never calls out: it reads the take this left in assets/unaware-hook-01/voice/.
//
//   ELEVENLABS_API_KEY=… node unaware-hook-01/voice.mjs          a new take
//   node unaware-hook-01/voice.mjs --plan                        the frame each word lands on, no call
//   node unaware-hook-01/voice.mjs --measure                     trim the kept take's word ends again, no call
//
// Sends   the caption lines and the end card's address (edit.mjs voiceScript()),
//         spelled the way they are said — nothing else
// Writes  assets/unaware-hook-01/voice/take.mp3    the take
//         assets/unaware-hook-01/voice/take.json   voice, model, settings, the words and their times
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { FPS, VOICE, timeline, voiceScript } from './edit.mjs';
import { loadTake, takeAudio, takeReport, voiceDir } from './lib/take.mjs';

/** The service reports a word as lasting until the next one starts. Where the
 * word is followed by a pause, bring its end back to where its sound stops
 * (10 ms steps, 38 dB under the take's loudest), so a sentence is cut where
 * it ends and not after the silence behind it. */
function trimEnds(words) {
  const sr = 16000;
  const r = spawnSync('ffmpeg', ['-v', 'error', '-i', takeAudio, '-ac', '1', '-ar', String(sr), '-f', 's16le', '-'], { maxBuffer: 1 << 26 });
  if (r.status !== 0) throw new Error(`voice: ffmpeg could not read ${takeAudio}`);
  const pcm = new Int16Array(r.stdout.buffer, r.stdout.byteOffset, r.stdout.length >> 1);
  const hop = sr / 100;
  const env = [];
  for (let i = 0; i + hop <= pcm.length; i += hop) {
    let q = 0;
    for (let n = i; n < i + hop; n++) q += pcm[n] * pcm[n];
    env.push(Math.sqrt(q / hop));
  }
  const floor = Math.max(...env) * 10 ** (-38 / 20);
  return words.map((w, i) => {
    const limit = Math.min(env.length, Math.round((words[i + 1]?.start ?? env.length / 100) * 100));
    let last = Math.round(w.start * 100);
    for (let k = last; k < limit; k++) if (env[k] > floor) last = k;
    return { ...w, end: +Math.min(w.end, (last + 1) / 100 + 0.02).toFixed(3) };
  });
}
function write(take) {
  writeFileSync(takeReport, `${JSON.stringify(take, null, 2)}\n`);
  console.log(`voice: ${takeReport} — ${take.voiceName}, ${take.seconds} s, ${take.text.length} characters`);
  for (const w of take.words) console.log(`  ${w.start.toFixed(2)}–${w.end.toFixed(2)}  ${w.word}${w.say !== w.word ? `  (said "${w.say}")` : ''}`);
}

if (process.argv.includes('--measure')) {
  const take = loadTake();
  if (!take) { console.error('voice: there is no take yet'); process.exit(1); }
  write({ ...take, words: trimEnds(take.words) });
  process.exit(0);
}

if (process.argv.includes('--plan')) {
  const take = loadTake();
  if (!take) { console.error('voice: there is no take yet — run voice.mjs without --plan'); process.exit(1); }
  const tl = timeline();
  console.log(`voice: ${take.voiceName} (${take.model}), ${take.seconds.toFixed(2)} s — "${take.text}"`);
  for (const s of tl.voice) {
    console.log(`  ${s.says[0].toFixed(2)}–${s.says[1].toFixed(2)} s  "${s.text}"  (take ${s.from.toFixed(2)}–${s.to.toFixed(2)} s)`);
  }
  for (const seg of tl.segments) {
    if (seg.kind !== 'clip') continue;
    console.log(`  ${seg.clip.file}: ` + seg.words.map((w) => `${w.text}@${w.at}`).join('  '));
  }
  process.exit(0);
}

const key = process.env.ELEVENLABS_API_KEY;
if (!key) { console.error('voice: set ELEVENLABS_API_KEY (the take costs about 120 characters of credit)'); process.exit(1); }

const script = voiceScript();
const text = script.map((w) => w.say).join(' ');
const body = join(tmpdir(), `hook01-voice-${process.pid}.json`);
const reply = join(tmpdir(), `hook01-voice-${process.pid}.out.json`);
writeFileSync(body, JSON.stringify({ text, model_id: VOICE.model, voice_settings: VOICE.settings, seed: VOICE.seed }));
const r = spawnSync('curl', [
  '-sS', '--max-time', '120', '-o', reply, '-w', '%{http_code}',
  '-X', 'POST', `https://api.elevenlabs.io/v1/text-to-speech/${VOICE.voiceId}/with-timestamps?output_format=mp3_44100_128`,
  '-H', `xi-api-key: ${key}`, '-H', 'Content-Type: application/json', '--data-binary', `@${body}`,
], { encoding: 'utf8' });
if (r.status !== 0 || r.stdout.trim() !== '200') {
  console.error(`voice: the request failed (curl ${r.status}, HTTP ${r.stdout.trim()}): ${r.stderr}${(() => { try { return readFileSync(reply, 'utf8').slice(0, 600); } catch { return ''; } })()}`);
  process.exit(1);
}
const answer = JSON.parse(readFileSync(reply, 'utf8'));
const al = answer.alignment;
const chars = al.characters.join('');
if (chars !== text) { console.error(`voice: the alignment is for "${chars}", not for the text sent`); process.exit(1); }

// A caption word is one or more tokens of the text sent ("FiveM" is said
// "Five M"); its time is from its first character to its last.
let c = 0;
const words = script.map((w) => {
  const from = c;
  const to = from + w.say.length - 1;
  c = to + 2;                                    // the space after it
  return { line: w.line, word: w.word, say: w.say, start: +al.character_start_times_seconds[from].toFixed(3), end: +al.character_end_times_seconds[to].toFixed(3) };
});
mkdirSync(voiceDir, { recursive: true });
const audio = Buffer.from(answer.audio_base64, 'base64');
writeFileSync(takeAudio, audio);
const seconds = +al.character_end_times_seconds.at(-1).toFixed(3);
console.log(`voice: ${takeAudio} — ${(audio.length / 1000).toFixed(0)} kB`);
write({
  service: VOICE.service, voiceId: VOICE.voiceId, voiceName: VOICE.voiceName, model: VOICE.model,
  settings: VOICE.settings, seed: VOICE.seed, format: 'mp3_44100_128', made: new Date().toISOString().slice(0, 10),
  text, seconds, words: trimEnds(words),
});
console.log(`voice: ${FPS} fps — run "node unaware-hook-01/voice.mjs --plan" for the frame each word lands on`);
