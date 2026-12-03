// What every scene shares: its props, a placed block of the site's UI with
// an entrance, and the chapter title that slams in and parks as an eyebrow.
import type { CSSProperties, ReactNode } from 'react';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';
import type { Chapter, Timeline } from '../lib/timeline';
import { clamp, pop, ramp } from '../lib/anim';
import { interpolate } from 'remotion';
import { UI } from '../components/ui';

export interface SceneProps {
  /** The video's frame (not the shot's). */
  frame: number;
  tl: Timeline;
  B: Beats;
  L: Layout;
  ch: Chapter;
}

/** A block of the site's UI at (x, y), `w` video pixels wide, drawn at the
 * cut's UI scale. `at` is the frame it springs in; `out` the frame it leaves. */
export function Place({ frame, at, out, x, y, w, scale, children, from = 'below', style, origin = 'center top', fps = 30 }: {
  frame: number; at: number; out?: number; x: number; y: number; w: number; scale: number;
  children: ReactNode; from?: 'below' | 'above' | 'left' | 'right' | 'zoom'; style?: CSSProperties; origin?: string; fps?: number;
}) {
  if (frame < at - 1) return null;
  const k = pop(frame, at, fps, { damping: 13, stiffness: 190, mass: 0.85 });
  const o = out === undefined ? 0 : ramp(frame, out, out + 9);
  if (o >= 1) return null;
  const d = 90;
  const off = {
    below: [0, d], above: [0, -d], left: [-d * 1.6, 0], right: [d * 1.6, 0], zoom: [0, 0],
  }[from];
  const tx = off[0] * (1 - k) + (from === 'left' ? -1 : 1) * 0 * o;
  const ty = off[1] * (1 - k) - o * 40;
  const s = (from === 'zoom' ? 0.6 + 0.4 * k : 0.94 + 0.06 * k) * (1 - 0.06 * o);
  return (
    <div style={{
      position: 'absolute', left: x, top: y, width: w,
      transform: `translate(${tx}px, ${ty}px) scale(${s})`, transformOrigin: origin,
      opacity: Math.min(1, k * 1.6) * (1 - o), ...style,
    }}>
      <UI width={w / scale} scale={scale}>{children}</UI>
    </div>
  );
}

/** The chapter's title: slams in big as the camera arrives, then shrinks to
 * the site's eyebrow at the top of the stage for the rest of the chapter. */
export function ChapterTitle({ frame, from, title, L }: { frame: number; from: number; title: string; L: Layout }) {
  const t = frame - from;
  if (t < -6) return null;
  const slam = pop(frame, from - 4, L.fps, { damping: 12, stiffness: 230, mass: 0.8 });
  const park = ramp(frame, from + 13, from + 25);
  const bigSize = L.portrait ? 104 : 112;
  const cx = L.width / 2;
  const cy = L.portrait ? 760 : 470;
  const ex = L.safe.side + 4;
  const ey = L.portrait ? 236 : 54;
  const bigOpacity = Math.min(1, slam * 1.5) * (1 - park);
  const eyebrowOpacity = interpolate(park, [0.55, 1], [0, 1], clamp);
  return (
    <>
      {/* While the title is big the scene behind it dims, so it reads over the UI coming in. */}
      {bigOpacity > 0.01 && (
        <div style={{
          position: 'absolute', inset: 0, pointerEvents: 'none', opacity: bigOpacity * (1 - park) * 0.85,
          background: `radial-gradient(ellipse 80% 30% at 50% ${(cy / L.height) * 100}%, rgba(7,7,11,0.95), rgba(7,7,11,0.55) 70%, rgba(7,7,11,0.35))`,
        }} />
      )}
      {bigOpacity > 0.01 && (
        <div style={{
          position: 'absolute', left: cx + (ex - cx) * park, top: cy + (ey - cy) * park,
          transform: `translate(${-50 * (1 - park)}%, -50%) scale(${(1.35 - 0.35 * slam) * (1 - 0.7 * park)})`,
          transformOrigin: 'left center',
          opacity: bigOpacity,
          fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 800, fontSize: bigSize, letterSpacing: '-0.035em',
          color: '#f0f0f5', whiteSpace: 'nowrap', lineHeight: 1,
          textShadow: '0 10px 40px rgba(0,0,0,0.8), 0 0 60px rgba(249,115,22,0.35)',
          filter: slam < 0.9 ? `blur(${(1 - slam) * 10}px)` : undefined,
        }}>
          {title}
          <div style={{ height: 10, marginTop: 14, borderRadius: 6, width: `${100 * Math.min(1, slam)}%`, background: 'linear-gradient(90deg, #f97316, #ef4444)' }} />
        </div>
      )}
      {eyebrowOpacity > 0 && (
        <div className="eyebrow" style={{
          position: 'absolute', left: ex, top: ey, opacity: eyebrowOpacity,
          fontSize: L.portrait ? 30 : 26, transformOrigin: 'left top',
        }}>
          {title}
        </div>
      )}
    </>
  );
}

/** A window that is not RP Forge's: the player's own server console and
 * editor in the opening chapter. Plain and dark, so nothing reads as the site. */
export function Window({ title, children, style, tone = 'neutral' }: {
  title: ReactNode; children: ReactNode; style?: CSSProperties; tone?: 'neutral' | 'bad';
}) {
  const bad = tone === 'bad';
  return (
    <div style={{
      borderRadius: 18, overflow: 'hidden', background: '#0c0c11',
      border: `2px solid ${bad ? 'rgba(239,68,68,0.7)' : 'rgba(255,255,255,0.1)'}`,
      boxShadow: bad ? '0 0 0 6px rgba(239,68,68,0.12), 0 30px 80px -20px rgba(239,68,68,0.45)' : '0 30px 80px -30px rgba(0,0,0,0.9)',
      ...style,
    }}>
      <div style={{
        display: 'flex', alignItems: 'center', gap: 12, padding: '14px 20px',
        background: '#14141b', borderBottom: '1px solid rgba(255,255,255,0.07)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: 27, color: '#a1a1aa',
      }}>
        <span style={{ display: 'flex', gap: 8 }}>
          {['#3f3f46', '#3f3f46', '#3f3f46'].map((c, i) => <span key={i} style={{ width: 15, height: 15, borderRadius: 8, background: c }} />)}
        </span>
        {title}
      </div>
      {children}
    </div>
  );
}
