/**
 * The one source of timing for picture AND sound. audio.js composes the score
 * on this grid, scene.html animates from it, audio.js writes timing.json from
 * it plus the beats detected in the rendered music.
 *
 * 60 fps, 28 frames a beat (128.571 BPM), 112 frames a bar, 900 frames.
 */
(function (root) {
  const FPS = 60, BEAT = 28, BAR = 112, FRAMES = 900;
  const T = {
    fps: FPS, frames: FRAMES, duration: FRAMES / FPS,
    beatFrames: BEAT, barFrames: BAR, bpm: 60 * FPS / BEAT,
    // Scene windows [start, end) in frames.
    scenes: {
      describe: [0, 224],
      plan: [224, 392],
      files: [392, 476],
      code: [476, 560],
      checks: [560, 728],
      end: [728, 900],
    },
    // Key actions, all on the beat grid (or a half/quarter of it).
    act: {
      typeStart: 0, typeEnd: 168,      // prompt types out
      pushIn: 112,                      // camera starts towards the send button
      pour: 192,                        // text pours into the button
      send: 224,                        // button hit — drums enter
      planOpen: 224,
      planLines: [246, 258, 270, 282, 294, 306],   // summary, the four summary lines, the buttons
      generatePress: 392,
      fileDrops: [399, 406, 413, 420, 427, 434, 441, 448, 455], // 9 files, one every 16th (7 frames)
      linesCount: [455, 476],
      codeIn: 476,
      checksIn: 560,
      checks: [588, 602, 616, 630, 644],   // half-beats
      clean: 672,                          // bar 6 downbeat
      riser: [672, 728],
      logo: 728,                           // the drop
      url: 742,
      cta: 756,
    },
    whooshes: [224, 392, 476, 560, 728],
  };
  T.beats = [];
  for (let f = 0; f <= FRAMES; f += BEAT) T.beats.push(f);
  if (typeof module !== 'undefined') module.exports = T; else root.TIMING = T;
})(this);
