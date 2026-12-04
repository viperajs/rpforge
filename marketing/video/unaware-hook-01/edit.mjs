// The edit decision list of "unaware-hook-01": which frames of which clip, what
// is written over them and when. Every other script reads this file; nothing
// about the cut lives anywhere else.
//
// Frames are counted at 30 fps, after each clip has been conformed to 30 fps.

export const NAME = 'rpforge-unaware-hook-01';
export const FPS = 30;
export const W = 1080;
export const H = 1920;

/** Where a platform draws its own interface over the picture. Nothing of ours
 * (a word, the logo) may reach into the top or bottom band; `side` is our own
 * margin from the left and right edges. */
export const SAFE = { top: 220, bottom: 380, side: 56 };

/** 150 BPM: a beat is 12 frames, an eighth 6. Cuts sit on eighths, so every
 * cut is on the music's grid and words can pop on it. */
export const BPM = 150;
export const BEAT = 12;
export const EIGHTH = 6;

/** The lines the brief allows on screen, exactly. `check.mjs` refuses a build
 * whose captions join to anything else. */
export const CAPTIONS = [
  'Your FiveM script broke. Again.',
  'Paste the error. Get the fix.',
  'Or describe a new script in one sentence.',
];
export const END_CARD = {
  wordmark: ['RP', 'Forge'],                       // the logo's own lettering
  url: 'rpforge.co',
  frameworks: 'QBCore · ESX · Qbox · Standalone',
};

/**
 * A clip:
 *   file     in assets/unaware-hook-01/
 *   in       first source frame used (the dead frames before it are dropped)
 *   frames   how many frames are used — a multiple of EIGHTH
 *   audio    'auto' | 'keep' | 'mute'. auto keeps the clip's own sound only when
 *            it measures as effects (transients) and not as speech, music or hiss
 *   gainDb   the kept sound's level against the music bed in that stretch
 *   punch    frames of the push-in that lands on the cut (0 = none)
 *   caption  y       centre of the text block, px from the top
 *            size    cap on the font size, px (the block is also fitted to the width)
 *            lines   words in reading order; a word is a string or
 *                    { w, accent, at, sfx } — `at` is the frame after the cut it
 *                    pops on (default: the previous word + `step`), `sfx` a
 *                    sound of audio.mjs played on that frame
 *            start   frame the first word pops on, step frames between words
 */
export const CLIPS = [
  {
    file: 'clip1.mp4',
    in: 3,
    frames: 144,
    audio: 'auto',
    gainDb: -9,
    punch: 0,
    caption: {
      y: 1270,
      size: 118,
      start: 6,
      step: 6,
      lines: [
        ['Your', 'FiveM', 'script'],
        [{ w: 'broke.', sfx: 'error' }, { w: 'Again.', accent: true, at: 42, sfx: 'again' }],
      ],
    },
  },
  {
    file: 'clip2.mp4',
    in: 3,
    frames: 144,
    audio: 'auto',
    gainDb: -9,
    punch: 6,
    caption: {
      y: 1270,
      size: 118,
      start: 6,
      step: 6,
      lines: [
        ['Paste', 'the', { w: 'error.', sfx: 'paste' }],
        [{ w: 'Get', at: 36 }, 'the', { w: 'fix.', accent: true, sfx: 'strike' }],
      ],
    },
  },
  {
    file: 'clip3.mp4',
    in: 3,
    frames: 144,
    audio: 'auto',
    gainDb: -9,
    punch: 6,
    caption: {
      y: 1270,
      size: 118,
      start: 6,
      step: 6,
      lines: [
        ['Or', 'describe'],
        ['a', 'new', 'script'],
        ['in', { w: 'one', accent: true }, { w: 'sentence.', accent: true, sfx: 'chime' }],
      ],
    },
  },
];

/** The end card. It sits on clip 1's first frame, blurred and dimmed; over its
 * last `release` frames the card lets go and the frame clears, so the last
 * frame of the film is the first one and the loop has no seam. */
export const END = {
  frames: 42,
  release: 6,
  y: 880,                 // centre of the lockup
  logoAt: 0,              // frames after the cut
  urlAt: 6,
  frameworksAt: 12,
};

/** Frames of light on a cut: the frame before it, the cut frame, and after. */
export const FLASH = { before: [0.22], after: [0.8, 0.42, 0.16], colour: '0xFFE8D2' };

/** The cover: a frame of the finished film (robot + a caption fully on). */
export const COVER = { frame: 60 };

// ── Derived
export function caption(clip) {
  const words = [];
  let at = clip.caption.start - clip.caption.step;
  clip.caption.lines.forEach((line, li) => {
    for (const item of line) {
      const word = typeof item === 'string' ? { w: item } : item;
      at = word.at ?? at + clip.caption.step;
      words.push({ text: word.w, accent: !!word.accent, at, line: li, sfx: word.sfx ?? null });
    }
  });
  return words;
}
export function timeline() {
  const segments = [];
  let from = 0;
  CLIPS.forEach((clip, i) => {
    segments.push({ kind: 'clip', index: i, clip, from, to: from + clip.frames, words: caption(clip) });
    from += clip.frames;
  });
  segments.push({ kind: 'end', from, to: from + END.frames });
  return { segments, frames: from + END.frames, cuts: segments.slice(1).map((s) => s.from) };
}
