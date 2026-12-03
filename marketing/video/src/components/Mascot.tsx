// The forge robot: a small original blacksmith bot with a screen for a face,
// an ember on its antenna, a leather apron over a furnace chest and a hammer.
// Drawn in SVG; every moving part is a group with its own pivot. The feet are
// at (0, 0), so a pose's x/y is where it stands.
import { useId } from 'react';
import { rand } from '../lib/anim';

export type Expression = 'normal' | 'happy' | 'surprised' | 'worried' | 'determined';

export interface Pose {
  x: number;
  y: number;
  /** 1 = 300 px tall. */
  scale: number;
  facing: 1 | -1;
  /** Walk cycle phase in steps; undefined when standing. */
  walk?: number;
  /** Arms, degrees from hanging down. Right arm: -90 points outward, -180 up. Left arm mirrors it (+90 outward). */
  armR: number;
  armL: number;
  /** Whole-body rotation about the feet, degrees. */
  lean: number;
  /** + squashes, - stretches. */
  squash: number;
  headTilt: number;
  /** Eyes look left/right, -1..1. */
  look: number;
  expression: Expression;
  /** Extra glow from the furnace and antenna, 0..1 (an impact flashes it). */
  glow: number;
  /** Height above the floor (a hop). */
  lift: number;
}

export const restPose = (x: number, y: number, scale: number, facing: 1 | -1 = 1): Pose => ({
  x, y, scale, facing, armR: -18, armL: 14, lean: 0, squash: 0, headTilt: 0, look: 0,
  expression: 'normal', glow: 0, lift: 0,
});

/** Mouth sizes per viseme: [width, height] in mascot units. */
const MOUTH: Record<string, [number, number]> = {
  X: [20, 3.5], A: [24, 15], E: [28, 8], O: [14, 13], M: [18, 3], F: [22, 5], L: [18, 7.5],
};

function mouthAt(track: string, f: number): [number, number] {
  const shape = (i: number) => MOUTH[track[Math.max(0, Math.min(track.length - 1, i))] ?? 'X'] ?? MOUTH.X;
  const a = shape(f - 1), b = shape(f), c = shape(f + 1);
  return [a[0] * 0.25 + b[0] * 0.5 + c[0] * 0.25, a[1] * 0.25 + b[1] * 0.5 + c[1] * 0.25];
}

/** Eyelids: a blink every three seconds or so, now and then a double one. */
function lid(frame: number): number {
  const period = 97;
  const base = Math.floor(frame / period);
  const at = base * period + Math.floor(rand(base + 3) * 50);
  const t = frame - at;
  const double = rand(base + 11) > 0.7;
  const one = (k: number) => (k === 0 ? 0.55 : k === 1 ? 0.08 : k === 2 ? 0.5 : 1);
  if (t >= 0 && t < 3) return one(t);
  if (double && t >= 5 && t < 8) return one(t - 5);
  return 1;
}

export function Mascot({ pose, frame, mouth, mouthFrame }: {
  pose: Pose;
  frame: number;
  /** The timeline's viseme track and the frame of it to show. */
  mouth: string;
  mouthFrame: number;
}) {
  const id = useId().replace(/:/g, '');
  const breathe = Math.sin((frame / 30) * Math.PI * 2 / 2.6);
  const walking = pose.walk !== undefined;
  const phase = (pose.walk ?? 0) * Math.PI * 2;
  const legA = walking ? Math.sin(phase) * 24 : 0;
  const bob = walking ? Math.abs(Math.sin(phase)) * -7 : breathe * 1.6;
  const headLag = walking ? Math.abs(Math.sin(phase - 0.5)) * -6 : breathe * 2.2;
  const armSwing = walking ? Math.sin(phase) * 18 : 0;
  const sq = pose.squash;
  const sx = 1 - sq * 0.55;
  const sy = 1 + sq;
  const [mw, mh] = mouthAt(mouth, mouthFrame);
  const open = lid(frame);
  const glow = Math.min(1, 0.55 + 0.25 * (breathe + 1) / 2 + pose.glow);
  const look = pose.look * 7;

  const eye = (cx: number) => {
    const x = cx + look;
    switch (pose.expression) {
      case 'happy':
        return <path d={`M${x - 11} -208 Q${x} -224 ${x + 11} -208`} stroke={`url(#eye-${id})`} strokeWidth={6} strokeLinecap="round" fill="none" />;
      case 'surprised':
        return <rect x={x - 12} y={-232 + (1 - open) * 15} width={24} height={30 * open} rx={11} fill={`url(#eye-${id})`} />;
      case 'determined':
        return <rect x={x - 10} y={-219 + (1 - open) * 6} width={20} height={14 * open} rx={6} fill={`url(#eye-${id})`} />;
      default:
        return <rect x={x - 9} y={-229 + (1 - open) * 13} width={18} height={26 * open} rx={8.5} fill={`url(#eye-${id})`} />;
    }
  };
  const brow = (cx: number, side: number) => {
    const tilt = pose.expression === 'worried' ? -9 * side : pose.expression === 'determined' ? 10 * side : 0;
    if (pose.expression === 'normal' || pose.expression === 'happy') return null;
    return <rect x={cx + look - 11} y={-246} width={22} height={4.5} rx={2.2} fill="#ffb067" transform={`rotate(${tilt} ${cx + look} -244)`} />;
  };

  const leg = (hx: number, angle: number) => (
    <g transform={`translate(${hx} -66) rotate(${angle})`}>
      <rect x={-11} y={-4} width={22} height={50} rx={10} fill={`url(#steel-${id})`} stroke="#0b0b12" strokeWidth={3} />
      <rect x={-17} y={40} width={34} height={22} rx={9} fill="#1a1a22" stroke="#0b0b12" strokeWidth={3} />
      <rect x={-13} y={42} width={26} height={5} rx={2.5} fill="#33333f" />
    </g>
  );

  const hammer = (
    <g>
      <rect x={-5} y={18} width={10} height={70} rx={4} fill="#8b5a2b" stroke="#2b1607" strokeWidth={2.5} />
      <rect x={-5} y={18} width={4} height={70} rx={2} fill="#b07a42" opacity={0.6} />
      <g transform="translate(0 92)">
        <rect x={-30} y={-16} width={60} height={32} rx={6} fill={`url(#head-${id})`} stroke="#0b0b12" strokeWidth={3} />
        <rect x={-30} y={-16} width={60} height={9} rx={4} fill="#ffffff" opacity={0.18} />
        <rect x={22} y={-16} width={8} height={32} rx={3} fill="#f97316" opacity={0.85} />
      </g>
    </g>
  );

  const arm = (sx0: number, angle: number, withHammer: boolean) => (
    <g transform={`translate(${sx0} -142) rotate(${angle})`}>
      <rect x={-10} y={-8} width={20} height={44} rx={10} fill={`url(#steel-${id})`} stroke="#0b0b12" strokeWidth={3} />
      {withHammer && hammer}
      <circle cx={0} cy={42} r={13} fill="#2a2a35" stroke="#0b0b12" strokeWidth={3} />
    </g>
  );

  return (
    <svg
      width={254 * pose.scale}
      height={300 * pose.scale}
      viewBox="-127 -300 254 300"
      style={{ position: 'absolute', left: pose.x - 127 * pose.scale, top: pose.y - 300 * pose.scale, overflow: 'visible' }}
    >
      <defs>
        <linearGradient id={`steel-${id}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#5a5a6e" />
          <stop offset="0.55" stopColor="#3a3a48" />
          <stop offset="1" stopColor="#23232c" />
        </linearGradient>
        <linearGradient id={`head-${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#6b6b80" />
          <stop offset="1" stopColor="#2c2c37" />
        </linearGradient>
        <linearGradient id={`leather-${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#9a5628" />
          <stop offset="1" stopColor="#5c2d12" />
        </linearGradient>
        <linearGradient id={`eye-${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffd2a3" />
          <stop offset="0.45" stopColor="#ff9a3d" />
          <stop offset="1" stopColor="#f97316" />
        </linearGradient>
        <radialGradient id={`fire-${id}`} cx="0.5" cy="0.75" r="0.75">
          <stop offset="0" stopColor="#fff1c2" />
          <stop offset="0.35" stopColor="#ffb347" />
          <stop offset="0.75" stopColor="#f97316" />
          <stop offset="1" stopColor="#b3361a" />
        </radialGradient>
        <radialGradient id={`ember-${id}`} cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#ffe3b0" />
          <stop offset="0.5" stopColor="#f97316" stopOpacity="0.9" />
          <stop offset="1" stopColor="#f97316" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Shadow on the floor: smaller while hopping. */}
      <ellipse cx={0} cy={2} rx={78 * (1 - Math.min(0.5, pose.lift / 200))} ry={11} fill="#000" opacity={0.45 - Math.min(0.25, pose.lift / 300)} />

      <g transform={`scale(${pose.facing} 1)`}>
        <g transform={`translate(0 ${-pose.lift}) rotate(${pose.lean}) scale(${sx} ${sy})`}>
          {leg(-24, legA)}
          {leg(24, -legA)}
          <g transform={`translate(0 ${bob})`}>
            {/* back arm */}
            {arm(-56, pose.armL - armSwing, false)}
            {/* torso */}
            <path d="M-50 -150 Q-56 -104 -44 -70 L44 -70 Q56 -104 50 -150 Q0 -160 -50 -150Z" fill={`url(#steel-${id})`} stroke="#0b0b12" strokeWidth={3.5} />
            <path d="M44 -146 Q52 -108 42 -76" stroke="#f97316" strokeWidth={3} opacity={0.35} fill="none" />
            {/* apron */}
            <path d="M-36 -136 L36 -136 L40 -66 Q0 -58 -40 -66Z" fill={`url(#leather-${id})`} stroke="#2b1607" strokeWidth={3} />
            <path d="M-31 -131 L31 -131 L34 -71 Q0 -64 -34 -71Z" fill="none" stroke="#f97316" strokeWidth={1.6} strokeDasharray="4 4" opacity={0.65} />
            <path d="M-34 -136 L-46 -158 M34 -136 L46 -158" stroke="#5c2d12" strokeWidth={5} strokeLinecap="round" />
            {/* furnace window */}
            <rect x={-20} y={-124} width={40} height={26} rx={7} fill="#140805" stroke="#2b1607" strokeWidth={2.5} />
            <rect x={-17} y={-121} width={34} height={20} rx={5} fill={`url(#fire-${id})`} opacity={glow} />
            <path d="M-8 -121 V-101 M0 -121 V-101 M8 -121 V-101" stroke="#2b1607" strokeWidth={2.5} />
            <rect x={-14} y={-88} width={28} height={14} rx={4} fill="none" stroke="#f97316" strokeWidth={1.4} strokeDasharray="3 3" opacity={0.6} />
            {/* head */}
            <g transform={`translate(0 ${headLag - bob}) rotate(${pose.headTilt} 0 -160)`}>
              <rect x={-6} y={-164} width={12} height={12} rx={3} fill="#2a2a35" stroke="#0b0b12" strokeWidth={2.5} />
              <line x1={0} y1={-272} x2={0} y2={-292} stroke="#2a2a35" strokeWidth={5} strokeLinecap="round" />
              <circle cx={0} cy={-298} r={18 + glow * 6} fill={`url(#ember-${id})`} opacity={0.7} />
              <circle cx={0} cy={-298} r={8} fill="#ffb347" stroke="#0b0b12" strokeWidth={2.5} />
              <rect x={-78} y={-276} width={156} height={116} rx={36} fill={`url(#head-${id})`} stroke="#0b0b12" strokeWidth={3.5} />
              <rect x={-70} y={-270} width={140} height={20} rx={10} fill="#ffffff" opacity={0.1} />
              <circle cx={-80} cy={-214} r={11} fill="#2a2a35" stroke="#0b0b12" strokeWidth={3} />
              <circle cx={80} cy={-214} r={11} fill="#2a2a35" stroke="#0b0b12" strokeWidth={3} />
              {/* screen */}
              <rect x={-62} y={-256} width={124} height={84} rx={24} fill="#0b0b12" stroke="#1d1d27" strokeWidth={2} />
              <rect x={-62} y={-256} width={124} height={84} rx={24} fill="#f97316" opacity={0.05 + glow * 0.05} />
              <path d="M-50 -246 Q-20 -252 10 -248" stroke="#ffffff" strokeWidth={3} opacity={0.12} fill="none" strokeLinecap="round" />
              {brow(-24, -1)}
              {brow(24, 1)}
              <g>
                {eye(-24)}
                {eye(24)}
              </g>
              <rect x={-mw / 2} y={-190 - mh / 2} width={mw} height={mh} rx={Math.min(mh / 2, 7)} fill="#ff9a3d" />
            </g>
            {/* front arm with the hammer */}
            {arm(56, pose.armR + armSwing, true)}
          </g>
        </g>
      </g>
    </svg>
  );
}

// ─── Actions: each returns the parts of a pose it moves, from the frame. ──────

const ease = (t: number) => 1 - (1 - t) ** 3;
const easeIn = (t: number) => t * t * t;
const c01 = (t: number) => Math.max(0, Math.min(1, t));

/** A hammer blow that lands on `hit`: wind-up, strike, squash, recover.
 * `impact` is the arm's angle when it lands (-40 low in front, -75 at the waist). */
export function swing(frame: number, hit: number, impact = -40): Partial<Pose> {
  const t = frame - hit;
  const rest = -18;
  if (t < -16 || t > 18) return {};
  if (t < -4) {
    const k = ease(c01((t + 16) / 12));
    return { armR: rest + (-168 - rest) * k, lean: -5 * k, squash: 0.05 * k, expression: 'determined' };
  }
  if (t < 0) {
    const k = easeIn(c01((t + 4) / 4));
    return { armR: -168 + (impact + 168) * k, lean: -5 + 13 * k, squash: 0.05 - 0.12 * k, expression: 'determined' };
  }
  if (t < 4) {
    return { armR: impact + t, lean: 8 - t, squash: 0.09 - t * 0.02, glow: 1 - t * 0.2, expression: 'determined' };
  }
  const k = ease(c01((t - 4) / 14));
  return { armR: impact + 4 + (rest - impact - 4) * k, lean: 4 * (1 - k), squash: 0.01 * (1 - k), glow: 0.2 * (1 - k) };
}

/** Point with the hammer arm at an angle (default: straight out) from start to end. */
export function point(frame: number, start: number, end: number, angle = -88): Partial<Pose> {
  if (frame < start - 1 || frame > end + 10) return {};
  const inK = ease(c01((frame - start) / 7));
  const outK = ease(c01((frame - end) / 10));
  const k = inK * (1 - outK);
  return { armR: -18 + (angle + 18) * k, lean: 3 * k };
}

/** A tap on something in front: a quick reach and back, landing on `at`. */
export function tap(frame: number, at: number): Partial<Pose> {
  const t = frame - at;
  if (t < -7 || t > 10) return {};
  const k = t < 0 ? ease(c01((t + 7) / 7)) : 1 - ease(c01(t / 10));
  return { armR: -18 + (-72 + 18) * k, lean: 5 * k, squash: t >= 0 && t < 3 ? 0.04 : 0 };
}

/** Waving with the free arm. */
export function wave(frame: number, start: number, end: number): Partial<Pose> {
  if (frame < start || frame > end + 8) return {};
  const inK = ease(c01((frame - start) / 6));
  const outK = ease(c01((frame - end) / 8));
  const k = inK * (1 - outK);
  return { armL: 14 + (150 + Math.sin((frame - start) / 3) * 22 - 14) * k, expression: 'happy', headTilt: -5 * k };
}

/** Both arms up, head tilted: "how?" */
export function shrug(frame: number, start: number, end: number): Partial<Pose> {
  if (frame < start || frame > end + 8) return {};
  const k = ease(c01((frame - start) / 6)) * (1 - ease(c01((frame - end) / 8)));
  return { armL: 14 + (118 - 14) * k, armR: -18 + (-118 + 18) * k, headTilt: 9 * k, expression: 'worried', squash: -0.03 * k };
}

/** A hop: up from `start`, down `frames` later, squashing on both ends. */
export function hop(frame: number, start: number, height = 60, frames = 14): Partial<Pose> {
  const t = frame - start;
  if (t < -4 || t > frames + 6) return {};
  if (t < 0) return { squash: 0.08 * ease(c01((t + 4) / 4)) };
  if (t <= frames) {
    const u = t / frames;
    return { lift: height * 4 * u * (1 - u), squash: -0.08 * (1 - Math.abs(0.5 - u) * 2) };
  }
  return { squash: 0.1 * (1 - ease(c01((t - frames) / 6))) };
}

/** Walking from one x to another between two frames: position and step phase. */
export function walk(frame: number, f0: number, f1: number, x0: number, x1: number, stepsPerSecond = 2.2): Partial<Pose> {
  if (frame <= f0) return { x: x0 };
  if (frame >= f1) return { x: x1 };
  const u = (frame - f0) / (f1 - f0);
  const k = u * u * (3 - 2 * u); // starts and stops softly
  return { x: x0 + (x1 - x0) * k, walk: ((frame - f0) / 30) * stepsPerSecond, facing: x1 >= x0 ? 1 : -1 };
}

/** Merge pose parts: later parts win, except arm angles and lean, which add on rest. */
export function compose(base: Pose, ...parts: Partial<Pose>[]): Pose {
  const out = { ...base };
  for (const p of parts) Object.assign(out, Object.fromEntries(Object.entries(p).filter(([, v]) => v !== undefined)));
  return out;
}

/** Where the hammer's head is for a pose, in video pixels (sparks start there):
 * the arm's transform chain of the drawing, without the breathing bob. */
export function hammerHead(pose: Pose): { x: number; y: number } {
  const a = (pose.armR * Math.PI) / 180;
  let px = 56 - 92 * Math.sin(a);
  let py = -142 + 92 * Math.cos(a);
  px *= 1 - pose.squash * 0.55;
  py *= 1 + pose.squash;
  const l = (pose.lean * Math.PI) / 180;
  const rx = px * Math.cos(l) - py * Math.sin(l);
  const ry = px * Math.sin(l) + py * Math.cos(l) - pose.lift;
  return { x: pose.x + rx * pose.facing * pose.scale, y: pose.y + ry * pose.scale };
}

/** Where to stand so a blow with this impact angle lands on (x, y). */
export function standToHit(x: number, y: number, scale: number, facing: 1 | -1, impact = -40): { x: number; y: number } {
  const head = hammerHead({ ...restPose(0, 0, scale, facing), armR: impact, lean: 8, squash: 0.09 });
  return { x: x - head.x, y: y - head.y };
}
