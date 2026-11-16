/**
 * Places a take's sentences on a short's timeline and returns the cut list
 * ({from, to, at, rate, say} per segment), so a new take needs no hand edits.
 *
 * - Each sentence is one segment, cut in the pause around it: from the
 *   quietest moment before its first word (at most 50 ms early) to the
 *   quietest after its last (at most 80 ms late), so no cut lands in a sound.
 * - Every sentence before the pivot plays at one rate: 1.0 when they fit,
 *   faster only as much as needed. Each starts as near its target time as the
 *   others allow; the target is when its FIRST WORD should be heard (the
 *   scene cut), and the last one ends 0.12 s before the pivot, so the pivot
 *   comes with no pause.
 * - The pivot sentence's first word lands on the pivot. It is split only at
 *   pauses of 0.2 s or more (shorter gaps are the silence inside a word or
 *   between spelled letters), each kept at up to PAUSE (never longer than in
 *   the take: a comma still breathes), at one rate that ends its last word by
 *   `lastBy`.
 */
import { pauseIn, quietest } from '../envelope.mjs';

const GAP = 0.12, PAUSE = 0.18, MIN_PAUSE = 0.2, LEAD = 0.1;

export function placeTake({ words, db, sentences, pivot, lastBy }) {
  const W = words; // [{text, a, b}] the take's spoken words, from words.mjs spokenWords()
  const segs = [];
  const put = (s, at, rate) => { segs.push({ from: +s.from.toFixed(3), to: +s.to.toFixed(3), at: +at.toFixed(3), rate: +rate.toFixed(3), say: s.say }); return at + s.len / rate; };
  const span = (i, j, say) => {
    const before = i > 0 ? (db ? quietest(db, W[i - 1].b, W[i].a).t : (W[i - 1].b + W[i].a) / 2) : 0;
    const after = j + 1 < W.length ? (db ? quietest(db, W[j].b, W[j + 1].a).t : (W[j].b + W[j + 1].a) / 2) : W[j].b + 0.08;
    const from = Math.max(W[i].a - 0.05, before), to = Math.min(W[j].b + 0.08, after);
    return { from, to, say, len: to - from, lead: W[i].a - from };
  };

  const pre = sentences.slice(0, -1).map(s => span(s.from, s.to, s.say));
  const end = pivot - GAP;
  const total = pre.reduce((a, s) => a + s.len, 0);
  const rate = Math.max(1, total / (end - LEAD - (pre.length - 1) * GAP));
  const D = pre.map(s => s.len / rate);
  // latest start of each sentence with everything after it packed
  const latest = new Array(pre.length);
  let t = end;
  for (let k = pre.length - 1; k >= 0; k--) { latest[k] = t - D[k]; t = latest[k] - GAP; }
  latest[pre.length - 1] = end - D[pre.length - 1]; // the last one ends exactly at `end`
  let prevEnd = LEAD - GAP;
  pre.forEach((s, k) => {
    const want = sentences[k].target - s.lead / rate;
    const at = k === pre.length - 1 ? latest[k] : Math.min(Math.max(want, prevEnd + GAP), latest[k]);
    prevEnd = put(s, at, rate);
  });

  // The pivot sentence: its own pauses trimmed, one rate.
  const last = sentences.at(-1), groups = [];
  for (let k = last.from; k <= last.to; k++) {
    const real = k > last.from && W[k].a - W[k - 1].b >= MIN_PAUSE && (!db || pauseIn(db, W[k - 1].b, W[k].a));
    if (k === last.from || real) groups.push([k, k]); else groups[groups.length - 1][1] = k;
  }
  const parts = groups.map(([i, j]) => ({ from: W[i].a - 0.02, to: W[j].b + 0.03, say: W.slice(i, j + 1).map(w => w.text).join(' '),
    len: W[j].b + 0.03 - (W[i].a - 0.02), lead: 0.02 }));
  const links = parts.slice(1).map((p, k) => Math.max(0, Math.min(PAUSE, p.from - parts[k].to)));
  const rE = Math.max(1, parts.reduce((a, p) => a + p.len, 0) / (lastBy - pivot - links.reduce((a, l) => a + l, 0)));
  let at = pivot - parts[0].lead / rE, lastEnd = 0;
  parts.forEach((p, k) => { lastEnd = put(p, at, rE); at = lastEnd + (links[k] ?? 0); });
  return { segments: segs, preRate: rate, pivotRate: rE, lastEnd };
}
