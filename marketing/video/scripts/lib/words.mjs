/**
 * The take's words on the video's clock: each character's time in the take
 * mapped through the cut list, then the names the voice reads letter by
 * letter put back together ("R P Forge" → "RPForge", "Five M" → "FiveM").
 * The short's own timing.ts does the same in TypeScript; keep them in step.
 */
export function onVideo(cut, t) {
  let best = cut.segments[0], d = Infinity;
  for (const s of cut.segments) { const g = t < s.from ? s.from - t : t >= s.to ? t - s.to : 0; if (g < d) { best = s; d = g; } }
  return best.at + (Math.min(Math.max(t, best.from), best.to) - best.from) / best.rate;
}

export function spokenWords(take) {
  return [...take.text.matchAll(/\S+/g)].map(m => ({ text: m[0], a: take.start[m.index], b: take.end[m.index + m[0].length - 1] }));
}

export function videoWords(take, cut) {
  const spoken = spokenWords(take).map(w => ({ text: w.text, start: onVideo(cut, w.a), end: onVideo(cut, w.b) }));
  const words = [];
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
