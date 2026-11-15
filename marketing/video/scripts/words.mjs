/**
 * The take's words on the video's clock, for Node scripts: the same mapping as
 * src/timing.ts (each character's time in the take through src/cut.json, then
 * "R P Forge" and "Five M" joined). Keep the two in step.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const HERE = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const take = JSON.parse(fs.readFileSync(path.join(HERE, 'public', 'vo', 'forge-vo.DRAFT.json'), 'utf8'));
export const cut = JSON.parse(fs.readFileSync(path.join(HERE, 'src', 'cut.json'), 'utf8'));

function onVideo(t) {
  let best = cut.segments[0], d = Infinity;
  for (const s of cut.segments) { const g = t < s.from ? s.from - t : t >= s.to ? t - s.to : 0; if (g < d) { best = s; d = g; } }
  return best.at + (Math.min(Math.max(t, best.from), best.to) - best.from) / best.rate;
}
const spoken = [...take.text.matchAll(/\S+/g)].map(m => ({ text: m[0], start: onVideo(take.start[m.index]), end: onVideo(take.end[m.index + m[0].length - 1]) }));
export const WORDS = [];
for (let i = 0; i < spoken.length; i++) {
  if (spoken[i].text === 'R' && spoken[i + 1]?.text === 'P') { WORDS.push({ text: 'RP' + spoken[i + 2].text, start: spoken[i].start, end: spoken[i + 2].end }); i += 2; }
  else if (spoken[i].text === 'Five' && spoken[i + 1]?.text === 'M') { WORDS.push({ text: 'FiveM', start: spoken[i].start, end: spoken[i + 1].end }); i += 1; }
  else WORDS.push(spoken[i]);
}
export const ws = i => WORDS[i].start, we = i => WORDS[i].end;

// The hammer's strikes, as src/timing.ts computes them (keep the two in step):
// a steady beat, a quarter of the time between the two "hammered"s, from soon
// after the cut to the anvil ("heated") to just before the diagram ("to"),
// resting while the bar folds on "folded".
export const FOLD = { start: ws(18) - 0.05, end: ws(18) + 0.42 };
export const BEAT = (ws(20) - ws(16)) / 4;
export const STRIKES = [];
for (let k = -8; k < 12; k++) {
  const s = ws(16) + k * BEAT;
  if (s < ws(9) + 0.6 || s > ws(22) - 0.25) continue;
  if (s > FOLD.start - 0.12 && s < FOLD.end + 0.1) continue;
  STRIKES.push(s);
}
