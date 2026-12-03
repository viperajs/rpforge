// 2. "This is RP Forge.": one blow on the anvil, the sparks fly up and settle
// into the anvil mark, then the wordmark lands.
import { Img, staticFile } from 'remotion';
import { pop, rand, ramp, shake } from '../lib/anim';
import type { Step } from '../lib/choreo';
import { standToHit } from '../components/Mascot';
import { Flash, Sparks } from '../components/Fx';
import { Wordmark } from '../components/ui';
import points from '../data/logo-points.json';
import type { SceneProps } from './common';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';

/** The blow lands at the mascot's waist (an impact angle of -75), so the
 * anvil's face is at that height above the floor the two stand on. */
export const REVEAL_IMPACT = -75;

export function revealGeometry(L: Layout) {
  const P = L.portrait;
  const scale = P ? 1.25 : 1.2;
  const floor = P ? 1290 : 965;
  const faceHeight = 108 * scale;
  const w = faceHeight / 0.56;
  const h = w * 0.62;
  const anvil = { x: P ? 610 : 1060, top: floor - (118 / 124) * h, w };
  const mark = P ? { cx: 540, cy: 560, w: 720 } : { cx: 960, cy: 300, w: 600 };
  const word = P ? { cx: 540, y: 820, size: 150 } : { cx: 960, y: 510, size: 140 };
  const strike = { x: anvil.x - w * 0.14, y: anvil.top + 0.05 * h };
  return { anvil, mark, word, strike, scale, floor };
}

/** An anvil in the house style: steel, a horn, a heel, a stand. */
export function Anvil({ x, top, w, glow }: { x: number; top: number; w: number; glow: number }) {
  const h = w * 0.62;
  return (
    <svg viewBox="0 0 200 124" width={w} height={h} style={{ position: 'absolute', left: x - w / 2, top: top - w * 0.01, overflow: 'visible' }}>
      <defs>
        <linearGradient id="anvil-steel" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#6b6b80" />
          <stop offset="0.45" stopColor="#3a3a48" />
          <stop offset="1" stopColor="#1c1c26" />
        </linearGradient>
        <radialGradient id="anvil-hot" cx="0.42" cy="0" r="0.5">
          <stop offset="0" stopColor="#ffd9a0" stopOpacity={glow} />
          <stop offset="0.4" stopColor="#f97316" stopOpacity={glow * 0.7} />
          <stop offset="1" stopColor="#f97316" stopOpacity={0} />
        </radialGradient>
      </defs>
      <ellipse cx={100} cy={122} rx={92} ry={8} fill="#000" opacity={0.5} />
      <path d="M2 4 Q30 4 44 8 L160 8 L196 4 L196 26 Q172 30 150 40 L142 56 L58 56 L50 40 Q30 28 10 22 Q2 16 2 4Z"
        fill="url(#anvil-steel)" stroke="#0b0b12" strokeWidth={3} />
      <path d="M44 8 L160 8 L196 4" stroke="#9a9ab0" strokeWidth={2.5} opacity={0.7} fill="none" />
      <path d="M2 4 Q30 4 44 8 L160 8 L196 4 L196 14 L44 16 Q20 12 2 10Z" fill="url(#anvil-hot)" />
      <path d="M66 56 L134 56 L128 92 L72 92Z" fill="url(#anvil-steel)" stroke="#0b0b12" strokeWidth={3} />
      <path d="M40 92 L160 92 L172 118 L28 118Z" fill="url(#anvil-steel)" stroke="#0b0b12" strokeWidth={3} />
    </svg>
  );
}

export function Reveal({ frame, B, L }: SceneProps) {
  const r = B.reveal;
  const { anvil, mark, word, strike } = revealGeometry(L);
  const fps = L.fps;
  const t = frame - r.hit;
  const formAt = r.form - r.hit; // frames from the blow to the mark
  const markH = mark.w / 2;
  const solid = ramp(frame, r.form - 4, r.form + 6);
  const quake = shake(frame, r.hit, L.portrait ? 30 : 24, 14);
  const wordK = pop(frame, r.word, fps, { damping: 10, stiffness: 240 });
  const glow = t < 0 ? 0 : Math.max(0, 1 - t / 40);
  const markPulse = pop(frame, r.form, fps, { damping: 8, stiffness: 200 });

  const dots = t >= 0 && solid < 1 ? (points as [number, number][]).map(([px, py], i) => {
    const a = -Math.PI / 2 + (rand(i * 7.3) - 0.5) * Math.PI * 1.5;
    const v = 18 + rand(i * 3.1) * 34;
    const tau = (tt: number) => 9 * (1 - Math.exp(-tt / 8));
    const flight = (tt: number) => ({
      x: strike.x + Math.cos(a) * v * tau(tt),
      y: strike.y + Math.sin(a) * v * tau(tt) + 0.35 * tt * tt * 0.5,
    });
    const target = { x: mark.cx - mark.w / 2 + px * mark.w, y: mark.cy - markH / 2 + py * markH };
    const t0 = 6 + rand(i * 5.7) * 9;
    const dur = Math.max(6, formAt - 2 - t0);
    const at = (tt: number) => {
      const f = flight(tt);
      const u = Math.max(0, Math.min(1, (tt - t0) / dur));
      const k = u * u * (3 - 2 * u);
      return { x: f.x + (target.x - f.x) * k, y: f.y + (target.y - f.y) * k, k };
    };
    const now = at(t);
    const prev = at(Math.max(0, t - 1.6));
    const hot = Math.max(0, 1 - t / 14);
    const color = now.k > 0.85 ? '#ff8a3d' : hot > 0.5 ? '#fff4d6' : '#ffb347';
    return (
      <line key={i} x1={now.x} y1={now.y} x2={prev.x} y2={prev.y} stroke={color}
        strokeWidth={2.6 + (1 - now.k) * 2} strokeLinecap="round" opacity={(1 - solid) * (0.75 + 0.25 * rand(i))} />
    );
  }) : null;

  return (
    <div style={{ position: 'absolute', inset: 0, transform: `translate(${quake.x}px, ${quake.y}px)` }}>
      {/* The mark, once the sparks have settled into it. */}
      <div style={{
        position: 'absolute', left: mark.cx - mark.w / 2, top: mark.cy - markH / 2, width: mark.w, height: markH,
        opacity: solid, transform: `scale(${1 + 0.06 * Math.sin(Math.min(1, markPulse) * Math.PI)})`,
        filter: `drop-shadow(0 0 ${30 + 40 * (1 - solid)}px rgba(249,115,22,0.6))`,
      }}>
        <Img src={staticFile('brand/logo-mark.png')} style={{ width: '100%', height: '100%' }} />
      </div>
      <svg style={{ position: 'absolute', inset: 0, overflow: 'visible' }} width="100%" height="100%">{dots}</svg>

      {frame >= r.word - 1 && (
        <div style={{
          position: 'absolute', left: word.cx, top: word.y,
          transform: `translate(-50%, 0) scale(${1.6 - 0.6 * wordK})`, transformOrigin: 'center top',
          opacity: Math.min(1, wordK * 2), filter: wordK < 0.8 ? `blur(${(1 - wordK) * 8}px)` : undefined,
        }}>
          <Wordmark size={word.size} />
        </div>
      )}

      <Anvil x={anvil.x} top={anvil.top} w={anvil.w} glow={glow} />
      <Sparks frame={frame} at={r.hit} x={strike.x} y={strike.y} count={60} power={1.5} seed={41} spread={0.5} up={0.6} />
      <Sparks frame={frame} at={r.word} x={word.cx} y={word.y + word.size * 0.55} count={34} power={1.1} seed={9} />
      {/* The blow lights the anvil and what is near it, not the whole screen. */}
      <Flash frame={frame} at={r.hit} strength={0.6} frames={10} origin={strike} radius={L.portrait ? 640 : 720} />
      <Flash frame={frame} at={r.word} color="#ffffff" strength={0.2} frames={8}
        origin={{ x: word.cx, y: word.y + word.size * 0.5 }} radius={L.portrait ? 560 : 640} />
    </div>
  );
}

export function revealSteps(B: Beats, L: Layout): { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] } {
  const r = B.reveal;
  const { strike, scale } = revealGeometry(L);
  const at = standToHit(strike.x, strike.y, scale, 1, REVEAL_IMPACT);
  return {
    start: { x: at.x, y: at.y, scale, facing: 1 },
    steps: [
      { kind: 'mood', f0: 0, f1: r.hit - 1, expression: 'determined' },
      { kind: 'hit', at: r.hit, impact: REVEAL_IMPACT },
      { kind: 'look', f0: r.hit + 6, f1: r.end, look: 0.4 },
      { kind: 'mood', f0: r.hit + 18, f1: r.end, expression: 'happy' },
      { kind: 'hop', at: r.word + 2, height: 40 },
    ],
  };
}
