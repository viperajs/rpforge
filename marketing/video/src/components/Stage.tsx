// The world every chapter plays in: the forge's dark room, a perspective
// floor, embers rising at two depths (parallax), and the camera that whips,
// zooms and tilts between chapters with a directional motion blur.
import type { CSSProperties, ReactNode } from 'react';
import { useVideoConfig } from 'remotion';
import { clamp, rand, ramp } from '../lib/anim';
import { interpolate, Easing } from 'remotion';

export function Background({ frame, heat = 0, tint = 0, pan = 0 }: { frame: number; heat?: number; tint?: number; pan?: number }) {
  const { width, height } = useVideoConfig();
  const portrait = height > width;
  const embers = Array.from({ length: portrait ? 46 : 54 }, (_, i) => i);
  const glow = 0.16 + heat * 0.22;
  return (
    <div style={{ position: 'absolute', inset: 0, background: '#07070b', overflow: 'hidden' }}>
      <div style={{
        position: 'absolute', inset: 0,
        background: `radial-gradient(ellipse 70% 45% at 50% ${portrait ? 92 : 98}%, rgba(249,115,22,${glow}) 0%, rgba(239,68,68,${glow * 0.35}) 35%, transparent 70%),
          radial-gradient(ellipse 50% 35% at ${85 - pan * 0.01}% 8%, rgba(${tint > 0 ? '239,68,68' : '249,115,22'},${0.07 + tint * 0.12}) 0%, transparent 70%)`,
      }} />
      {/* The floor: a grid laid down in perspective, drifting with the camera. */}
      <div style={{ position: 'absolute', left: '-50%', right: '-50%', bottom: 0, height: portrait ? '46%' : '58%', perspective: 900, perspectiveOrigin: '50% 0%' }}>
        <div style={{
          position: 'absolute', inset: 0,
          transform: `rotateX(72deg) translateY(${(frame * 0.6) % 80}px) translateX(${-pan * 0.25}px)`,
          transformOrigin: '50% 0%',
          backgroundImage: 'linear-gradient(rgba(249,115,22,0.16) 1.5px, transparent 1.5px), linear-gradient(90deg, rgba(249,115,22,0.16) 1.5px, transparent 1.5px)',
          backgroundSize: '80px 80px',
          maskImage: 'linear-gradient(to bottom, transparent 0%, black 40%, black 100%)',
          WebkitMaskImage: 'linear-gradient(to bottom, transparent 0%, black 30%, black 100%)',
          height: '220%',
          opacity: 0.55,
        }} />
      </div>
      {embers.map((i) => {
        const far = i % 3 !== 0;
        const speed = far ? 0.9 + rand(i) * 0.7 : 2 + rand(i) * 1.5;
        const life = height + 200;
        const y = height + 60 - ((frame * speed + rand(i + 9) * life) % life);
        const x = ((rand(i + 2) * width + Math.sin((frame + i * 40) / 40) * 18 - pan * (far ? 0.18 : 0.45)) % width + width) % width;
        const size = far ? 2 + rand(i + 4) * 2.5 : 4 + rand(i + 5) * 4;
        const flicker = 0.4 + 0.6 * Math.abs(Math.sin((frame + i * 17) / (6 + rand(i) * 8)));
        return (
          <div key={i} style={{
            position: 'absolute', left: x, top: y, width: size, height: size, borderRadius: '50%',
            background: far ? '#f97316' : '#ffb347',
            opacity: (far ? 0.35 : 0.65) * flicker * Math.min(1, (height - y) / 500 + 0.2),
            boxShadow: far ? 'none' : `0 0 ${size * 3}px rgba(249,115,22,0.8)`,
          }} />
        );
      })}
      <div style={{ position: 'absolute', inset: 0, background: 'radial-gradient(ellipse 90% 80% at 50% 50%, transparent 55%, rgba(0,0,0,0.55) 100%)' }} />
    </div>
  );
}

export type Move = 'whipLeft' | 'whipRight' | 'whipUp' | 'zoomIn' | 'zoomOut' | 'fade' | 'none' | 'collapse';

/** How long the camera takes to move between two chapters, in frames. Scenes
 * start this many frames before their chapter and end this many after. */
export const OVERLAP = 7;

/** One chapter's shot: the camera's move in and out, a slow 2.5D drift in
 * between, and a motion blur along the move while it is fast. */
export function Shot({ frame, enter, exit, duration, drift, children, style }: {
  /** Frames since the shot began (OVERLAP before its chapter). */
  frame: number;
  enter: Move;
  exit: Move;
  /** Frames of the chapter itself (the Sequence adds OVERLAP on both sides). */
  duration: number;
  drift?: { rx?: [number, number]; ry?: [number, number]; scale?: [number, number] };
  children: ReactNode;
  style?: CSSProperties;
}) {
  const { width, height } = useVideoConfig();
  const T = OVERLAP * 2;
  const total = duration + T;
  const inK = ramp(frame, 0, T, Easing.bezier(0.2, 0.7, 0.1, 1));
  const outK = ramp(frame, total - T, total, Easing.bezier(0.7, 0, 0.9, 0.3));
  const ease = (f: number, a: number, b: number) => interpolate(f, [a, b], [0, 1], clamp);
  const life = ease(frame, OVERLAP, OVERLAP + duration);
  const rx = drift?.rx ? drift.rx[0] + (drift.rx[1] - drift.rx[0]) * life : 0;
  const ry = drift?.ry ? drift.ry[0] + (drift.ry[1] - drift.ry[0]) * life : 0;
  const sc = drift?.scale ? drift.scale[0] + (drift.scale[1] - drift.scale[0]) * life : 1;

  let tx = 0, ty = 0, s = 1, op = 1, blurX = 0, blurY = 0, rot = 0;
  const vel = (k1: number, k0: number) => k1 - k0; // per-frame progress
  const prevIn = ramp(frame - 1, 0, T, Easing.bezier(0.2, 0.7, 0.1, 1));
  const prevOut = ramp(frame - 1, total - T, total, Easing.bezier(0.7, 0, 0.9, 0.3));
  const apply = (move: Move, k: number, dk: number, dir: 1 | -1) => {
    // dir: +1 entering (k goes 0→1 meaning arriving), -1 leaving.
    const u = dir === 1 ? 1 - k : k; // 1 = fully off screen
    switch (move) {
      case 'whipLeft': tx += (dir === 1 ? width : -width) * u * 1.05; blurX += Math.abs(dk) * width * 0.22; break;
      case 'whipRight': tx += (dir === 1 ? -width : width) * u * 1.05; blurX += Math.abs(dk) * width * 0.22; break;
      case 'whipUp': ty += (dir === 1 ? height : -height) * u * 1.05; blurY += Math.abs(dk) * height * 0.22; break;
      case 'zoomIn': s *= dir === 1 ? 1 + 0.9 * u : 1 + 1.6 * u; op *= 1 - u; break;
      case 'zoomOut': s *= dir === 1 ? 0.55 + 0.45 * (1 - u) : 1 - 0.45 * u; op *= 1 - u; break;
      case 'collapse': s *= Math.max(0.02, 1 - u); rot += u * 25; op *= 1 - Math.max(0, u - 0.6) * 2.5; break;
      case 'fade': op *= 1 - u; break;
      default: break;
    }
  };
  apply(enter, inK, vel(inK, prevIn), 1);
  apply(exit, outK, vel(outK, prevOut), -1);
  const id = `mb-${Math.round(blurX)}-${Math.round(blurY)}`;
  const blurred = blurX > 1.5 || blurY > 1.5;
  return (
    <div style={{ position: 'absolute', inset: 0, perspective: 2200, perspectiveOrigin: '50% 45%', opacity: op }}>
      {blurred && (
        <svg width="0" height="0" style={{ position: 'absolute' }}>
          <filter id={id} x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation={`${Math.min(blurX, 70)} ${Math.min(blurY, 70)}`} />
          </filter>
        </svg>
      )}
      <div style={{
        position: 'absolute', inset: 0,
        transform: `translate3d(${tx}px, ${ty}px, 0) scale(${s * sc}) rotateX(${rx}deg) rotateY(${ry}deg) rotate(${rot}deg)`,
        transformStyle: 'preserve-3d',
        filter: blurred ? `url(#${id})` : undefined,
        ...style,
      }}>
        {children}
      </div>
    </div>
  );
}
