/**
 * Times a voiceover take recorded anywhere (the voice app, a connector, a
 * studio) so a short can use it: transcribes it, matches the heard words to
 * the script's spoken words in order (an edit-distance alignment), and moves
 * every word edge that borders a real pause to where the sound actually stops
 * and starts (../envelope.mjs) — transcript stamps can be a quarter of a
 * second off. Each word's span is then spread over its letters, giving the
 * same {text, start[], end[]} per-character format the voice API returns.
 */
import fs from 'node:fs';
import { envelope, fallBefore, pauseIn, riseAfter } from '../envelope.mjs';
import { norm, spelled, transcribe } from './stt.mjs';

export async function alignTake({ src, spoken, outMp3, outJson, meta = {} }) {
  const heard = await transcribe(src);
  const T = [];
  for (const w of heard) {
    const parts = spelled(norm(w.text)), d = (w.end - w.start) / parts.length;
    parts.forEach((p, k) => T.push({ n: p, start: w.start + k * d, end: w.start + (k + 1) * d }));
  }
  const S = [...spoken.matchAll(/\S+/g)].map(m => ({ n: norm(m[0]), index: m.index, len: m[0].length }));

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
  for (let i = 0; i < S.length; i++) if (!at[i]) {
    const prev = at.slice(0, i).reverse().find(Boolean), next = at.slice(i + 1).find(Boolean);
    const a = prev ? prev.end : 0, b = next ? next.start : a + 0.3;
    at[i] = { start: a, end: Math.max(a + 0.05, b) };
  }
  // Two words never share a start: the transcript gives a word it ran into its
  // neighbour the neighbour's start ("to R" both at 17.35 when "R" comes at 17.45),
  // so a word that begins before the one before it has ended begins where it ends.
  for (let i = 1; i < S.length; i++) if (at[i].start < at[i - 1].end) at[i] = { ...at[i], start: Math.min(at[i - 1].end, at[i].end - 0.04) };
  // Across every real pause, the edges move to where the sound stops and starts.
  const db = envelope(src);
  // Only where the transcript itself leaves a gap (a pause, or a word stamped
  // late): words it runs together keep its times, since the silence inside a
  // word ("de-scribe") looks like a pause too. The pause is looked for between
  // the two words' middles only: next to a short word ("and" in "chamber and
  // plug") a wider window found the silence before it and gave "plug" the
  // start of "and". Neither edge may cross the other word.
  const mid = w => (w.start + w.end) / 2;
  for (let i = 0; i + 1 < S.length; i++) {
    if (at[i + 1].start - at[i].end < 0.05) continue;
    const p = pauseIn(db, Math.max(at[i].end - 0.12, mid(at[i])), Math.min(at[i + 1].start + 0.12, mid(at[i + 1])));
    if (!p) continue;
    const rise = riseAfter(db, p.t, at[i + 1].end), fall = fallBefore(db, p.t, at[i].start);
    if (rise !== null && rise < at[i + 1].end && rise >= at[i].end - 0.05) at[i + 1] = { ...at[i + 1], start: rise };
    if (fall !== null && fall > at[i].start && fall <= at[i + 1].start + 0.05) at[i] = { ...at[i], end: fall };
  }
  const start = new Array(spoken.length).fill(0), end = new Array(spoken.length).fill(0);
  S.forEach((s, i) => {
    const { start: a, end: b } = at[i], d = (b - a) / s.len;
    for (let k = 0; k < s.len; k++) { start[s.index + k] = a + k * d; end[s.index + k] = a + (k + 1) * d; }
    if (i + 1 < S.length) for (let c = s.index + s.len; c < S[i + 1].index; c++) { start[c] = b; end[c] = at[i + 1].start; }
  });
  if (outMp3 && fs.realpathSync(src) !== (fs.existsSync(outMp3) ? fs.realpathSync(outMp3) : '')) fs.copyFileSync(src, outMp3);
  fs.writeFileSync(outJson, JSON.stringify({
    ...meta, timing: 'transcript word times mapped onto the script, edges moved to the sound',
    spoken, text: spoken, start: start.map(v => +v.toFixed(3)), end: end.map(v => +v.toFixed(3)),
  }));
  return { words: S.length, heard: heard.length, missed, length: heard.at(-1)?.end ?? 0 };
}
