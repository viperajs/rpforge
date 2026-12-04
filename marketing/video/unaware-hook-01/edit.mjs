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

/** 150 BPM: a beat is 12 frames, an eighth 6. Cuts sit on beats, and words
 * pop on eighths, so both are on the music's grid. */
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
 *   frames   how many frames are used — whole beats, so the next cut is on one
 *   audio    'auto' | 'keep' | 'mute'. auto keeps the clip's own sound only when
 *            it measures as effects (transients) and not as speech, music or hiss
 *   gainDb   the kept sound's level against the music bed in that stretch
 *   punch    frames of the push-in that lands on the cut (0 = none)
 *   marks    sounds of audio.mjs tied to the picture, not to a word:
 *            { at, sfx } — `at` in frames after the cut
 *   caption  size    cap on the font size, px (every page is drawn at one size,
 *                    the largest at which each fits the width)
 *            step    frames between words that give no `at`
 *            pages   the line is shown a phrase at a time. A page is
 *                    { y, until, lines }: `y` the centre of its block, px from
 *                    the top; it leaves when the next page's first word pops, at
 *                    `until` (frames after the cut) when given, else on the cut.
 *                    `lines` are words in reading order; a word is a string or
 *                    { w, accent, at, sfx } — `at` is the frame after the cut it
 *                    pops on, `sfx` a sound of audio.mjs played on that frame
 *
 * Source frames below are counted after the 24 fps clips are conformed to 30.
 */
export const CLIPS = [
  {
    // Sparks off the PC on the first frame, the stare at the red screen, the
    // facepalm (hand on the visor on frame 59), the push-in, the eyes narrowing
    // (123–125) and two beats of that look. The 7 frames after it are the same
    // picture again.
    file: 'clip1.mp4',
    in: 0,
    frames: 144,
    audio: 'auto',
    gainDb: -9,
    punch: 0,
    caption: {
      size: 118,
      step: 6,
      pages: [
        {
          y: 1330,
          lines: [
            [{ w: 'Your', at: 6 }, 'FiveM', 'script'],
            [{ w: 'broke.', sfx: 'error' }, { w: 'Again.', accent: true, at: 60, sfx: 'again' }],
          ],
        },
      ],
    },
  },
  {
    // In on the arm already reaching for the screen (the 9 frames before it
    // are the robot standing). The error comes out of the screen on frame 33,
    // the clip's own cut to the anvil is frame 61, the hammer lands on frame
    // 105 — beat 8 of this stretch — and the block is green from 106. Out on
    // 140: the last 10 frames are a held pose.
    file: 'clip2.mp4',
    in: 9,
    frames: 132,
    audio: 'auto',
    gainDb: -9,
    punch: 6,
    marks: [{ at: 52, sfx: 'whip' }],
    caption: {
      size: 118,
      step: 6,
      pages: [
        { y: 1330, until: 52, lines: [[{ w: 'Paste', at: 6 }], ['the', { w: 'error.', at: 24, sfx: 'paste' }]] },
        { y: 1436, lines: [[{ w: 'Get', at: 84 }, 'the', { w: 'fix.', accent: true, sfx: 'strike' }]] },
      ],
    },
  },
  {
    // In mid-stride with the fixed block. The rack takes it and turns green on
    // frame 66 (beat 5), the robot turns, the thumb is up on frame 120 and
    // held to the end of the clip.
    file: 'clip3.mp4',
    in: 6,
    frames: 144,
    audio: 'auto',
    gainDb: -9,
    punch: 6,
    caption: {
      size: 118,
      step: 6,
      pages: [
        { y: 1330, lines: [[{ w: 'Or', at: 6 }, 'describe'], ['a', 'new', 'script']] },
        { y: 1370, lines: [[{ w: 'in', at: 48 }, { w: 'one', accent: true }], [{ w: 'sentence.', accent: true, sfx: 'chime' }]] },
      ],
    },
  },
];

/** The end card. It sits on clip 1's first frame, blurred and dimmed; over its
 * last `release` frames the card lets go and the frame clears, so the last
 * frame of the film is the first one and the loop has no seam. */
export const END = {
  frames: 48,
  release: 6,
  y: 880,                 // centre of the lockup
  logoAt: 0,              // frames after the cut
  urlAt: 6,
  frameworksAt: 12,
};

/** Frames of light on a cut: the frame before it, the cut frame, and after. */
export const FLASH = { before: [0.22], after: [0.8, 0.42, 0.16], colour: '0xFFE8D2' };

/** The cover: a frame of the finished film — the facepalm, with the line that
 * names the problem fully on. */
export const COVER = { frame: 72 };

// ── Derived
/** A clip's caption as words — { text, accent, at, line, page, sfx } — and its
 * pages — { y, lines, from, to } in frames after the cut. */
export function caption(clip) {
  const words = [];
  const pages = [];
  let at = -clip.caption.step;
  clip.caption.pages.forEach((page, pi) => {
    const first = words.length;
    page.lines.forEach((line, li) => {
      for (const item of line) {
        const word = typeof item === 'string' ? { w: item } : item;
        at = word.at ?? at + clip.caption.step;
        words.push({ text: word.w, accent: !!word.accent, at, line: li, page: pi, sfx: word.sfx ?? null });
      }
    });
    pages.push({ y: page.y, lines: page.lines.length, from: words[first].at, to: page.until ?? null });
  });
  pages.forEach((page, pi) => { page.to ??= pages[pi + 1]?.from ?? clip.frames; });
  return Object.assign(words, { pages });
}
export function timeline() {
  const segments = [];
  let from = 0;
  CLIPS.forEach((clip, i) => {
    const words = caption(clip);
    segments.push({ kind: 'clip', index: i, clip, from, to: from + clip.frames, words, pages: words.pages, marks: clip.marks ?? [] });
    from += clip.frames;
  });
  segments.push({ kind: 'end', from, to: from + END.frames });
  return { segments, frames: from + END.frames, cuts: segments.slice(1).map((s) => s.from) };
}
