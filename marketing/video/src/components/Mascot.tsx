// Forgebot: RP Forge's own little blacksmith robot, drawn here from scratch in
// SVG. A dark-steel hover bot with a leather apron, a glass face-plate with LED
// eyes and mouth, an ember antenna and a hammer it carries on its back.
//
// The rig is a pure function of a Pose. The body is one transformed group; the
// arms are drawn in the video's own coordinates from the shoulders to wherever
// the hands are, so a hand can land exactly on a button. Arms are rubber hose:
// they bend when slack and thin out when stretched.
import { useId } from 'react';
import { clamp, lerp, noise, type Vec } from '../lib/math';
import { H, W } from '../theme';

export type Mouth = { w: number; h: number; smile: number };
export type Pose = {
  x: number; y: number;       // the hover base (under the thruster), video px
  s: number;                  // size
  rot: number;                // lean, degrees
  squash: number;             // + stretches tall, - squashes flat
  look: Vec;                  // where the eyes point, -1..1
  eye: number;                // 0 shut .. 1 open .. 1.25 wide
  mood: number;               // -1 worried .. 0 .. 1 happy
  mouth: Mouth;
  handL: Vec; handR: Vec;     // video px
  hammer: number;             // degrees, 0 points up
  hammerOn: number;           // 0 on its back .. 1 in the right hand
  flame: number;              // thruster, 0..1.6
  antenna: number;            // sway, degrees
  glow: number;               // extra LED brightness 0..1
  alpha: number;
  t: number;                  // frame, for flicker
};

const SHOULDER: Vec = [80, -170];
const ARM = 150;

/** A body-local point in video coordinates. */
export function toStage(p: Pose, [lx, ly]: Vec): Vec {
  const sx = p.s * (1 - p.squash * 0.55);
  const sy = p.s * (1 + p.squash);
  const a = (p.rot * Math.PI) / 180;
  const x = lx * sx;
  const y = ly * sy;
  return [p.x + x * Math.cos(a) - y * Math.sin(a), p.y + x * Math.sin(a) + y * Math.cos(a)];
}
export const shoulderOf = (p: Pose, side: 1 | -1): Vec => toStage(p, [SHOULDER[0] * side, SHOULDER[1]]);

/** Where the hammer's head is, for a hand position and an angle. */
export function hammerHead(hand: Vec, deg: number, s = 1): Vec {
  const a = (deg * Math.PI) / 180;
  return [hand[0] + Math.sin(a) * 112 * s, hand[1] - Math.cos(a) * 112 * s];
}

function Arm({ from, to, s, bend, front }: { from: Vec; to: Vec; s: number; bend: 1 | -1; front?: boolean }) {
  const dx = to[0] - from[0];
  const dy = to[1] - from[1];
  const d = Math.hypot(dx, dy) || 1;
  const len = ARM * s;
  const slack = Math.sqrt(Math.max(0, (len / 2) ** 2 - (d / 2) ** 2));
  const nx = -dy / d;
  const ny = dx / d;
  const mx = (from[0] + to[0]) / 2 + nx * slack * bend * 1.25;
  const my = (from[1] + to[1]) / 2 + ny * slack * bend * 1.25;
  const thin = clamp(Math.sqrt(len / d), 0.5, 1);
  const w = 30 * s * thin;
  const path = `M${from[0]} ${from[1]} Q${mx} ${my} ${to[0]} ${to[1]}`;
  return (
    <g strokeLinecap="round" fill="none">
      <path d={path} stroke="#0a0a10" strokeWidth={w + 7 * s} />
      <path d={path} stroke={front ? '#3d3d4f' : '#2c2c3a'} strokeWidth={w} />
      <path d={path} stroke="#0a0a10" strokeOpacity={0.5} strokeWidth={w} strokeDasharray={`${3.2 * s} ${11 * s}`} strokeLinecap="butt" />
      <path d={path} stroke="#fff" strokeOpacity={front ? 0.13 : 0.06} strokeWidth={w * 0.28} transform={`translate(${-nx * w * 0.18} ${-ny * w * 0.18})`} />
    </g>
  );
}

function Hand({ at, s, squeeze = 0 }: { at: Vec; s: number; squeeze?: number }) {
  const r = 24 * s;
  return (
    <g transform={`translate(${at[0]} ${at[1]})`}>
      <ellipse rx={r * (1 + squeeze * 0.25)} ry={r * (1 - squeeze * 0.25)} fill="#0a0a10" />
      <ellipse rx={(r - 3.5 * s) * (1 + squeeze * 0.25)} ry={(r - 3.5 * s) * (1 - squeeze * 0.25)} fill="#4a4a5e" />
      <ellipse cx={-r * 0.25} cy={-r * 0.3} rx={r * 0.42} ry={r * 0.3} fill="#fff" opacity={0.16} />
      <circle r={r * 0.36} fill="none" stroke="#f97316" strokeWidth={3.2 * s} opacity={0.9} />
    </g>
  );
}

/** The hammer, its grip at the origin, pointing up. */
export function Hammer({ s = 1, hot = 0 }: { s?: number; hot?: number }) {
  return (
    <g transform={`scale(${s})`}>
      <rect x={-8} y={-108} width={16} height={140} rx={7} fill="#0a0a10" />
      <rect x={-5.5} y={-106} width={11} height={136} rx={5} fill="url(#fb-wood)" />
      <rect x={-5.5} y={8} width={11} height={5} fill="#000" opacity={0.25} />
      <rect x={-5.5} y={18} width={11} height={5} fill="#000" opacity={0.25} />
      <rect x={-50} y={-142} width={100} height={50} rx={10} fill="#0a0a10" />
      <rect x={-47} y={-139} width={94} height={44} rx={8} fill="url(#fb-steel-light)" />
      <rect x={-47} y={-139} width={94} height={12} rx={6} fill="#fff" opacity={0.2} />
      <rect x={-13} y={-139} width={26} height={44} fill="#0a0a10" opacity={0.35} />
      <rect x={-47} y={-139} width={15} height={44} rx={6} fill="#f97316" opacity={0.55 + 0.45 * hot} />
      <rect x={32} y={-139} width={15} height={44} rx={6} fill="#f97316" opacity={0.55 + 0.45 * hot} />
    </g>
  );
}

function mouthPath({ w, h, smile }: Mouth): string {
  const hw = w / 2;
  const e = -smile * 4;
  const up = -h * 0.75 + smile * 2;
  const lo = h * 1.25 + smile * 6;
  return `M${-hw} ${e} Q0 ${up} ${hw} ${e} Q0 ${lo} ${-hw} ${e}Z`;
}

export function Mascot({ pose: p, ghosts = [] }: { pose: Pose; ghosts?: Pose[] }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, '');
  if (p.alpha <= 0.001) return null;
  const sx = p.s * (1 - p.squash * 0.55);
  const sy = p.s * (1 + p.squash);
  const shL = shoulderOf(p, -1);
  const shR = shoulderOf(p, 1);
  const happy = clamp(p.mood);
  const worried = clamp(-p.mood);
  const tilt = worried * 15;
  const eyeH = clamp(p.eye, 0.06, 1.3) * (1 - worried * 0.12);
  const lx = p.look[0] * 9;
  const ly = p.look[1] * 7;
  const flick = 1 + 0.16 * noise(p.t * 0.9, 3) + 0.08 * noise(p.t * 2.3, 4);
  const flame = Math.max(0.05, p.flame) * flick;
  const led = 0.9 + 0.1 * p.glow;
  const held = p.hammerOn > 0.5;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} style={{ position: 'absolute', inset: 0, opacity: p.alpha, overflow: 'visible' }}>
      <defs>
        <linearGradient id="fb-steel" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#3b3b4d" />
          <stop offset="0.55" stopColor="#23232f" />
          <stop offset="1" stopColor="#15151d" />
        </linearGradient>
        <linearGradient id="fb-steel-light" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#aeb4c0" />
          <stop offset="1" stopColor="#4b5262" />
        </linearGradient>
        <linearGradient id="fb-wood" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#c58a45" />
          <stop offset="1" stopColor="#7a4a1f" />
        </linearGradient>
        <linearGradient id="fb-apron" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#a8682c" />
          <stop offset="1" stopColor="#5e3614" />
        </linearGradient>
        <linearGradient id="fb-rim" x1="1" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fdba74" stopOpacity="0.95" />
          <stop offset="0.45" stopColor="#f97316" stopOpacity="0.35" />
          <stop offset="1" stopColor="#f97316" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="fb-visor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#12121b" />
          <stop offset="1" stopColor="#050508" />
        </linearGradient>
        <linearGradient id="fb-eye" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffd9a8" />
          <stop offset="1" stopColor="#f97316" />
        </linearGradient>
        <radialGradient id="fb-flame" cx="0.5" cy="0.1" r="0.9">
          <stop offset="0" stopColor="#fff3c4" />
          <stop offset="0.35" stopColor="#fdba74" />
          <stop offset="0.75" stopColor="#f97316" />
          <stop offset="1" stopColor="#ef4444" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="fb-floor">
          <stop offset="0" stopColor="#f97316" stopOpacity="0.55" />
          <stop offset="1" stopColor="#f97316" stopOpacity="0" />
        </radialGradient>
        <filter id={`${id}led`} x="-60%" y="-60%" width="220%" height="220%">
          <feGaussianBlur stdDeviation="7" result="b" />
          <feMerge><feMergeNode in="b" /><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
        <filter id={`${id}soft`} x="-80%" y="-80%" width="260%" height="260%">
          <feGaussianBlur stdDeviation="9" />
        </filter>
      </defs>

      {/* The glow it throws on the air under it */}
      <ellipse cx={p.x} cy={p.y + 14 * p.s} rx={150 * p.s} ry={26 * p.s} fill="url(#fb-floor)" opacity={0.5 * clamp(flame)} />

      {/* Swing smear: the hammer where it was a moment ago */}
      {ghosts.map((g, i) => (
        <g key={i} opacity={0.2 * (1 - i / (ghosts.length + 1))} transform={`translate(${g.handR[0]} ${g.handR[1]}) rotate(${g.hammer})`}>
          <Hammer s={g.s} hot={1} />
        </g>
      ))}

      <Arm from={shL} to={p.handL} s={p.s} bend={-1} />

      <g transform={`translate(${p.x} ${p.y}) rotate(${p.rot}) scale(${sx} ${sy})`}>
        {/* Hammer on its back */}
        {!held && (
          <g transform="translate(-96 -128) rotate(-17)" opacity={1 - p.hammerOn}>
            <Hammer s={0.8} />
          </g>
        )}

        {/* Thruster */}
        <g filter={`url(#${id}soft)`} opacity={0.75}>
          <path d={`M-24 -62 Q0 ${-62 + 86 * flame} 24 -62Z`} fill="#f97316" />
        </g>
        <path d={`M-22 -62 Q-26 ${-62 + 30 * flame} 0 ${-62 + 70 * flame} Q26 ${-62 + 30 * flame} 22 -62Z`} fill="url(#fb-flame)" />
        <path d={`M-10 -62 Q-12 ${-62 + 18 * flame} 0 ${-62 + 38 * flame} Q12 ${-62 + 18 * flame} 10 -62Z`} fill="#fff7d6" opacity={0.9} />
        <path d="M-50 -84 L50 -84 L32 -58 L-32 -58Z" fill="#0a0a10" />
        <path d="M-45 -82 L45 -82 L29 -61 L-29 -61Z" fill="#30303e" />
        <rect x={-29} y={-64} width={58} height={5} rx={2} fill="#f97316" opacity={0.85} />

        {/* Body */}
        <rect x={-78} y={-196} width={156} height={120} rx={38} fill="#0a0a10" />
        <rect x={-74} y={-192} width={148} height={112} rx={34} fill="url(#fb-steel)" />
        <rect x={-74} y={-192} width={148} height={112} rx={34} fill="none" stroke="url(#fb-rim)" strokeWidth={4} />
        {/* Apron */}
        <path d="M-50 -178 L50 -178 L56 -98 Q0 -78 -56 -98Z" fill="#0a0a10" />
        <path d="M-46 -174 L46 -174 L52 -100 Q0 -83 -52 -100Z" fill="url(#fb-apron)" />
        <path d="M-41 -168 L41 -168 L46 -104 Q0 -90 -46 -104Z" fill="none" stroke="#e7b77a" strokeOpacity={0.55} strokeWidth={1.6} strokeDasharray="5 5" />
        <rect x={-21} y={-148} width={42} height={32} rx={7} fill="#4a2a10" opacity={0.75} />
        <path d="M0 -144 l5 9 9 3 -9 4 -5 9 -5 -9 -9 -4 9 -3z" fill="#fdba74" opacity={0.75 + 0.25 * p.glow} />
        <path d="M-46 -174 L-62 -190 M46 -174 L62 -190" stroke="#5e3614" strokeWidth={7} strokeLinecap="round" />
        {/* Shoulder joints */}
        <circle cx={-80} cy={-170} r={19} fill="#0a0a10" />
        <circle cx={-80} cy={-170} r={15} fill="#34343f" />
        <circle cx={80} cy={-170} r={19} fill="#0a0a10" />
        <circle cx={80} cy={-170} r={15} fill="#454556" />

        {/* Neck */}
        <rect x={-26} y={-212} width={52} height={24} rx={8} fill="#0a0a10" />
        <rect x={-21} y={-209} width={42} height={18} rx={6} fill="#2a2a36" />

        {/* Head */}
        <g transform={`rotate(${p.look[0] * 3.5} 0 -205)`}>
          <g transform={`rotate(${p.antenna} 46 -338)`}>
            <path d="M46 -338 Q50 -362 62 -382" stroke="#0a0a10" strokeWidth={10} strokeLinecap="round" fill="none" />
            <path d="M46 -338 Q50 -362 62 -382" stroke="#4a4a5e" strokeWidth={5} strokeLinecap="round" fill="none" />
            <circle cx={62} cy={-384} r={20} fill="#f97316" opacity={0.5} filter={`url(#${id}soft)`} />
            <circle cx={62} cy={-384} r={11} fill="#fdba74" />
            <circle cx={59} cy={-387} r={4} fill="#fff7d6" />
          </g>
          <circle cx={-106} cy={-270} r={17} fill="#0a0a10" />
          <circle cx={-106} cy={-270} r={12.5} fill="#34343f" />
          <circle cx={106} cy={-270} r={17} fill="#0a0a10" />
          <circle cx={106} cy={-270} r={12.5} fill="#454556" />
          <circle cx={106} cy={-270} r={5} fill="#f97316" />
          <rect x={-108} y={-344} width={216} height={150} rx={56} fill="#0a0a10" />
          <rect x={-104} y={-340} width={208} height={142} rx={52} fill="url(#fb-steel)" />
          <rect x={-104} y={-340} width={208} height={142} rx={52} fill="none" stroke="url(#fb-rim)" strokeWidth={4.5} />
          <path d="M-70 -332 Q0 -344 70 -332" stroke="#fff" strokeOpacity={0.14} strokeWidth={5} strokeLinecap="round" fill="none" />
          {/* Face-plate */}
          <rect x={-86} y={-322} width={172} height={104} rx={40} fill="url(#fb-visor)" stroke="#000" strokeWidth={3} />
          <path d="M-62 -312 Q-20 -320 30 -313" stroke="#fff" strokeOpacity={0.09} strokeWidth={7} strokeLinecap="round" fill="none" />
          <g filter={`url(#${id}led)`} opacity={led}>
            {([-1, 1] as const).map((side) => (
              <g key={side} transform={`translate(${side * 39 + lx} ${-286 + ly}) rotate(${-side * tilt})`}>
                <g opacity={1 - happy}>
                  <rect x={-13} y={-19 * eyeH} width={26} height={38 * eyeH} rx={Math.min(13, 19 * eyeH)} fill="url(#fb-eye)" />
                </g>
                <path d="M-15 7 Q0 -19 15 7" stroke="#fdba74" strokeWidth={10} strokeLinecap="round" fill="none" opacity={happy} />
              </g>
            ))}
            <g transform={`translate(${lx * 0.6} ${-243 + ly * 0.6})`}>
              <path d={mouthPath(p.mouth)} fill="#8a2d0c" stroke="#fb923c" strokeWidth={6.5} strokeLinejoin="round" strokeLinecap="round" />
            </g>
          </g>
        </g>
      </g>

      <Arm from={shR} to={p.handR} s={p.s} bend={1} front />
      {held && (
        <g transform={`translate(${p.handR[0]} ${p.handR[1]}) rotate(${p.hammer}) scale(${lerp(0.4, 1, p.hammerOn)})`}>
          <Hammer s={p.s} hot={p.glow} />
        </g>
      )}
      <Hand at={p.handL} s={p.s} />
      <Hand at={p.handR} s={p.s} />
    </svg>
  );
}
