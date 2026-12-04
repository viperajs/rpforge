// The edit decision list of "unaware-hook-01": which frames of which clip, what
// is written over them and when. Every other script reads this file; nothing
// about the cut lives anywhere else.
//
// Frames are counted at 30 fps, after each clip has been conformed to 30 fps.
import { loadTake } from './lib/take.mjs';

export const NAME = 'rpforge-unaware-hook-01';
export const FPS = 30;
export const W = 1080;
export const H = 1920;

/** Where a platform draws its own interface over the picture. Nothing of ours
 * (a word, the logo) may reach into the top or bottom band; `side` is our own
 * margin from the left and right edges. */
export const SAFE = { top: 220, bottom: 380, side: 56 };

/** 150 BPM: a beat is 12 frames, an eighth 6. Cuts sit on beats, so they are
 * on the music's grid; a word pops on the frame the voice says it. */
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
 * The voice-over. It reads the caption lines and the end card's address, and
 * nothing else: voiceScript() builds what is sent from CAPTIONS and END_CARD.
 * The take is made once, by hand (voice.mjs), and kept in
 * assets/unaware-hook-01/voice/ with the second every word is spoken on.
 */
export const VOICE = {
  service: 'ElevenLabs',
  voiceId: 'TX3LPaxmHKxFdv7VOQHJ',     // "Liam - Energetic, Social Media Creator", one of the service's stock voices
  voiceName: 'Liam',
  model: 'eleven_multilingual_v2',
  settings: { stability: 0.45, similarity_boost: 0.8, style: 0.3, use_speaker_boost: true, speed: 1.08 },
  seed: 8501,
  /** How a caption word is spelled for the voice, where it is not said as written. */
  say: { FiveM: 'Five M', 'rpforge.co': 'R P Forge dot co.' },
  levelDb: -12,       // speech, RMS while speaking, before the master
  duckDb: -9,         // the music while the voice speaks
  duckSfxDb: -7,      // the effects and the clips' own sound while it speaks
  clicks: 0.3,        // the key click on each word, against a film with no voice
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
 *            pages   the line is shown a phrase at a time. A page is
 *                    { y, until, lines }: `y` the centre of its block, px from
 *                    the top; it leaves when the next page's first word pops, at
 *                    `until` (frames after the cut) when given, else on the cut.
 *                    `lines` are words in reading order; a word is a string or
 *                    { w, accent, at, sfx } — `sfx` is a sound of audio.mjs
 *                    played on the frame the word pops on.
 *                    `at` ties the voice to the picture: each sentence is
 *                    spoken in one piece, and exactly one of its words gives
 *                    `at`, the frame after the cut that word is spoken on.
 *                    Every other word pops when the voice reaches it.
 *
 * Source frames below are counted after the 24 fps clips are conformed to 30.
 */
export const CLIPS = [
  {
    // Sparks off the PC on the first frame, the stare at the red screen, the
    // facepalm (hand on the visor on frame 59), the push-in, the eyes narrowing
    // (123–125) and two beats of that look. The 7 frames after it are the same
    // picture again. The voice says what happened, the hand lands in the pause,
    // and "Again." comes from behind it.
    file: 'clip1.mp4',
    in: 0,
    frames: 144,
    audio: 'auto',
    gainDb: -9,
    punch: 0,
    marks: [{ at: 59, sfx: 'thud' }],
    caption: {
      size: 118,
      pages: [
        {
          y: 1330,
          lines: [
            [{ w: 'Your', at: 6 }, 'FiveM', 'script'],                                             // once the opening hit has landed
            [{ w: 'broke.', sfx: 'error' }, { w: 'Again.', accent: true, at: 68, sfx: 'again' }],   // with the hand on the visor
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
      pages: [
        { y: 1330, until: 52, lines: [[{ w: 'Paste', at: 6 }], ['the', { w: 'error.', sfx: 'paste' }]] },
        { y: 1436, lines: [['Get', 'the', { w: 'fix.', accent: true, at: 96, sfx: 'strike' }]] },      // on the hammer
      ],
    },
  },
  {
    // In mid-stride with the fixed block. The rack takes it and turns green on
    // frame 66 (beat 5), the robot turns, the thumb is up on frame 120 and held
    // to the end of the clip. Out a beat and a half into the hold: the end
    // card needs the time, for the hit to land before the voice says the address.
    file: 'clip3.mp4',
    in: 6,
    frames: 132,
    audio: 'auto',
    gainDb: -9,
    punch: 6,
    caption: {
      size: 118,
      pages: [
        { y: 1330, lines: [['Or', 'describe'], ['a', 'new', 'script']] },
        { y: 1370, lines: [['in', { w: 'one', accent: true }], [{ w: 'sentence.', accent: true, at: 60, sfx: 'chime' }]] },   // as the rack turns green
      ],
    },
  },
];

/** The end card. It sits on clip 1's first frame, blurred and dimmed; over its
 * last `release` frames the card lets go and the frame clears, so the last
 * frame of the film is the first one and the loop has no seam. */
export const END = {
  frames: 60,
  release: 6,
  y: 880,                 // centre of the lockup
  logoAt: 0,              // frames after the cut
  urlAt: 6,
  frameworksAt: 12,
  voiceAt: 8,             // the voice says the address from here, once the hit has landed
};

/** Frames of light on a cut: the frame before it, the cut frame, and after. */
export const FLASH = { before: [0.22], after: [0.8, 0.42, 0.16], colour: '0xFFE8D2' };

/** The cover: a frame of the finished film — the facepalm, with the line that
 * names the problem fully on. */
export const COVER = { frame: 72 };

// ── Derived
const TAKE = loadTake();

/** What the voice is sent, word by word: the caption lines, then the end
 * card's address. `line` is the caption's index (the address is the last). */
export function voiceScript() {
  return [...CAPTIONS, END_CARD.url].flatMap((line, li) => line.split(' ').map((word) => ({ line: li, word, say: VOICE.say[word] ?? word })));
}
/** The take's words for one line, checked against the caption they are for. */
function spokenLine(line, texts) {
  if (!TAKE) throw new Error('edit: there is no voice take — run "node unaware-hook-01/voice.mjs" (it needs ELEVENLABS_API_KEY)');
  const words = TAKE.words.map((w, i) => ({ ...w, index: i })).filter((w) => w.line === line);
  if (words.map((w) => w.word).join(' ') !== texts.join(' ')) {
    throw new Error(`edit: the voice take says "${words.map((w) => w.word).join(' ')}" for line ${line + 1}, the edit shows "${texts.join(' ')}" — make a new take`);
  }
  return words;
}
/** The piece of the take that holds words a..b (indices into the take): from a
 * breath before the first to the tail of the last, never into a neighbour. */
function slice(a, b) {
  const w = TAKE.words;
  const from = Math.max(w[a].start - 0.06, a > 0 ? (w[a - 1].end + w[a].start) / 2 : 0);
  const to = Math.min(w[b].end + 0.1, b < w.length - 1 ? (w[b].end + w[b + 1].start) / 2 : TAKE.seconds);
  return { from, to };
}

/** A clip's caption as words — { text, accent, at, line, page, sfx, start, end }
 * (`at` in frames after the cut, `start`/`end` the take's seconds) — with its
 * pages — { y, lines, from, to } — and the sentences the voice says. */
export function caption(clip) {
  const words = [];
  const pages = [];
  clip.caption.pages.forEach((page, pi) => {
    const first = words.length;
    page.lines.forEach((line, li) => {
      for (const item of line) {
        const word = typeof item === 'string' ? { w: item } : item;
        words.push({ text: word.w, accent: !!word.accent, at: word.at ?? null, line: li, page: pi, sfx: word.sfx ?? null });
      }
    });
    pages.push({ y: page.y, lines: page.lines.length, first, to: page.until ?? null });
  });
  const spoken = spokenLine(CLIPS.indexOf(clip), words.map((w) => w.text));
  const sentences = [];
  let a = 0;
  words.forEach((word, b) => {
    if (!/[.!?]$/.test(word.text) && b < words.length - 1) return;
    const anchors = words.slice(a, b + 1).map((w, i) => (w.at === null ? -1 : a + i)).filter((i) => i >= 0);
    const said = words.slice(a, b + 1).map((w) => w.text).join(' ');
    if (anchors.length !== 1) throw new Error(`edit: "${said}" in ${clip.file} needs exactly one word with \`at\`; it has ${anchors.length}`);
    const k = anchors[0];
    const anchorAt = words[k].at;
    for (let i = a; i <= b; i++) {
      words[i].at = Math.round(anchorAt + (spoken[i].start - spoken[k].start) * FPS);
      words[i].start = spoken[i].start;
      words[i].end = spoken[i].end;
    }
    const cut = slice(spoken[a].index, spoken[b].index);
    // `at`: the clip's frame (a fraction) on which the slice starts playing.
    sentences.push({ text: said, ...cut, sound: [spoken[a].start, spoken[b].end], at: anchorAt - (spoken[k].start - cut.from) * FPS });
    a = b + 1;
  });
  words.forEach((w, i) => {
    if (w.at < 1 || w.at > clip.frames - 4 || (i > 0 && w.at <= words[i - 1].at)) {
      throw new Error(`edit: in ${clip.file} the voice puts "${w.text}" on frame ${w.at} — outside the clip (${clip.frames} frames) or not after "${words[i - 1]?.text ?? 'the cut'}"; move the sentence's \`at\``);
    }
  });
  pages.forEach((page) => { page.from = words[page.first].at; delete page.first; });
  pages.forEach((page, pi) => { page.to ??= pages[pi + 1]?.from ?? clip.frames; });
  return Object.assign(words, { pages, sentences });
}
export function timeline() {
  const segments = [];
  const voice = [];
  let from = 0;
  CLIPS.forEach((clip, i) => {
    const words = caption(clip);
    segments.push({ kind: 'clip', index: i, clip, from, to: from + clip.frames, words, pages: words.pages, marks: clip.marks ?? [] });
    for (const s of words.sentences) voice.push({ text: s.text, from: s.from, to: s.to, sound: s.sound, film: (from + s.at) / FPS });
    from += clip.frames;
  });
  segments.push({ kind: 'end', from, to: from + END.frames });
  // The end card: the voice says the address.
  const [address] = spokenLine(CLIPS.length, [END_CARD.url]);
  const cut = slice(address.index, address.index);
  voice.push({ text: address.say, from: cut.from, to: cut.to, sound: [address.start, address.end], film: (from + END.voiceAt) / FPS - (address.start - cut.from) });
  const frames = from + END.frames;
  // Where each piece is heard in the film: `says` is the speech itself, without
  // the breath kept either side of it. A pause of 0.15 s at least between two
  // sentences, and the last word out before the film loops.
  voice.forEach((s, i) => {
    s.says = [s.film + s.sound[0] - s.from, s.film + s.sound[1] - s.from];
    if (s.film < 0 || s.says[1] > frames / FPS - 0.05 || (i > 0 && s.says[0] < voice[i - 1].says[1] + 0.15)) {
      throw new Error(`edit: the voice's "${s.text}" would be said ${s.says[0].toFixed(2)}–${s.says[1].toFixed(2)} s — too close to the sentence before it (ends ${voice[i - 1]?.says[1].toFixed(2)} s) or past the end of the film (${(frames / FPS).toFixed(2)} s)`);
    }
  });
  return { segments, frames, cuts: segments.slice(1).map((s) => s.from), voice };
}
