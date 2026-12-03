// The video's clock, worked out from the voice-over alone: where each chapter
// starts, when each word is said, the captions, the mouth shape on every
// frame, and the audio segments the mix places. Pure: the composition calls it
// with the JSON it imports, scripts/export-timeline.ts with the same files, so
// a new take (scripts/vo.py) re-times everything, picture and sound.

export interface Alignment {
  characters: string[];
  character_start_times_seconds: number[];
  character_end_times_seconds: number[];
}

export interface ScriptChapter {
  id: string;
  title: string;
  text: string;
}

export interface Word {
  /** As written in the script, punctuation included. */
  text: string;
  /** Lowercase, punctuation stripped: what anchors match. */
  key: string;
  chapter: number;
  /** Video frames. */
  start: number;
  end: number;
  /** Seconds in the voice-over file. */
  aStart: number;
  aEnd: number;
  /** Character range in the script text. */
  from: number;
  to: number;
}

export interface Chapter {
  id: string;
  title: string;
  index: number;
  /** First frame and length of the chapter on screen. */
  from: number;
  duration: number;
  /** Frames: when the voice starts and stops in this chapter. */
  voStart: number;
  voEnd: number;
  words: Word[];
}

/** A piece of the voice-over file and where it plays in the video. */
export interface Segment {
  chapter: string;
  audioFrom: number;
  audioTo: number;
  at: number; // seconds in the video
}

export interface CaptionGroup {
  chapter: number;
  words: Word[];
  start: number;
  end: number;
}

export interface Timeline {
  fps: number;
  total: number;
  chapters: Chapter[];
  words: Word[];
  segments: Segment[];
  captions: CaptionGroup[];
  /** One viseme letter per frame (see VISEMES). */
  mouth: string;
}

/** Seconds of picture before a chapter's first word and after its last. */
const LEAD: Record<string, number> = {
  problem: 1.0, reveal: 1.15, build: 0.4, screenshot: 0.35, fix: 0.35,
  convert: 0.3, trust: 0.35, checker: 0.35, end: 0.35,
};
const TAIL: Record<string, number> = {
  problem: 0.3, reveal: 0.6, build: 0.4, screenshot: 1.0, fix: 0.8,
  convert: 0.9, trust: 0.6, checker: 0.9, end: 2.8,
};
/** Audio kept before a chapter's first word (a breath) and after its last. */
const PRE_ROLL = 0.06;
const POST_ROLL = 0.18;

const PUNCT = /[.,?!:;"'()]/g;
const isPunct = (c: string) => /[.,?!:;"'()]/.test(c);
export const keyOf = (text: string) => text.toLowerCase().replace(PUNCT, '').replace(/’/g, "'");

export function buildTimeline(chapters: ScriptChapter[], alignment: Alignment, fps: number,
  captionChars: number): Timeline {
  const text = alignment.characters.join('');
  const starts = alignment.character_start_times_seconds;
  const ends = alignment.character_end_times_seconds;
  const joined = chapters.map((c) => c.text.trim()).join(' ');
  if (joined !== text) throw new Error('vo-alignment.json is not a take of vo-script.json: run scripts/vo.py');

  // Words of the script with their times in the voice-over.
  const raw: { text: string; from: number; to: number; chapter: number; aStart: number; aEnd: number }[] = [];
  let offset = 0;
  chapters.forEach((ch, ci) => {
    const body = ch.text.trim();
    const re = /\S+/g;
    let m: RegExpExecArray | null;
    while ((m = re.exec(body))) {
      const from = offset + m.index;
      const to = from + m[0].length;
      // A word's sound: its first letter's start to its last letter's end.
      let a = from;
      while (a < to - 1 && isPunct(text[a])) a++;
      let b = to - 1;
      while (b > a && isPunct(text[b])) b--;
      raw.push({ text: m[0], from, to, chapter: ci, aStart: starts[a], aEnd: Math.max(ends[b], starts[a] + 0.04) });
    }
    offset += body.length + 1;
  });

  const out: Chapter[] = [];
  const segments: Segment[] = [];
  const words: Word[] = [];
  let cursor = 0; // seconds
  chapters.forEach((ch, ci) => {
    const own = raw.filter((w) => w.chapter === ci);
    const first = own[0].aStart;
    const last = own[own.length - 1].aEnd;
    const prevLast = ci > 0 ? raw.filter((w) => w.chapter === ci - 1).slice(-1)[0].aEnd : -Infinity;
    const next = ci + 1 < chapters.length ? raw.find((w) => w.chapter === ci + 1)!.aStart : Infinity;
    const lead = LEAD[ch.id] ?? 0.4;
    const tail = TAIL[ch.id] ?? 0.4;
    const voAt = cursor + lead; // video seconds of the first word
    const audioFrom = Math.max(first - PRE_ROLL, (prevLast + first) / 2, 0);
    const audioTo = Math.min(last + POST_ROLL, (last + next) / 2);
    segments.push({ chapter: ch.id, audioFrom, audioTo, at: voAt - (first - audioFrom) });
    const chWords: Word[] = own.map((w) => ({
      text: w.text,
      key: keyOf(w.text),
      chapter: ci,
      aStart: w.aStart,
      aEnd: w.aEnd,
      from: w.from,
      to: w.to,
      start: Math.round((voAt + (w.aStart - first)) * fps),
      end: Math.round((voAt + (w.aEnd - first)) * fps),
    }));
    words.push(...chWords);
    const seconds = lead + (last - first) + tail;
    out.push({
      id: ch.id,
      title: ch.title,
      index: ci,
      from: Math.round(cursor * fps),
      duration: 0, // set below from the next chapter's start, so there are no gaps
      voStart: chWords[0].start,
      voEnd: chWords[chWords.length - 1].end,
      words: chWords,
    });
    cursor += seconds;
  });
  const total = Math.round(cursor * fps);
  out.forEach((c, i) => { c.duration = (i + 1 < out.length ? out[i + 1].from : total) - c.from; });

  return {
    fps,
    total,
    chapters: out,
    words,
    segments,
    captions: captionGroups(out, captionChars, fps),
    mouth: mouthTrack(out, alignment, fps, total),
  };
}

/** Lines of the captions: a few words at a time, broken at punctuation. */
function captionGroups(chapters: Chapter[], maxChars: number, fps: number): CaptionGroup[] {
  const groups: CaptionGroup[] = [];
  for (const ch of chapters) {
    let cur: Word[] = [];
    const flush = () => { if (cur.length) groups.push({ chapter: ch.index, words: cur, start: 0, end: 0 }); cur = []; };
    for (const w of ch.words) {
      const len = cur.reduce((n, x) => n + x.text.length + 1, 0);
      if (cur.length && len + w.text.length > maxChars) flush();
      cur.push(w);
      const lenAfter = len + w.text.length;
      if (/[.?!:]$/.test(w.text)) flush();
      else if (/,$/.test(w.text) && lenAfter > maxChars * 0.55) flush();
    }
    flush();
  }
  // A line arrives a moment before its first word and stays until the next.
  groups.forEach((g, i) => {
    g.start = g.words[0].start - Math.round(0.1 * fps);
    const nextStart = i + 1 < groups.length && groups[i + 1].chapter === g.chapter
      ? groups[i + 1].words[0].start - Math.round(0.1 * fps)
      : Infinity;
    g.end = Math.min(g.words[g.words.length - 1].end + Math.round(0.55 * fps), nextStart);
  });
  return groups;
}

/** Mouth shapes: X rest, A open, E wide, O round, M closed lips, F lip on teeth, L slightly open. */
export const VISEMES = 'XAEOMFL';

function visemeOf(ch: string, next: string): string {
  const c = ch.toLowerCase();
  if ('a'.includes(c)) return 'A';
  if ('i'.includes(c)) return next === 'e' || next === ' ' ? 'A' : 'E';
  if ('ey'.includes(c)) return 'E';
  if ('ouwq'.includes(c)) return 'O';
  if ('mbp'.includes(c)) return 'M';
  if ('fv'.includes(c)) return 'F';
  if (/[a-z0-9]/.test(c)) return 'L';
  return 'X';
}

function mouthTrack(chapters: Chapter[], alignment: Alignment, fps: number, total: number): string {
  const chars = alignment.characters;
  const starts = alignment.character_start_times_seconds;
  const ends = alignment.character_end_times_seconds;
  const frames: string[] = new Array(total).fill('X');
  for (const ch of chapters) {
    const first = ch.words[0];
    const last = ch.words[ch.words.length - 1];
    const offset = first.start / fps - first.aStart; // video = audio + offset
    for (let f = Math.max(0, first.start - 1); f <= Math.min(total - 1, last.end); f++) {
      // The middle of the frame, in the voice-over's time; the mouth leads the
      // sound by a frame, as animators do.
      const t = (f + 1.5) / fps - offset;
      let lo = first.from, hi = last.to - 1;
      if (t < starts[lo] || t > ends[hi]) continue;
      while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (starts[mid] <= t) lo = mid; else hi = mid - 1;
      }
      frames[f] = t <= ends[lo] + 0.02 ? visemeOf(chars[lo], chars[lo + 1] ?? ' ') : 'X';
    }
  }
  // One-frame flickers between two equal shapes read as noise.
  for (let f = 1; f < total - 1; f++) {
    if (frames[f - 1] === frames[f + 1] && frames[f] !== frames[f - 1]) frames[f] = frames[f - 1];
  }
  return frames.join('');
}

/** The frame a word of a chapter starts on. `key` is the word lowercased
 * without punctuation; `nth` picks a later one when it repeats. */
export function at(tl: Timeline, chapterId: string, key: string, nth = 0): number {
  const ch = chapter(tl, chapterId);
  const hits = ch.words.filter((w) => w.key === key);
  if (!hits[nth]) throw new Error(`no word "${key}" (#${nth}) in chapter ${chapterId}`);
  return hits[nth].start;
}

/** The frame a word of a chapter ends on. */
export function until(tl: Timeline, chapterId: string, key: string, nth = 0): number {
  const ch = chapter(tl, chapterId);
  const hits = ch.words.filter((w) => w.key === key);
  if (!hits[nth]) throw new Error(`no word "${key}" (#${nth}) in chapter ${chapterId}`);
  return hits[nth].end;
}

export function chapter(tl: Timeline, id: string): Chapter {
  const ch = tl.chapters.find((c) => c.id === id);
  if (!ch) throw new Error(`no chapter ${id}`);
  return ch;
}
