/**
 * The one source of timing for picture AND sound. audio.js composes the score
 * on this grid, scene.html animates from it, beats.py writes timing.json from
 * it plus the onsets detected in the rendered stems.
 *
 * 60 fps, 28 frames a beat (128.571 BPM), 112 frames a bar, 900 frames.
 * Round 2 (after the critics): a big-type hook, seven scenes, 1.9–3.3 s each.
 */
(function (root) {
  const FPS = 60, BEAT = 28, BAR = 112, FRAMES = 900;
  const T = {
    fps: FPS, frames: FRAMES, duration: FRAMES / FPS,
    beatFrames: BEAT, barFrames: BAR, bpm: 60 * FPS / BEAT,
    // Scene windows [start, end) in frames.
    scenes: {
      hook: [0, 112],      // the prompt as big type, pull back to the composer
      plan: [112, 252],    // prompt → chat bubble, free plan card
      files: [252, 364],   // the plan's file names become the tree; 9 files · 1,148 lines
      code: [364, 476],    // macro on the server-side price line
      nui: [476, 588],     // the resource's own NUI page, live
      checks: [588, 784],  // five checks, accelerating, "No issues found"
      end: [784, 900],     // mark, wordmark, URL, offer
    },
    act: {
      typeStart: 0, typeEnd: 84,             // prompt finishes typing
      pullBack: [40, 96],                    // macro → composer
      send: 112,                             // Plan · free pressed — the filter opens
      bubble: [112, 138],                    // the prompt moves into the thread
      planOpen: 124,                         // the plan card grows out of the composer
      planLines: [124, 132, 140, 148, 160],  // Files, Events, Config options, Dependencies, buttons
      generatePress: 252,                    // drums in
      fileLand: [264, 268, 272, 276, 280, 284, 289, 294, 299], // 9 rows land, counter steps with them
      linesCount: [299, 318],
      select: 326,                           // server/main.lua selected
      codeIn: 364,                           // the row unfolds into the code panel
      codePush: [376, 476],                  // a slow push that runs through the hold
      priceMark: 396,                        // highlight under `local payout = fish.price * amount`
      priceNote: 404,                        // "Price from a server-only config"
      nuiIn: 476,
      nuiLand: 496,                          // the price bar lands on the Mackerel row
      nuiRows: [494, 502, 508, 514, 520],    // 5 fish rows (Mackerel first, under the bar)
      checksIn: 588,
      checks: [616, 636, 652, 664, 672],     // accelerating
      clean: 682,
      riser: [728, 784],
      fly: [712, 784],                       // the square lifts off the pill and flies into the mark
      logo: 784,                             // the drop
      url: 796,
      cta: 808,
    },
    // Scene changes, each with its own transition sound (audio.js).
    transitions: [112, 252, 364, 476, 588, 784],
  };
  T.beats = [];
  for (let f = 0; f <= FRAMES; f += BEAT) T.beats.push(f);
  if (typeof module !== 'undefined') module.exports = T; else root.TIMING = T;
})(this);
