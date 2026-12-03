// The film's cue sheet, in plain JavaScript so the picture (src/timing.ts) and
// the sound (scripts/audio.mjs) read the same numbers. Frames at 30 fps.
// Music: 128 BPM, so 32 beats are exactly 15 s and the loop has no seam.
export const FPS = 30;
export const FRAMES = 450;
export const BPM = 128;
export const BEAT = (60 / BPM) * FPS;            // 14.0625 frames
export const beat = (n) => n * BEAT;

/** Where each scene starts. */
export const CUT = {
  hook: 0,
  generate: Math.round(beat(5)),     // 70
  fix: Math.round(beat(14)),         // 197
  convert: Math.round(beat(20)),     // 281
  end: Math.round(beat(26)),         // 366
  loop: FRAMES,
};

export const FILE_COUNT = 7;
export const ADDRESS = 'rpforge.co';

/** Everything that hangs on the voice, from the take's own word times. */
export function makeCues(words) {
  const of = (line) => words.filter((w) => w.line === line);
  const wordAt = (line, n) => of(line)[Math.min(n, of(line).length - 1)].start * FPS;
  const wordEnd = (line, n) => of(line)[Math.min(n, of(line).length - 1)].end * FPS;
  const saidAt = (line, n, part) => {
    const w = of(line)[n];
    const i = w.said.toLowerCase().indexOf(part.toLowerCase());
    return w.chars[Math.max(0, i)][1] * FPS;
  };
  const tap = Math.round(wordAt('describe', 5)) + 1;            // "and"
  const filesDone = Math.round(wordEnd('describe', 11)) - 8;
  const lands = Array.from({ length: FILE_COUNT }, (_, i) => tap + 13 + i * 3.1);
  const dones = lands.map((_, i) => lands[FILE_COUNT - 1] + 5 + ((filesDone - lands[FILE_COUNT - 1] - 5) * i) / (FILE_COUNT - 1));
  // The address on the end card. When each of its characters is spoken ("dot"
  // is the full stop)…
  const cta = of('cta')[0];
  let from = 0;
  const urlSaid = [...ADDRESS].map((c) => {
    const want = c === '.' ? 'd' : c;
    for (let k = from; k < cta.chars.length; k++) {
      if (cta.chars[k][0].toLowerCase() === want) {
        from = c === '.' ? k + 3 : k + 1;
        return cta.chars[k][1] * FPS;
      }
    }
    return cta.end * FPS;
  });
  // …and when it is typed: "rp" as the voice says it, the rest straight after,
  // so the whole address is on screen for the second and a half that is left.
  const urlTyped = [...ADDRESS].map((_, i) => (i < 2 ? urlSaid[0] + i * 2.4 : urlSaid[0] + 5.6 + (i - 2) * 1.45));
  return {
    wordAt, wordEnd, saidAt,
    cue: {
      mascotIn: 5,
      // Generate
      typeFrom: CUT.generate + 3,
      typeTo: wordAt('describe', 4) + 8,           // "sentence," is being said
      tap,
      lands,
      dones,
      filesDone,
      // Fix
      slam: CUT.fix + 1,
      grab: Math.round(wordAt('fix', 2)) - 3,      // "Paste"
      drop: Math.round(beat(17)),                  // 239
      hit: Math.round(beat(18)),                   // 253
      diff: Math.round(beat(18.5)),                // 260
      fixed: Math.round(beat(19)),                 // 267
      // Convert
      word: CUT.convert + 2,
      morph: Math.round(beat(22)),                 // 309
      converted: Math.round(wordAt('convert', 3)) + 2,
      // End card
      forge: CUT.end,
      url: Math.round(wordAt('cta', 0)),
      urlDot: Math.round(saidAt('cta', 0, 'dot')),
      urlSaid,
      urlTyped,
      leave: 432,
    },
  };
}
