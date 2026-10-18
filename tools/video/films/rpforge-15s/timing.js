/**
 * The one source of timing for picture AND sound. audio.js composes the score
 * on this grid, scene.html animates from it, beats.py writes timing.json from
 * it plus the onsets detected in the rendered stems.
 *
 * 60 fps, 28 frames a beat (128.571 BPM), 112 frames a bar, 900 frames.
 * Round 4: the reconstructed Plan step is gone (the benchmark run built
 * straight from the description); a closing board gathers every real artifact.
 */
(function (root) {
  const FPS = 60, BEAT = 28, BAR = 112, FRAMES = 900;
  const T = {
    fps: FPS, frames: FRAMES, duration: FRAMES / FPS,
    beatFrames: BEAT, barFrames: BAR, bpm: 60 * FPS / BEAT,
    scenes: {
      hook: [0, 112],      // the prompt as big type, pull back to the composer
      files: [112, 252],   // prompt → chat bubble; the tree builds; 9 files · 1,148 lines
      code: [252, 364],    // macro on the server-side price line
      nui: [364, 476],     // the resource's own NUI page, live
      checks: [476, 588],  // five checks, accelerating, "No issues found"
      board: [588, 784],   // everything real in one frame, then through it into the mark
      end: [784, 900],     // mark, wordmark, URL, offer
    },
    act: {
      typeStart: 0, typeEnd: 84,
      pullBack: [40, 96],
      send: 112,                              // Generate · 8 credits pressed — the kick comes in
      bubble: [112, 134],
      fileLand: [128, 135, 142, 149, 156, 163, 170, 177, 184], // 9 rows, one every 16th (7 frames)
      linesCount: [184, 198],
      select: 214,                            // server/main.lua selected
      codeIn: 252,                            // the row unfolds into the code panel
      codePush: [264, 364],
      priceMark: 276,
      priceNote: 282,
      nuiIn: 364,                             // the price bar leaves the code…
      nuiLand: 384,                           // …and lands on the page's first price row
      nuiRows: [384, 368, 372, 376, 380],    // rows 2–5 fill while the bar flies; row 1 lights as it lands
      checksIn: 476,
      checks: [490, 504, 516, 524, 530],      // accelerating
      clean: 536,
      boardIn: 588,                           // the checks panel pulls back into the board
      boardTiles: [590, 594, 598, 602],       // tree, code, NUI page, request arrive — all within the first beat
      boardHead: 612,
      riser: [728, 784],
      through: [752, 784],                    // the board blows past camera; the shield becomes the mark
      logo: 784,                              // the drop
      url: 792,
      cta: 800,
    },
    transitions: [112, 252, 364, 476, 588, 784],
  };
  T.beats = [];
  for (let f = 0; f <= FRAMES; f += BEAT) T.beats.push(f);
  if (typeof module !== 'undefined') module.exports = T; else root.TIMING = T;
})(this);
