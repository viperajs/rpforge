// Sparks, flashes and the kinetic captions.
import { pop, rand } from '../lib/anim';
import type { CaptionGroup, Timeline } from '../lib/timeline';

/** A burst of forge sparks from (x, y) at frame `at`: streaks that fly out,
 * fall, cool from white to red and go out. */
export function Sparks({ frame, at, x, y, count = 26, power = 1, seed = 1, spread = 1, up = 0.35 }: {
  frame: number; at: number; x: number; y: number; count?: number; power?: number; seed?: number;
  /** 1 = all round, smaller = a fan upwards. */
  spread?: number;
  /** How much the fan leans up. */
  up?: number;
}) {
  const t = frame - at;
  if (t < 0 || t > 40) return null;
  const items = Array.from({ length: count }, (_, i) => {
    const a = (rand(seed * 31 + i) - 0.5) * Math.PI * 2 * spread - Math.PI / 2 * (spread < 1 ? 1 : 0);
    const v = (9 + rand(seed * 17 + i * 3) * 22) * power;
    const life = 14 + rand(seed + i * 7) * 22;
    if (t > life) return null;
    const vx = Math.cos(a) * v;
    const vy = Math.sin(a) * v - up * v;
    const g = 1.1;
    const px = (tt: number) => x + vx * tt * (1 - tt / 90);
    const py = (tt: number) => y + vy * tt + 0.5 * g * tt * tt;
    const k = t / life;
    const color = k < 0.25 ? '#fff4d6' : k < 0.55 ? '#ffb347' : k < 0.8 ? '#f97316' : '#d9381e';
    return (
      <line key={i} x1={px(t)} y1={py(t)} x2={px(Math.max(0, t - 2.2))} y2={py(Math.max(0, t - 2.2))}
        stroke={color} strokeWidth={(3.2 - k * 2) * Math.max(0.6, power)} strokeLinecap="round" opacity={1 - k * 0.6} />
    );
  });
  return (
    <svg style={{ position: 'absolute', inset: 0, overflow: 'visible', pointerEvents: 'none' }} width="100%" height="100%">
      {t < 5 && <circle cx={x} cy={y} r={(18 + t * 14) * power} fill="#ffd9a0" opacity={(1 - t / 5) * 0.55} />}
      {items}
    </svg>
  );
}

/** A soft full-frame flash. */
export function Flash({ frame, at, color = '#ffb347', strength = 0.35, frames = 8, origin, radius = 520 }: {
  frame: number; at: number; color?: string; strength?: number; frames?: number;
  /** A flash around one point (a struck button) instead of the whole screen. */
  origin?: { x: number; y: number }; radius?: number;
}) {
  const t = frame - at;
  if (t < 0 || t > frames) return null;
  const background = origin ? `radial-gradient(circle at ${origin.x}px ${origin.y}px, ${color}, transparent ${radius}px)` : color;
  return <div style={{ position: 'absolute', inset: 0, background, opacity: strength * (1 - t / frames), mixBlendMode: 'screen' }} />;
}

const KEYWORDS = new Set([
  'fivem', 'esx', 'qbcore', 'qbox', 'standalone', 'rp', 'forge', 'free', 'plan', 'diff', 'convert',
  'checked', 'dont', 'pay', 'never', 'expire', 'script', 'checker', 'rpforgeco', 'screenshot', 'errors',
  'broken', 'fix', 'whole', 'resource', 'ui', 'credit',
]);

/** Captions: a few words at a time. A line arrives whole, its words dim, and
 * each word comes up to full as it is said (orange while it is said; the key
 * words stay orange), so a short last word is never a one-frame flash. A line
 * that runs straight into the next is cut to it; one followed by a pause rises
 * and fades. A line ends at a full stop, so the stop itself is left off
 * ("rpforge.co." would read as the address). */
export function Captions({ frame, tl, x, y, size, maxWidth }: { frame: number; tl: Timeline; x: number; y: number; size: number; maxWidth: number }) {
  const i = tl.captions.findIndex((g) => frame >= g.start && frame < g.end);
  if (i < 0) return null;
  const group: CaptionGroup = tl.captions[i];
  const prev: CaptionGroup | undefined = tl.captions[i - 1];
  const next: CaptionGroup | undefined = tl.captions[i + 1];
  const cutIn = prev !== undefined && prev.end >= group.start;
  const cutOut = next !== undefined && next.start <= group.end;
  const arrive = cutIn ? 1 : Math.min(1, (frame - group.start + 1) / 4);
  const out = cutOut ? 0 : Math.max(0, Math.min(1, (frame - (group.end - 5)) / 5));
  return (
    <div style={{
      position: 'absolute', left: x, top: y,
      transform: `translate(-50%, -50%) translateY(${(1 - arrive) * 14 - out * 18}px)`,
      width: maxWidth, textAlign: 'center', opacity: arrive * (1 - out),
      fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 800, fontSize: size, lineHeight: 1.12,
      letterSpacing: '-0.02em', color: '#f0f0f5',
    }}>
      {group.words.map((w, j) => {
        const said = frame >= w.start - 1;
        const k = said ? pop(frame, w.start - 1, tl.fps, { damping: 12, stiffness: 260 }) : 0;
        const speaking = said && frame <= w.end + 1;
        const key = KEYWORDS.has(w.key);
        return (
          <span key={j} style={{
            display: 'inline-block', marginRight: '0.26em',
            opacity: 0.34 + 0.66 * Math.min(1, k),
            transform: `translateY(${(1 - Math.min(1, k)) * 0.08}em) scale(${0.95 + 0.05 * k + (speaking ? 0.04 : 0)})`,
            color: speaking || key ? '#ff8a3d' : '#f0f0f5',
            textShadow: '0 4px 18px rgba(0,0,0,0.85), 0 0 2px rgba(0,0,0,0.9)',
          }}>{w.text.replace(/(?<!\.)\.$/, '')}</span>
        );
      })}
    </div>
  );
}

/** The dark band behind the captions, so they read over anything. */
export function CaptionBand({ y, height, opacity = 1 }: { y: number; height: number; opacity?: number }) {
  return (
    <div style={{
      position: 'absolute', left: 0, right: 0, top: y - height / 2, height, opacity,
      background: 'linear-gradient(to bottom, transparent 0%, rgba(7,7,11,0.78) 30%, rgba(7,7,11,0.78) 70%, transparent 100%)',
    }} />
  );
}
