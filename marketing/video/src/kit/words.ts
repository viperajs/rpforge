/**
 * A take's words on the video's clock: each character's time in the take
 * (per-character timings, as the voice API or scripts/lib/align.mjs write
 * them) mapped through the cut list, then the names the voice reads letter by
 * letter put back together ("R P Forge" → "RPForge", "Five M" → "FiveM").
 * scripts/lib/words.mjs does the same for Node; keep them in step.
 */
export type Take = { text: string; start: number[]; end: number[] };
export type Segment = { from: number; to: number; at: number; rate: number };
export type Word = { text: string; start: number; end: number };

export function onVideo(segments: Segment[], t: number) {
  let best = segments[0], d = Infinity;
  for (const s of segments) {
    const g = t < s.from ? s.from - t : t >= s.to ? t - s.to : 0;
    if (g < d) { best = s; d = g; }
  }
  return best.at + (Math.min(Math.max(t, best.from), best.to) - best.from) / best.rate;
}

export function videoWords(take: Take, segments: Segment[]): Word[] {
  const spoken: Word[] = [];
  const re = /\S+/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(take.text))) {
    spoken.push({ text: m[0], start: onVideo(segments, take.start[m.index]), end: onVideo(segments, take.end[m.index + m[0].length - 1]) });
  }
  const words: Word[] = [];
  for (let i = 0; i < spoken.length; i++) {
    const w = spoken[i];
    if (w.text === 'R' && spoken[i + 1]?.text === 'P' && spoken[i + 2]?.text.startsWith('Forge')) {
      words.push({ text: 'RP' + spoken[i + 2].text, start: w.start, end: spoken[i + 2].end }); i += 2;
    } else if (w.text === 'Five' && spoken[i + 1]?.text === 'M') {
      words.push({ text: 'FiveM', start: w.start, end: spoken[i + 1].end }); i += 1;
    } else words.push(w);
  }
  return words;
}

export type CaptionGroup = { words: number[]; loud: boolean };
/** Groups from [first, last] word index pairs; `loud` from the first loud group on. */
export function groups(pairs: [number, number][], firstLoud: number): CaptionGroup[] {
  return pairs.map(([a, b], k) => ({ words: Array.from({ length: b - a + 1 }, (_, i) => a + i), loud: k >= firstLoud }));
}
/** When each group is on screen: from just before its first word until the
 *  next group starts, or a moment after its last word across a long pause;
 *  the last group stays to the end. */
export function captionTimes(gs: CaptionGroup[], words: Word[], duration: number) {
  return gs.map((g, k) => {
    const start = words[g.words[0]].start - 0.04, last = words[g.words[g.words.length - 1]].end;
    const next = gs[k + 1] ? words[gs[k + 1].words[0]].start - 0.04 : duration;
    return { start, end: next - last > 0.6 ? last + 0.4 : next };
  });
}
