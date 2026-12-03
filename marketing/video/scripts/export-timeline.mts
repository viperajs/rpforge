// Writes build/timeline.json for scripts/audio.py: the same timeline the
// composition draws (src/lib/timeline.ts) and the sound cues of its beats
// (src/lib/beats.ts), so picture and sound are timed by one function.
//   node scripts/export-timeline.ts
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { buildTimeline } from '../src/lib/timeline.ts';
import { FPS, CAPTION_CHARS } from '../src/lib/format.ts';
import { beats, cues } from '../src/lib/beats.ts';

const here = new URL('..', import.meta.url).pathname;
const script = JSON.parse(readFileSync(`${here}src/data/vo-script.json`, 'utf8'));
const vo = JSON.parse(readFileSync(`${here}src/data/vo-alignment.json`, 'utf8'));
const tl = buildTimeline(script.chapters, vo.alignment, FPS, CAPTION_CHARS.portrait);
mkdirSync(`${here}build`, { recursive: true });
writeFileSync(`${here}build/timeline.json`, JSON.stringify({
  fps: tl.fps,
  total: tl.total,
  seconds: tl.total / tl.fps,
  voice: { name: vo.voice_name, file: 'public/audio/vo.mp3', placeholder: vo.voice === 'placeholder' },
  chapters: tl.chapters.map(({ id, from, duration, voStart, voEnd }) => ({ id, from, duration, voStart, voEnd })),
  segments: tl.segments,
  cues: cues(tl),
  // The moments the score is built around (video frames).
  marks: (() => {
    const B = beats(tl);
    return {
      problem_clash: B.problem.clash, problem_end: B.problem.end,
      reveal_raise: B.reveal.raise, reveal_hit: B.reveal.hit, reveal_word: B.reveal.word,
      build: B.build.composer - 3, fix_broken: B.fix.broken, end: B.end.logo - 2,
      end_hit: B.end.hit,
    };
  })(),
}, null, 1));
for (const c of tl.chapters) console.log(c.id.padEnd(11), (c.from / FPS).toFixed(2).padStart(6), (c.duration / FPS).toFixed(2).padStart(6));
console.log('total', (tl.total / FPS).toFixed(2), 's');
