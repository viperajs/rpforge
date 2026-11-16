/**
 * The sailor: our own flat character in a bright survival suit — rounded
 * shapes and soft gradients, no outlines. Origin at the feet (y up is
 * negative), about 560 units tall. One `inflate` value (0..1) puffs the suit,
 * the hood and the legs; arms swing from the shoulders.
 *
 * Arm angles are degrees away from hanging straight down, positive = outward
 * and up (90 = level, 180 = straight up); a negative angle crosses the body.
 */
import { lerp } from '../../kit/motion';

export type Pose = {
  id: string;
  inflate?: number;
  armL?: number; armR?: number;     // screen-left / screen-right arm
  armRFront?: boolean;              // draw the right arm over the torso (it crosses the body)
  blink?: number;                   // 0 open .. 1 shut
  lookX?: number; lookY?: number;   // -1..1
  mouth?: number;                   // 0 calm .. 1 an "o"
  wet?: number;                     // 0..1 water on the visor
};

const SUIT_L = '#ff8a3d', SUIT = '#f56a1f', SUIT_D = '#d9480f', TAPE = '#e7ebf1', DARK = '#262a33', DARK_L = '#3a404c';

/** Where the shoulders and gloves are, in the sailor's own coordinates. */
export function sailorGeometry(inflate = 0) {
  const i = inflate;
  const torsoW = 104 * (1 + 0.3 * i), torsoTop = -430 - 22 * i, torsoBot = -206 + 6 * i;
  const shoulderY = torsoTop + 30;
  return {
    torsoW, torsoTop, torsoBot, shoulderY,
    shoulderL: [-(torsoW - 8), shoulderY] as const, shoulderR: [torsoW - 8, shoulderY] as const,
    armLen: 188, hoodY: -486 - 18 * i, hoodR: 86 * (1 + 0.24 * i),
    connector: [34 * (1 + 0.2 * i), -372 - 10 * i] as const,
  };
}
/** The glove's centre for a right-arm angle (sailor coordinates). */
export function gloveR(angle: number, inflate = 0) {
  const g = sailorGeometry(inflate), a = (angle * Math.PI) / 180;
  return [g.shoulderR[0] + g.armLen * Math.sin(a), g.shoulderR[1] + g.armLen * Math.cos(a)] as const;
}

// side 1 = the screen-left arm (positive angles swing it left), -1 = the screen-right arm.
const Arm: React.FC<{ x: number; y: number; angle: number; side: 1 | -1; id: string; inflate: number }> = ({ x, y, angle, side, id, inflate }) => {
  const w = 58 * (1 + 0.18 * inflate), len = 188;
  return (
    <g transform={`translate(${x} ${y}) rotate(${side * angle})`}>
      <rect x={-w / 2} y={-18} width={w} height={len + 6} rx={w / 2} fill={`url(#${id}-suit)`} />
      <rect x={-w / 2} y={len * 0.48} width={w} height={14} fill={TAPE} opacity={0.92} />
      <circle cx={0} cy={len} r={29} fill={DARK} />
      <circle cx={-8 * side} cy={len - 8} r={11} fill={DARK_L} />
    </g>
  );
};

export const Sailor: React.FC<Pose> = ({ id, inflate = 0, armL = 12, armR = 12, armRFront = false, blink = 0, lookX = 0, lookY = 0, mouth = 0, wet = 0 }) => {
  const i = inflate, g = sailorGeometry(i);
  const legW = 54 * (1 + 0.16 * i), legX = 47;
  const tw = g.torsoW, tt = g.torsoTop, tb = g.torsoBot, th = tb - tt;
  const eyeH = 9 * (1 - 0.9 * blink);
  const armRight = <Arm x={g.shoulderR[0]} y={g.shoulderR[1]} angle={armR} side={-1} id={id} inflate={i} />;
  return (
    <g>
      <defs>
        <linearGradient id={`${id}-suit`} x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor={SUIT_L} /><stop offset="0.55" stopColor={SUIT} /><stop offset="1" stopColor={SUIT_D} /></linearGradient>
        <radialGradient id={`${id}-hood`} cx="0.38" cy="0.32" r="0.75"><stop offset="0" stopColor={SUIT_L} /><stop offset="0.6" stopColor={SUIT} /><stop offset="1" stopColor={SUIT_D} /></radialGradient>
        <radialGradient id={`${id}-face`} cx="0.45" cy="0.38" r="0.7"><stop offset="0" stopColor="#f7d2b0" /><stop offset="1" stopColor="#dca37c" /></radialGradient>
        <linearGradient id={`${id}-visor`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#ffffff" stopOpacity={0.42} /><stop offset="0.45" stopColor="#cfe9ff" stopOpacity={0.12} /><stop offset="1" stopColor="#7fb8e6" stopOpacity={0.22} /></linearGradient>
      </defs>
      {/* legs and boots */}
      {[-1, 1].map(s => (
        <g key={s}>
          <rect x={s * legX - legW / 2} y={-236} width={legW} height={206} rx={legW / 2} fill={`url(#${id}-suit)`} />
          <rect x={s * legX - legW / 2} y={-126} width={legW} height={13} fill={TAPE} opacity={0.92} />
          <rect x={s * legX - 33} y={-50} width={66} height={50} rx={20} fill={DARK} />
          <rect x={s * legX - 33} y={-50} width={66} height={14} rx={7} fill={DARK_L} />
        </g>
      ))}
      {/* arms behind the torso */}
      <Arm x={g.shoulderL[0]} y={g.shoulderL[1]} angle={armL} side={1} id={id} inflate={i} />
      {!armRFront && armRight}
      {/* torso: suit, reflective band, the chest air connector */}
      <rect x={-tw} y={tt} width={tw * 2} height={th} rx={lerp(64, 96, i)} fill={`url(#${id}-suit)`} />
      <ellipse cx={-tw * 0.42} cy={tt + th * 0.3} rx={tw * 0.42} ry={th * 0.28} fill="#ffffff" opacity={0.08 + 0.14 * i} />
      <rect x={-tw} y={tt + th * 0.5} width={tw * 2} height={20} fill={TAPE} opacity={0.92} />
      <circle cx={g.connector[0]} cy={g.connector[1]} r={17} fill={DARK} />
      <circle cx={g.connector[0]} cy={g.connector[1]} r={10} fill="#9aa4b2" />
      <circle cx={g.connector[0]} cy={g.connector[1]} r={5} fill={DARK} />
      {armRFront && armRight}
      {/* hood, collar, face window */}
      <ellipse cx={0} cy={tt + 6} rx={74 * (1 + 0.2 * i)} ry={20} fill={SUIT_D} />
      <circle cx={0} cy={g.hoodY} r={g.hoodR} fill={`url(#${id}-hood)`} />
      <ellipse cx={-g.hoodR * 0.45} cy={g.hoodY - g.hoodR * 0.45} rx={g.hoodR * 0.32} ry={g.hoodR * 0.2} fill="#ffffff" opacity={0.1 + 0.12 * i} transform={`rotate(-30 ${-g.hoodR * 0.45} ${g.hoodY - g.hoodR * 0.45})`} />
      <ellipse cx={0} cy={g.hoodY + 4} rx={60} ry={66} fill="#3b2a24" />
      <ellipse cx={0} cy={g.hoodY + 6} rx={50} ry={56} fill={`url(#${id}-face)`} />
      {/* eyes, brows, mouth */}
      {[-1, 1].map(s => (
        <g key={s}>
          <ellipse cx={s * 17 + lookX * 5} cy={g.hoodY - 2 + lookY * 4} rx={6.5} ry={Math.max(0.8, eyeH)} fill="#1d2129" />
          <rect x={s * 17 - 9} y={g.hoodY - 24 - 2 * mouth} width={18} height={5} rx={2.5} fill="#5b3a2c"
            transform={`rotate(${s * (-8 - 6 * mouth)} ${s * 17} ${g.hoodY - 22})`} />
        </g>
      ))}
      {mouth > 0.5
        ? <ellipse cx={0} cy={g.hoodY + 26} rx={7} ry={9} fill="#7a3a32" />
        : <rect x={-8} y={g.hoodY + 23} width={16} height={5} rx={2.5} fill="#9b4b40" />}
      {/* the visor over the face, bluer under water */}
      <ellipse cx={0} cy={g.hoodY + 4} rx={60} ry={66} fill={`url(#${id}-visor)`} />
      <ellipse cx={0} cy={g.hoodY + 4} rx={60} ry={66} fill="#2d8bc4" opacity={0.28 * wet} />
      <path d={`M ${-38} ${g.hoodY - 38} Q ${-10} ${g.hoodY - 56} ${24} ${g.hoodY - 46} L ${18} ${g.hoodY - 36} Q ${-8} ${g.hoodY - 44} ${-32} ${g.hoodY - 28} Z`} fill="#ffffff" opacity={0.35} />
    </g>
  );
};
