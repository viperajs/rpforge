// Kinetic captions: the voice's own words, one at a time, on its clock. Each
// word springs in when it is said; the one being said glows in the brand
// gradient. They live in a band under TikTok's top bar, always in the clear.
import { clamp, seg, spring } from '../lib/math';
import { F, FPS, GRADIENT, W } from '../theme';
import { CUT, WORDS, type Word } from '../timing';

// How the script's lines break on screen: words per row, page by page. The
// timing comes from the take; only the grouping is fixed here.
const PAGES: { line: string; rows: number[] }[] = [
  { line: 'hook', rows: [4, 4] },
  { line: 'describe', rows: [3, 2] },
  { line: 'describe', rows: [4, 3] },
  { line: 'fix', rows: [2] },
  { line: 'fix', rows: [3, 3] },
  { line: 'convert', rows: [3] },
  { line: 'convert', rows: [1] },
];

type Page = { rows: Word[][]; start: number; end: number; size: number };
const pages: Page[] = (() => {
  const used: Record<string, number> = {};
  const out: Page[] = PAGES.map((p) => {
    const mine = WORDS.filter((w) => w.line === p.line);
    const rows = p.rows.map((n) => {
      const from = used[p.line] ?? 0;
      used[p.line] = from + n;
      return mine.slice(from, from + n);
    });
    const flat = rows.flat();
    const longest = Math.max(...rows.map((r) => r.map((w) => w.text).join(' ').length));
    return {
      rows,
      start: flat[0].start * FPS - 1,
      end: flat[flat.length - 1].end * FPS + 16,
      size: Math.min(96, 930 / (longest * 0.56)),
    };
  });
  // A page has gone before the next one starts.
  out.forEach((p, i) => { if (out[i + 1]) p.end = Math.min(p.end, out[i + 1].start - 4); });
  // …and the last one before the mascot leaps through its band to the end card,
  // whose address is its own caption.
  out[out.length - 1].end = Math.min(out[out.length - 1].end, CUT.end - 11);
  return out;
})();

export const CAPTION_TOP = 236;
export const CAPTION_BOTTOM = 446;

export function Captions({ f }: { f: number }) {
  const page = pages.find((p) => f >= p.start && f < p.end + 3);
  if (!page) return null;
  const leaving = seg(f, page.end, page.end + 3);
  const flat = page.rows.flat();
  const active = [...flat].reverse().find((w) => f >= w.start * FPS);
  const lineH = page.size * 1.13;
  const height = page.rows.length * lineH;
  const top = (CAPTION_TOP + CAPTION_BOTTOM) / 2 - height / 2;
  return (
    <div style={{
      position: 'absolute', left: 0, top, width: W, height, opacity: 1 - leaving,
      transform: `translateY(${-leaving * 26}px) scale(${1 - leaving * 0.04})`,
      fontFamily: F.display, fontWeight: 800, fontSize: page.size, lineHeight: `${lineH}px`, letterSpacing: '-0.025em',
      color: '#fff', textAlign: 'center', filter: 'drop-shadow(0 8px 22px rgba(0,0,0,0.85))',
    }}>
      {page.rows.map((row, r) => (
        <div key={r} style={{ display: 'flex', justifyContent: 'center', gap: page.size * 0.27, whiteSpace: 'nowrap' }}>
          {row.map((w, i) => {
            const t = f - w.start * FPS;
            const s = spring(t, 11, 0.44);
            const on = w === active && f < w.end * FPS + 7;
            const lit = on ? clamp(1 - seg(f, w.end * FPS + 2, w.end * FPS + 7)) : 0;
            return (
              <span key={i} style={{
                display: 'inline-block', opacity: clamp(t / 1.5),
                transform: `translateY(${(1 - s) * 34}px) scale(${0.55 + 0.45 * s + 0.05 * lit}) rotate(${(1 - s) * (i % 2 ? 5 : -5)}deg)`,
                transformOrigin: '50% 80%',
              }}>
                <span style={{ position: 'relative', display: 'inline-block' }}>
                  {w.text}
                  <span style={{
                    position: 'absolute', inset: 0, opacity: lit, background: GRADIENT, WebkitBackgroundClip: 'text',
                    backgroundClip: 'text', WebkitTextFillColor: 'transparent', color: 'transparent',
                    filter: 'drop-shadow(0 0 18px rgba(249,115,22,0.55))',
                  }}>
                    {w.text}
                  </span>
                </span>
              </span>
            );
          })}
        </div>
      ))}
    </div>
  );
}
