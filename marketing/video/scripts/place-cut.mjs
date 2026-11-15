#!/usr/bin/env node
/**
 * Places the take on the 20 s timeline and writes src/cut.json, so a new take
 * (scripts/vo.mjs or scripts/align.mjs) needs no hand edits.
 *
 *   node scripts/place-cut.mjs
 *
 * The brief's scene cuts land on words:
 *   "heated" 3.0 s (forge → anvil), "to push" 8.0 s (diagram),
 *   "Then the blade" 12.0 s (quench), "straight" 16.5 s (the pivot),
 * and the last word ends by 19.93 s. The take is split into phrases at its
 * own pauses; each phrase keeps its pitch and plays at a rate — 1.0 where it
 * fits, a little slower (0.97) for the diagram and quench lines, faster only
 * when a phrase would not fit — the pivot sentence, split at its own pauses,
 * each trimmed to 30 ms, at one rate. "seconds..." ends 0.12 s before
 * "straight": no pause.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { envelope, pauseIn, quietest } from './envelope.mjs';

const HERE = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const take = JSON.parse(fs.readFileSync(path.join(HERE, 'public', 'vo', 'forge-vo.DRAFT.json'), 'utf8'));
const W = [...take.text.matchAll(/\S+/g)].map(m => ({ w: m[0], a: take.start[m.index], b: take.end[m.index + m[0].length - 1] }));
if (W.length !== 57) throw new Error(`expected the 57 spoken words of scripts/script.mjs, found ${W.length}`);
// spoken word indices: 0 When … 9 heated … 13 orange. 14 Then … 21 again, 22 to … 27 out. 28 Then … 34 oil,
// 35 and … 39 seconds... 40 straight 41 out 42 of 43 R 44 P 45 Forge, 46 where 47 you 48 describe 49 a 50 Five 51 M … 56 built.
// A phrase is cut in the pause around it: from the quietest moment before its
// first word (at most 50 ms early) to the quietest after its last (at most 80 ms
// late), so no cut lands in a sound and no long silence comes along.
const db = envelope(path.join(HERE, 'public', 'vo', 'forge-vo.DRAFT.mp3'));
const span = (i, j, say) => {
  const from = Math.max(W[i].a - 0.05, i > 0 ? quietest(db, W[i - 1].b, W[i].a).t : 0);
  const to = Math.min(W[j].b + 0.08, j + 1 < W.length ? quietest(db, W[j].b, W[j + 1].a).t : W[j].b + 0.08);
  return { from, to, say, len: to - from };
};
const A1 = span(0, 5, 'When a blacksmith forges a sword,'), A2 = span(6, 13, 'the steel is heated until it glows orange.');
const B = span(14, 21, "Then it's hammered flat, folded, and hammered again,"), C = span(22, 27, 'to push the weak spots out.');
const D1 = span(28, 34, 'Then the blade is plunged into oil,'), D2 = span(35, 39, 'and it hardens in seconds...');
const GAP = 0.15, END = 19.93, LINK = 0.03;
// Only a pause this long splits the pivot sentence: a shorter gap is the silence
// inside a word (the stop before the "t" of "straight") or between letters ("R P"),
// and cutting there clipped "RP Forge" to "REForge".
const MIN_PAUSE = 0.2;
const segs = [];
const put = (s, at, rate) => { segs.push({ from: +s.from.toFixed(3), to: +s.to.toFixed(3), at: +at.toFixed(3), rate: +rate.toFixed(3), say: s.say }); return at + s.len / rate; };

// "heated" on 3.0 s, sentence one starting no earlier than 0.15 s
const toHeated = W[9].a - A2.from;
const r1 = Math.max(1, (A1.len + toHeated) / (3.0 - 0.15 - GAP));
const a2At = 3.0 - toHeated / r1;
// sentence one starts at 0.2 s (the hook has no dead air); the comma pause
// after "sword," takes up the rest, never shorter than GAP
put(A1, Math.min(0.2, a2At - GAP - A1.len / r1), r1);
const a2End = put(A2, a2At, r1);
const bAt = a2End + GAP, rB = Math.max(r1, B.len / (8.0 - 0.15 - bAt));
put(B, bAt, rB);
// a phrase that starts a scene is placed so its first word, not the pause
// before it, lands on the scene's time
const onWord = (s, i, t, rate) => t - (W[i].a - s.from) / rate;
put(C, onWord(C, 22, 8.0, 0.97), 0.97);
// the quench: D1 on 12.0 s, D2 ending 0.12 s before the pivot
const rD = Math.max(0.97, (D1.len + D2.len) / (16.5 - 0.12 - 12.0 - 0.2));
put(D1, onWord(D1, 28, 12.0, rD), rD);
put(D2, 16.5 - 0.12 - D2.len / rD, rD);
// The pivot sentence fits 16.5 .. END: it is split at each of its own pauses,
// every pause is trimmed to LINK, and the whole sentence plays at one rate.
// Cutting where the transcript only claimed a pause had clipped the start of
// "Five", which was then heard as "FEM".
const groups = [];
for (let k = 40; k <= 56; k++) {
  const real = k > 40 && W[k].a - W[k - 1].b >= MIN_PAUSE && pauseIn(db, W[k - 1].b, W[k].a);
  if (k === 40 || real) groups.push([k, k]); else groups[groups.length - 1][1] = k;
}
const parts = groups.map(([i, j]) => ({ from: W[i].a - 0.02, to: W[j].b + 0.03, say: W.slice(i, j + 1).map(w => w.w).join(' '),
  len: W[j].b + 0.03 - (W[i].a - 0.02) }));
const rE = Math.max(1, parts.reduce((a, p) => a + p.len, 0) / (END - 16.5 - (parts.length - 1) * LINK));
let t = onWord(parts[0], 40, 16.5, rE), last = 0;
for (const p of parts) { last = put(p, t, rE); t = last + LINK; }

const cut = {
  note: 'Written by scripts/place-cut.mjs from the take: seconds [from, to) of the take play at second `at`, `rate` times faster (pitch kept). '
    + 'The brief\'s scene cuts land on words: "heated" 3.0 s, "to push" 8.0 s, "Then the blade" 12.0 s, "straight" 16.5 s; '
    + 'the last word ends by 19.93 s. scripts/cut-vo.mjs writes the audio from this and src/timing.ts maps every word through it.',
  duration: 20,
  segments: segs,
};
fs.writeFileSync(path.join(HERE, 'src', 'cut.json'), JSON.stringify(cut, null, 1) + '\n');
for (const s of segs) console.log(`${s.at.toFixed(2)}–${(s.at + (s.to - s.from) / s.rate).toFixed(2)}  ×${s.rate}  ${s.say}`);
console.log(`last word ends ${last.toFixed(2)} s`);
