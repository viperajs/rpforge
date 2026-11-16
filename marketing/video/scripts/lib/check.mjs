/**
 * Checks on a rendered short: caption sync against the voice heard in the
 * video, and its loudness.
 */
import { spawnSync } from 'node:child_process';
import { HERE } from './key.mjs';
import { transcribe } from './stt.mjs';

function ffmpeg(args) {
  const r = spawnSync('npx', ['remotion', 'ffmpeg', ...args], { cwd: HERE, maxBuffer: 1 << 28 });
  if (r.status !== 0) throw new Error(String(r.stderr));
  return r;
}

/**
 * Transcribes the video's own audio and compares each script word's start with
 * the time the captions use for it. What the viewer sees is each caption group
 * appearing on its first word, so that word must be heard within 0.15 s of the
 * group's appearance; every other word within 0.2 s of its time or inside its
 * own spoken span (the transcriber's word stamps jitter by about ±0.15 s in
 * fast speech). Returns false on either, or if fewer than 90% of the words were
 * matched.
 */
export async function checkSync(video, words, firstWords) {
  const wav = ffmpeg(['-v', 'error', '-i', video, '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', '-f', 'wav', '-']).stdout;
  const heard = await transcribe(wav, { type: 'audio/wav', name: 'audio.wav' });
  console.log(`transcript: ${heard.map(w => w.text).join(' ')}\n`);
  const norm = s => s.toLowerCase().replace(/[^a-z0-9']/g, '');
  let j = 0, matched = 0, worst = 0, bad = 0;
  words.forEach((w, i) => {
    const want = norm(w.text);
    // the transcript may write the names apart or in figures: "RP Forge", "5M"
    const same = h => h === want || (want === 'rpforge' && /^(rp|r|rpforge)$/.test(h)) || (want === 'fivem' && /^(5m|five|fivem)$/.test(h));
    let k = j;
    while (k < heard.length && k < j + 4 && !same(norm(heard[k].text))) k++;
    if (k < heard.length && k < j + 4) {
      const first = firstWords.has(i), d = heard[k].start - w.start;
      const off = first ? Math.abs(d) > 0.15 : Math.abs(d) > 0.2 && !(heard[k].start >= w.start && heard[k].start <= w.end);
      matched++; worst = Math.max(worst, Math.abs(d)); if (off) bad++;
      console.log(`${(first ? '* ' : '  ') + w.text.padEnd(12)} caption ${w.start.toFixed(2)}-${w.end.toFixed(2)}  heard ${heard[k].start.toFixed(2)}  ${d >= 0 ? '+' : ''}${d.toFixed(2)}${off ? '  <-- off' : ''}`);
      j = k + 1;
    } else console.log(`  ${w.text.padEnd(12)} caption ${w.start.toFixed(2)}  (not matched in the transcript)`);
  });
  console.log(`\n(* = a caption group's first word, when the group appears)\n${matched}/${words.length} words matched, worst offset ${worst.toFixed(2)} s, ${bad} out of sync`);
  return !bad && matched >= words.length * 0.9;
}

/** Integrated loudness and true peak (EBU R128, ffmpeg's loudnorm in measuring mode). */
export function loudness(video) {
  const r = ffmpeg(['-hide_banner', '-nostats', '-i', video, '-vn', '-af', 'loudnorm=print_format=json', '-f', 'null', '-']);
  const err = String(r.stderr), json = JSON.parse(err.slice(err.lastIndexOf('{'), err.lastIndexOf('}') + 1));
  return { lufs: +json.input_i, truePeak: +json.input_tp };
}
