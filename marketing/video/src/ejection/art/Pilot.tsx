/**
 * The pilot and the ejection seat, our own flat characters: soft gradients,
 * no outlines, a sage flight suit with no patches or markings, a white
 * helmet with the visor down and a mask on.
 *
 *  - SideSeat / SidePilot / RocketFlame: seen from the side, facing right.
 *    Origin at the top of the seat pan; the seated pilot is ~370 units tall.
 *  - FrontPilot: seen from the instrument panel, origin at the middle of the
 *    hips; the striped ejection handle sits between the knees.
 */
import { clamp, lerp, noise } from '../../kit/motion';

const SUIT_L = '#7f8c66', SUIT = '#68744f', SUIT_D = '#525c3d', STRAP = '#2b2f26', GLOVE = '#2a2420', BOOT = '#211f1c';
const HELMET_L = '#f4f3ee', HELMET_D = '#c4c8c2', SEAT_L = '#3e4554', SEAT_D = '#1f242d';

/** Defs every pilot drawing needs; `id` keeps two drawings' gradients apart. */
export const PilotDefs: React.FC<{ id: string }> = ({ id }) => (
  <defs>
    <linearGradient id={`${id}-suit`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor={SUIT_L} /><stop offset="1" stopColor={SUIT_D} /></linearGradient>
    <linearGradient id={`${id}-helmet`} x1="0" y1="0" x2="0.6" y2="1"><stop offset="0" stopColor={HELMET_L} /><stop offset="1" stopColor={HELMET_D} /></linearGradient>
    <linearGradient id={`${id}-visor`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#4d6b8a" /><stop offset="0.5" stopColor="#1f2c3b" /><stop offset="1" stopColor="#111820" /></linearGradient>
    <linearGradient id={`${id}-seat`} x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor={SEAT_L} /><stop offset="1" stopColor={SEAT_D} /></linearGradient>
    <linearGradient id={`${id}-motor`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#6a7381" /><stop offset="1" stopColor="#2a3039" /></linearGradient>
    <pattern id={`${id}-stripes`} width="22" height="22" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="22" height="22" fill="#f5c518" /><rect width="11" height="22" fill="#17181b" />
    </pattern>
    <radialGradient id={`${id}-flame`} cx="0.5" cy="0.15" r="0.9">
      <stop offset="0" stopColor="#ffffff" /><stop offset="0.25" stopColor="#ffe9a8" /><stop offset="0.55" stopColor="#ffa53d" /><stop offset="1" stopColor="#ff5a1f" stopOpacity={0} />
    </radialGradient>
  </defs>
);

/** A limb from a to b, `w` wide, with round ends. */
const Limb: React.FC<{ a: readonly [number, number]; b: readonly [number, number]; w: number; fill: string }> = ({ a, b, w, fill }) => {
  const dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy), ang = (Math.atan2(dy, dx) * 180) / Math.PI;
  return <rect x={-w / 2} y={-w / 2} width={len + w} height={w} rx={w / 2} fill={fill} transform={`translate(${a[0]} ${a[1]}) rotate(${ang})`} />;
};
const polar = (p: readonly [number, number], len: number, deg: number) => [p[0] + len * Math.cos((deg * Math.PI) / 180), p[1] + len * Math.sin((deg * Math.PI) / 180)] as const;

// ------------------------------------------------------------------ side view

export const SideSeat: React.FC<{ id: string }> = ({ id }) => (
  <g>
    <rect x={-98} y={-336} width={14} height={404} rx={7} fill="#353c49" />
    <rect x={-86} y={-262} width={48} height={276} rx={16} fill={`url(#${id}-seat)`} />
    <rect x={-94} y={-356} width={60} height={110} rx={20} fill="#323a47" />
    <rect x={-90} y={-380} width={52} height={32} rx={14} fill="#4b5462" />
    <rect x={-86} y={-2} width={184} height={28} rx={11} fill="#2a303a" />
    <rect x={-66} y={26} width={124} height={40} rx={17} fill={`url(#${id}-motor)`} />
    <path d="M -24 66 L 16 66 L 26 90 L -34 90 Z" fill="#16191f" />
    <rect x={78} y={6} width={30} height={22} rx={8} fill={`url(#${id}-stripes)`} />
  </g>
);

export const RocketFlame: React.FC<{ id: string; t: number; power: number }> = ({ id, t, power }) => {
  if (power <= 0.01) return null;
  const len = power * (220 + 40 * noise(t * 14, 3)), w = 34 + 10 * power;
  return (
    <g transform="translate(-4 88)">
      <ellipse cx={0} cy={len * 0.32} rx={w * 1.8} ry={len * 0.45} fill="#ff7a2a" opacity={0.18 * power} />
      <path d={`M ${-w / 2} 0 C ${-w / 2} ${len * 0.4} -6 ${len * 0.85} 0 ${len} C 6 ${len * 0.85} ${w / 2} ${len * 0.4} ${w / 2} 0 Z`} fill={`url(#${id}-flame)`} />
    </g>
  );
};

/**
 * legDrop: 0 seated, 1 hanging from a parachute. arms: 0 hands in the lap,
 * 1 up on the risers. The near arm and leg are drawn; the far ones hide.
 */
export const SidePilot: React.FC<{ id: string; legDrop?: number; arms?: number; glow?: number }> = ({ id, legDrop = 0, arms = 0, glow = 0 }) => {
  const hip = [-10, -14] as const;
  const knee = polar(hip, 150, lerp(-6, 74, legDrop));
  const ankle = polar(knee, 140, lerp(84, 98, legDrop));
  const shoulder = [-22, -188] as const;
  const elbow = polar(shoulder, 112, lerp(72, -78, arms));
  const hand = polar(elbow, 108, lerp(6, -96, arms));
  const footAng = lerp(0, 18, legDrop);
  return (
    <g>
      {/* thigh, shin and boot */}
      <Limb a={hip} b={knee} w={54} fill={`url(#${id}-suit)`} />
      <Limb a={knee} b={ankle} w={44} fill={SUIT} />
      <rect x={-20} y={-18} width={66} height={34} rx={14} fill={BOOT} transform={`translate(${ankle[0]} ${ankle[1]}) rotate(${footAng})`} />
      {/* torso, harness, the mask's hose */}
      <path d="M -58 -4 L -64 -190 C -60 -214 -24 -222 4 -212 C 22 -196 28 -150 26 -100 C 26 -60 30 -30 34 -4 Z" fill={`url(#${id}-suit)`} />
      <path d="M -8 -208 L 12 -206 L 30 -12 L 10 -12 Z" fill={STRAP} />
      <rect x={-58} y={-34} width={94} height={18} rx={6} fill={STRAP} />
      <path d="M 26 -204 C 46 -170 40 -130 22 -110" fill="none" stroke="#3a3f45" strokeWidth={13} strokeLinecap="round" strokeDasharray="5 3" />
      {/* helmet, visor, mask */}
      <circle cx={-18} cy={-254} r={50} fill={`url(#${id}-helmet)`} />
      <path d="M 4 -290 C 30 -278 40 -252 34 -230 L 2 -230 C 8 -250 6 -270 -8 -288 Z" fill={`url(#${id}-visor)`} />
      <path d="M 10 -284 C 22 -276 28 -264 30 -252 L 24 -252 C 22 -264 16 -274 8 -280 Z" fill="#ffffff" opacity={0.3} />
      <path d="M 14 -234 C 38 -234 46 -216 42 -200 C 30 -190 14 -190 4 -200 Z" fill="#6b7178" />
      {glow > 0 && <circle cx={-6} cy={-240} r={70} fill="#ff3030" opacity={0.18 * glow} />}
      {/* the near arm and glove */}
      <Limb a={shoulder} b={elbow} w={44} fill={SUIT} />
      <Limb a={elbow} b={hand} w={38} fill={SUIT_D} />
      <circle cx={hand[0]} cy={hand[1]} r={21} fill={GLOVE} />
    </g>
  );
};
/** Where the side-view pilot's shoulders are (the risers and the drogue attach there). */
export const SIDE_SHOULDER = [-22, -196] as const;

// ------------------------------------------------------------------ front view

/** Two-bone reach from the shoulder to the hand; the elbow bends outward (side = -1 left, 1 right). */
function elbowFor(s: readonly [number, number], h: readonly [number, number], a: number, b: number, side: number) {
  const dx = h[0] - s[0], dy = h[1] - s[1], d = clamp(Math.hypot(dx, dy), Math.abs(a - b) + 1, a + b - 1);
  const ang = Math.atan2(dy, dx), cosA = (a * a + d * d - b * b) / (2 * a * d), A = Math.acos(clamp(cosA, -1, 1));
  const e = ang - side * A;
  return [s[0] + a * Math.cos(e), s[1] + a * Math.sin(e)] as const;
}

export const FRONT = { handle: [0, 66] as const, rest: [96, 34] as const };

/**
 * reach (0..1): the gloves travel from the thighs to the handle; pull (0..1):
 * the handle comes up out of the seat. glow (0..1): the red warning light on
 * the visor.
 */
export const FrontPilot: React.FC<{ id: string; reach: number; pull: number; glow?: number; shake?: number }> = ({ id, reach, pull, glow = 0 }) => {
  const lift = 84 * pull, handle = [0, FRONT.handle[1] - lift] as const;
  const arms = [-1, 1].map(side => {
    const s = [side * 126, -280] as const;
    const target = [lerp(side * FRONT.rest[0], side * 30, reach), lerp(FRONT.rest[1], handle[1] + 6, reach)] as const;
    return { side, s, h: target, e: elbowFor(s, target, 168, 162, side) };
  });
  return (
    <g>
      {/* the seat behind */}
      <rect x={-174} y={-470} width={18} height={540} rx={9} fill="#2e3440" />
      <rect x={156} y={-470} width={18} height={540} rx={9} fill="#2e3440" />
      <rect x={-160} y={-462} width={320} height={500} rx={30} fill={`url(#${id}-seat)`} />
      <rect x={-118} y={-566} width={236} height={150} rx={40} fill="#323a47" />
      <rect x={-84} y={-548} width={168} height={100} rx={30} fill="#3d4655" />
      <rect x={-72} y={-596} width={144} height={42} rx={18} fill="#4b5462" />
      {/* torso and harness */}
      <path d="M -128 -290 C -132 -200 -120 -90 -110 -20 L 110 -20 C 120 -90 132 -200 128 -290 C 90 -320 -90 -320 -128 -290 Z" fill={`url(#${id}-suit)`} />
      <path d="M -86 -306 L -56 -306 L 8 -104 L -20 -104 Z" fill={STRAP} />
      <path d="M 86 -306 L 56 -306 L -8 -104 L 20 -104 Z" fill={STRAP} />
      <rect x={-112} y={-62} width={224} height={28} rx={10} fill={STRAP} />
      <circle cx={0} cy={-108} r={24} fill="#a3abb5" /><circle cx={0} cy={-108} r={12} fill="#6b737d" />
      <path d="M 0 -320 C 6 -270 52 -250 50 -190" fill="none" stroke="#3a3f45" strokeWidth={22} strokeLinecap="round" strokeDasharray="7 4" />
      {/* helmet, visor (red when the warning light flashes), mask */}
      <ellipse cx={0} cy={-398} rx={86} ry={94} fill={`url(#${id}-helmet)`} />
      <path d="M -74 -420 C -60 -446 60 -446 74 -420 L 70 -372 C 40 -360 -40 -360 -70 -372 Z" fill={`url(#${id}-visor)`} />
      <path d="M -50 -426 C -20 -440 20 -440 44 -430 L 40 -422 C 16 -430 -16 -430 -46 -418 Z" fill="#ffffff" opacity={0.3} />
      <path d="M -74 -420 C -60 -446 60 -446 74 -420 L 70 -372 C 40 -360 -40 -360 -70 -372 Z" fill="#ff3434" opacity={0.35 * glow} />
      <path d="M -42 -362 C -30 -372 30 -372 42 -362 L 34 -322 C 20 -308 -20 -308 -34 -322 Z" fill="#6b7178" />
      <circle cx={0} cy={-338} r={10} fill="#4d5359" />
      {/* thighs and knees toward the camera, the seat's front edge and the handle between them */}
      {[-1, 1].map(s => <path key={s} d={`M ${s * 36} -44 L ${s * 112} -44 L ${s * 154} 118 L ${s * 46} 118 Z`} fill={`url(#${id}-suit)`} />)}
      <rect x={-62} y={30} width={124} height={44} rx={12} fill="#1f242c" />
      <line x1={0} y1={92} x2={0} y2={handle[1] + 24} stroke="#121418" strokeWidth={7} />
      <path d={`M -46 ${handle[1] - 26} h 92 a 24 24 0 0 1 24 24 v 4 a 24 24 0 0 1 -24 24 h -92 a 24 24 0 0 1 -24 -24 v -4 a 24 24 0 0 1 24 -24 Z
                M -30 ${handle[1] - 10} h 60 a 8 8 0 0 1 8 8 v 4 a 8 8 0 0 1 -8 8 h -60 a 8 8 0 0 1 -8 -8 v -4 a 8 8 0 0 1 8 -8 Z`}
        fill={`url(#${id}-stripes)`} fillRule="evenodd" />
      {[-1, 1].map(s => (
        <g key={s}>
          <circle cx={s * 100} cy={128} r={72} fill={SUIT} />
          <ellipse cx={s * 92} cy={104} rx={44} ry={26} fill="#ffffff" opacity={0.1} />
        </g>
      ))}
      {/* arms and gloves */}
      {arms.map(({ side, s, e, h }) => (
        <g key={side}>
          <Limb a={s} b={e} w={56} fill={SUIT} />
          <Limb a={e} b={h} w={50} fill={SUIT_D} />
          <circle cx={h[0]} cy={h[1]} r={32} fill={GLOVE} />
          <circle cx={h[0] - side * 18} cy={h[1] + 10} r={14} fill={GLOVE} />
        </g>
      ))}
    </g>
  );
};
