// Scene timing from the voiceover: one scene per script line, each scene
// starting on the first frame of its line's audio. Plain JS so the render and
// check scripts share it with the compositions.

export const FPS = 30;
/** Breath between two lines, seconds. */
export const GAP = 0.14;
/** The end card is on screen at least this long. */
export const END_CARD_MIN = 2.5;

/**
 * @param {{lines: {id:number, text:string, file:string, seconds:number, origin:string}[]}} timing
 * @returns {{scenes: Scene[], durationInFrames: number}}
 * @typedef {{id:number, text:string, file:string, seconds:number, origin:string, from:number, durationInFrames:number, audioFrames:number}} Scene
 */
export function buildTimeline(timing, fps = FPS) {
  const scenes = [];
  let from = 0;
  const last = timing.lines.length - 1;
  timing.lines.forEach((line, i) => {
    const audioFrames = Math.ceil(line.seconds * fps);
    let durationInFrames = Math.ceil((line.seconds + GAP) * fps);
    if (i === last) durationInFrames = Math.max(durationInFrames, Math.ceil(END_CARD_MIN * fps));
    scenes.push({ ...line, from, durationInFrames, audioFrames });
    from += durationInFrames;
  });
  return { scenes, durationInFrames: from };
}

/** Word timing within a line, estimated by character length. Returns
 * [{word, from, to}] in seconds relative to the line's start. */
export function wordTimes(text, seconds) {
  const words = text.split(/\s+/).filter(Boolean);
  const weights = words.map((w) => w.replace(/[^\p{L}\p{N}'.]/gu, '').length + 1.2);
  const total = weights.reduce((a, b) => a + b, 0);
  // The voice tails off before the clip ends; spend 94% of the line on words.
  const usable = seconds * 0.94;
  let t = 0;
  return words.map((word, i) => {
    const d = (weights[i] / total) * usable;
    const out = { word, from: t, to: t + d };
    t += d;
    return out;
  });
}

/** 2–4 words per caption chunk, breaking on punctuation where it falls. */
export function chunkWords(words, target = 3) {
  const chunks = [];
  let cur = [];
  for (let i = 0; i < words.length; i++) {
    cur.push(words[i]);
    const endsSentence = /[.?!]$/.test(words[i].word);
    const left = words.length - i - 1;
    const full = cur.length >= target && !(left === 1); // never strand one word
    if (cur.length === 4 || (cur.length >= 2 && endsSentence) || (full && left !== 1) || left === 0) {
      chunks.push(cur);
      cur = [];
    }
  }
  if (cur.length) {
    if (cur.length === 1 && chunks.length) chunks[chunks.length - 1].push(cur[0]);
    else chunks.push(cur);
  }
  return chunks.map((ws) => ({ words: ws, from: ws[0].from, to: ws[ws.length - 1].to }));
}
