/**
 * Lets the last sentence before the pivot start on its own target time.
 *
 * `place.mjs` ends that sentence 0.12 s before the pivot so there is no pause
 * at the pivot. When the take has time to spare, that pins the sentence late:
 * it starts after its target, with a silence before it. This moves the spare
 * time into the sentence's own commas instead. The sentence is split at each
 * comma where the take really pauses, and each pause grows by an equal share,
 * up to MAX_BREATH, so the sentence starts as near its target as that allows.
 * Its end, and so the pivot, stay where they were. The speed is unchanged.
 */
import { pauseIn } from '../envelope.mjs';

const GAP = 0.12;          // the least silence between two sentences (as place.mjs)
const MAX_BREATH = 0.8;    // the longest a comma's pause may grow to, on the video
const MIN_GAP = 0.1;       // a comma read with less pause than this is not cut

/**
 * segments: place.mjs's cut list; index: the segment of the sentence to move
 * (one sentence, one segment); words: spokenWords() of the take; sentence:
 * {from, to, target} in spoken-word indices. Returns the new cut list.
 */
export function breathe({ segments, index, words: W, db, sentence }) {
  const s = segments[index], prev = segments[index - 1], rate = s.rate;
  const prevEnd = prev.at + (prev.to - prev.from) / prev.rate;
  const lead = (W[sentence.from].a - s.from) / rate;
  const slack = s.at - Math.max(sentence.target - lead, prevEnd + GAP);
  if (slack <= 0.02) return { segments, moved: 0 };

  const cuts = [];
  for (let k = sentence.from; k < sentence.to; k++) {
    const gap = W[k + 1].a - W[k].b;
    if (/,$/.test(W[k].text) && gap >= MIN_GAP && (!db || pauseIn(db, W[k].b, W[k + 1].a))) cuts.push(k);
  }
  if (!cuts.length) return { segments, moved: 0 };

  // the sentence's parts, cut inside its pauses
  const bounds = [s.from, ...cuts.flatMap(k => [W[k].b + 0.03, W[k + 1].a - 0.02]), s.to];
  const firstWord = [sentence.from, ...cuts.map(k => k + 1)], lastWord = [...cuts, sentence.to];
  const parts = firstWord.map((f, k) => ({
    from: bounds[2 * k], to: bounds[2 * k + 1], say: W.slice(f, lastWord[k] + 1).map(w => w.text).join(' '),
  }));
  // share the slack between the pauses, none past MAX_BREATH
  const natural = parts.slice(1).map((p, k) => (p.from - parts[k].to) / rate);
  const extra = natural.map(() => 0);
  let left = slack;
  for (let round = 0; round < 8 && left > 0.001; round++) {
    const open = extra.map((e, k) => k).filter(k => natural[k] + extra[k] < MAX_BREATH - 1e-6);
    if (!open.length) break;
    const share = left / open.length;
    for (const k of open) { const add = Math.min(share, MAX_BREATH - natural[k] - extra[k]); extra[k] += add; left -= add; }
  }
  const moved = slack - left;
  const out = [], put = (p, at) => out.push({ from: +p.from.toFixed(3), to: +p.to.toFixed(3), at: +at.toFixed(3), rate, say: p.say });
  let at = s.at - moved;
  parts.forEach((p, k) => { put(p, at); at += (p.to - p.from) / rate + (k < extra.length ? natural[k] + extra[k] : 0); });
  return { segments: [...segments.slice(0, index), ...out, ...segments.slice(index + 1)], moved, pauses: natural.map((n, k) => n + extra[k]) };
}
