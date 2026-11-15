/**
 * The caption groups' first words (indices into scripts/words.mjs WORDS), the
 * moments a caption appears. Keep in step with CAPTIONS in src/timing.ts.
 */
const GROUPS = [[0, 1], [2, 2], [3, 5], [6, 7], [8, 9], [10, 11], [12, 13], [14, 15], [16, 17], [18, 18], [19, 20], [21, 21],
  [22, 23], [24, 26], [27, 27], [28, 30], [31, 32], [33, 34], [35, 36], [37, 37], [38, 39],
  [40, 42], [43, 43], [44, 46], [47, 49], [50, 53]];
export const CAPTION_FIRST_WORDS = new Set(GROUPS.map(g => g[0]));
