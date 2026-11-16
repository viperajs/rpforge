/**
 * Scenes 2–5a, inside the escape chamber: one set, four framings.
 *
 *  2  (chamber → "The suit")  wide: the sailor climbs up through the floor
 *     hatch, steps forward and it swings shut behind him; he reaches the hose
 *     to the wall valve and plugs it in; the valve light goes red → green on
 *     "supply".
 *  3  (→ "Then")  close on the upper body: the suit and the hood fill up.
 *  4  (→ "The hatch")  wide again: water rises from the floor vents to over
 *     his head and on to the ceiling.
 *  5a (→ "and")  close on the top hatch: the wheel spins, the hatch opens to
 *     the sea above and light pours in.
 *
 * Drawn on the 1080×1080 stage, origin at its centre: the floor at y=420, the
 * ceiling at y=-320, the chamber's walls at x=±330, the hull's top at y=-480
 * with the sea above it. The HUD chips for 3–5a come from `chamberChips`
 * (Short draws them over everything).
 */
import { random } from 'remotion';
import type { ChipSpec } from '../../kit/Chip';
import { useLayout } from '../../kit/layout';
import { arc, bump, clamp, ease, easeIn, easeOut, lerp, noise, prog } from '../../kit/motion';
import { Gradient, Stage } from '../../kit/Stage';
import { BubbleDefs, Bubbles } from '../art/Bubbles';
import { Sailor, gloveR, sailorGeometry } from '../art/Sailor';
import { CUE, CUT } from '../timing';
import { Rays, alarmLight } from './Hook';

const FLOOR = 420, CEIL = -320, WALL = 330, HULL = CEIL - 160;
const TILT_F = 0.14, TILT_C = 0.2;                         // how flat the floor and the ceiling look (ry / rx)
const HOLE = { y: FLOOR - 16, r: 112 };                     // the lower hatch, at the back of the floor
const STAND = FLOOR + 18;                                   // where his feet are once he has stepped forward
const REACH = 104;                                          // the arm's angle with the hose at the socket
const [GX, GY] = gloveR(REACH);
export const SOCKET = [GX, STAND + GY] as const;          // where the hose plugs in, on the wall valve
const FULL = CEIL - 40;                                     // the water level once the chamber is full

// ---------------------------------------------------------------- timeline

/** Each framing: the stage point (fx, fy) the camera holds at a spot of the frame, slowly pushing in. */
function camera(t: number, portrait: boolean) {
  if (t < CUT.inflate) return { zoom: lerp(1.2, 1.27, ease(prog(t, CUT.chamber, CUT.inflate))), fx: 0, fy: 50, at: [0.5, portrait ? 0.4 : 0.45] as [number, number] };
  if (t < CUT.flood) return { zoom: lerp(2.1, 2.22, ease(prog(t, CUT.inflate, CUT.flood))), fx: 55, fy: -40, at: [0.5, portrait ? 0.36 : 0.4] as [number, number] };
  if (t < CUT.hatch) return { zoom: lerp(1.15, 1.22, ease(prog(t, CUT.flood, CUT.hatch))), fx: 0, fy: 30, at: [0.5, portrait ? 0.4 : 0.45] as [number, number] };
  return { zoom: lerp(2.0, 2.12, ease(prog(t, CUT.hatch, CUT.water))), fx: 0, fy: -330, at: [0.5, portrait ? 0.328 : 0.3] as [number, number] };
}

/** The water's surface: under the floor until the vents open, then up to the ceiling by "outside". */
export function waterLevel(t: number) {
  if (t < CUE.floodFrom) return FLOOR + 80;
  return lerp(FLOOR + 14, FULL, ease(prog(t, CUE.floodFrom, CUE.match)));
}
/** 0..1, how far the suit has filled. */
export const inflation = (t: number) => ease(prog(t, CUE.fillFrom, CUE.fillTo));
/** The top hatch: the wheel's turn (radians) and how far the lid has swung open (0..1). */
const wheelTurn = (t: number) => Math.PI * 2.5 * ease(prog(t, CUE.spinFrom, CUE.open - 0.04));
const lidOpen = (t: number) => easeOut(prog(t, CUE.open, CUE.open + 0.4));
/** The lower hatch: how far it has swung shut behind him (0..1). */
const lowerShut = (t: number) => ease(prog(t, CUE.climbed + 0.2, CUE.climbed + 0.6));

const blinks = () => [CUT.chamber + 1.9, CUE.plugged + 0.45, CUT.inflate + 0.3, CUT.flood + 0.55, CUE.match - 0.7];

function sailorAt(t: number) {
  const g0 = sailorGeometry(0);
  // climbing up through the lower hatch, hands pushing on its rim, then a step forward
  const rise = ease(prog(t, CUE.climb, CUE.climbed));
  const step = ease(prog(t, CUE.climbed - 0.1, CUE.climbed + 0.3));
  let y = lerp(HOLE.y + 640, HOLE.y, rise) + (STAND - HOLE.y) * step;
  const shoulder = y + g0.shoulderY;
  const onRim = Math.min(115, (Math.acos(clamp((HOLE.y - 24 - shoulder) / g0.armLen, -1, 1)) * 180) / Math.PI);
  const stand = ease(prog(t, CUE.climbed - 0.3, CUE.climbed + 0.2));
  let armL = lerp(onRim, 14, stand), armR = lerp(onRim, 14, stand);
  // the hose: reach it to the valve, plug it in, let go
  const reach = ease(prog(t, CUE.reach, CUE.plugged - 0.1));
  const letGo = ease(prog(t, CUE.plugged + 0.3, CUE.plugged + 0.85));
  armR = lerp(lerp(armR, REACH, reach), 24, letGo);
  const inflate = inflation(t);
  // under water the suit lifts him a little and his arms float out
  const level = waterLevel(t), waist = y - 250, faceY = y - 486 - 18 * inflate;
  const under = clamp((waist - level) / 260);
  y += -14 * under + 4 * Math.sin(t * 2.3) * under;
  armL += 16 * under; armR += 12 * under * letGo;
  // the hatch opens: he starts to rise toward it
  y -= 170 * easeIn(prog(t, CUE.open + 0.08, CUT.water));
  const look = reach * (1 - letGo);
  return {
    x: 0, y, step,
    pose: {
      inflate, armL, armR,
      blink: Math.max(0, ...blinks().map(b => arc(t, b, b + 0.16))),
      lookX: 0.85 * look,
      lookY: -0.2 * look + 0.45 * arc(t, CUE.fillFrom, CUE.fillTo + 0.2) - 0.8 * (t > CUT.flood ? clamp((faceY + 40 - level) / 120) : 0),
      wet: clamp((faceY + 60 - level) / 80),
    },
    gloveRight: gloveR(armR, inflate),
    plugged: t >= CUE.plugged - 0.1,
  };
}

/** The HUD above the scene: suit pressure while it fills, then inside vs outside while it floods. */
export function chamberChips(t: number): { chips: ChipSpec[]; show: number } {
  if (t >= CUT.inflate && t < CUT.flood) {
    const p = Math.round(100 * inflation(t));
    return { chips: [{ label: 'SUIT PRESSURE', value: `${p}%`, good: p >= 100, pulse: bump(t, CUE.fillTo, 5) }],
      show: easeOut(prog(t, CUT.inflate + 0.05, CUT.inflate + 0.35)) * (1 - prog(t, CUT.flood - 0.18, CUT.flood)) };
  }
  if (t >= CUT.flood && t < CUT.water) {
    const inside = lerp(1, 8, ease(prog(t, CUE.floodFrom, CUE.match))), good = t >= CUE.match, pulse = bump(t, CUE.match, 5);
    return {
      chips: [{ label: 'INSIDE', value: inside.toFixed(1), dot: '#7cc4f0', good, pulse }, { label: 'OUTSIDE', value: '8.0', dot: '#7cc4f0', good, pulse }],
      show: easeOut(prog(t, CUT.flood + 0.05, CUT.flood + 0.35)) * (1 - prog(t, CUT.water - 0.2, CUT.water)),
    };
  }
  return { chips: [], show: 0 };
}

// ---------------------------------------------------------------- hinged discs

/** A lid lying in the floor (seen from a little above), hinged on its back edge and lifted by `phi`
 *  radians; draw it as a circle of radius R at the origin inside this transform. */
function floorLid(cy: number, R: number, phi: number) {
  const k = TILT_F * Math.cos(phi) - Math.sqrt(1 - TILT_F * TILT_F) * Math.sin(phi);
  return `matrix(1 0 0 ${k} 0 ${cy - TILT_F * R}) translate(0 ${R})`;
}
/** A lid in the ceiling (seen from a little below), hinged on its left edge and swung up by `phi`. */
function ceilingLid(R: number, phi: number) {
  return `matrix(${Math.cos(phi)} ${-Math.sin(phi) * Math.sqrt(1 - TILT_C * TILT_C)} 0 ${TILT_C} ${-R} ${CEIL}) translate(${R} 0)`;
}

// ---------------------------------------------------------------- the set

/** The submarine's dark structure around the chamber, and the sea above its hull. */
const Surround: React.FC<{ t: number }> = ({ t }) => (
  <g>
    <rect x={-1500} y={-2200} width={3000} height={2200 + HULL} fill="url(#ch-sea-out)" />
    <g clipPath="url(#ch-above-hull)"><g transform={`translate(0 ${HULL - 520})`}><Rays t={t} strength={0.16} id="ch" /></g></g>
    <rect x={-1500} y={HULL} width={3000} height={3000} fill="#0b1017" />
    <rect x={-1500} y={HULL} width={3000} height={10} fill="#4a596b" />
    <rect x={-1500} y={HULL + 10} width={3000} height={26} fill="#2a3542" />
    {Array.from({ length: 12 }, (_, k) => <rect key={k} x={-1500} y={HULL + 130 + k * 160} width={3000} height={22} fill="#111823" />)}
    {[-1180, -900, -620, 560, 860, 1140].map((x, k) => (
      <g key={k}>
        <rect x={x} y={HULL + 36} width={44 - (k % 2) * 14} height={3000} fill="url(#ch-pipe)" opacity={0.7} />
        {Array.from({ length: 5 }, (_, j) => <rect key={j} x={x - 6} y={HULL + 200 + j * 420 + k * 60} width={56 - (k % 2) * 14} height={18} rx={4} fill="#1d2631" />)}
      </g>
    ))}
    <circle cx={-760} cy={-120} r={9} fill="#3ad29f" opacity={0.6} />
    <circle cx={760} cy={260} r={9} fill="#ffb347" opacity={0.5} />
  </g>
);

/** The back of the chamber: a steel cylinder seen from inside, its ring seams and rivets, a warm lamp. */
const BackWall: React.FC = () => (
  <g>
    <rect x={-WALL} y={CEIL - 10} width={WALL * 2} height={FLOOR - CEIL + 20} fill="url(#ch-wall)" />
    <rect x={-WALL} y={CEIL - 10} width={WALL * 2} height={FLOOR - CEIL + 20} fill="url(#ch-lamp)" />
    {[-150, 40, 230].map((y, k) => (
      <g key={k}>
        <rect x={-WALL} y={y} width={WALL * 2} height={16} fill="#25303c" opacity={0.75} />
        <rect x={-WALL} y={y} width={WALL * 2} height={4} fill="#7c8da1" opacity={0.22} />
        {Array.from({ length: 13 }, (_, j) => <circle key={j} cx={-300 + j * 50} cy={y + 9} r={4} fill="#8796a8" opacity={0.35} />)}
      </g>
    ))}
    <rect x={-46} y={CEIL + 36} width={92} height={26} rx={12} fill="#3a4552" />
    <rect x={-34} y={CEIL + 44} width={68} height={14} rx={7} fill="#ffe2b0" />
  </g>
);

/** The air supply on the right wall: a pipe from the ceiling, a red hand wheel, the light, the socket. */
const Valve: React.FC<{ t: number }> = ({ t }) => {
  const [x, y] = SOCKET, green = t >= CUE.green;
  const tone = green ? '#34d399' : '#ff4b4b';
  const glow = green ? 0.9 + 0.4 * bump(t, CUE.green, 3) : 0.35 + 0.65 * alarmLight(t);   // red pulses with the alarm
  const turn = 140 * ease(prog(t, CUE.green - 0.45, CUE.green));
  return (
    <g>
      <rect x={x - 13} y={CEIL} width={26} height={y - 150 - CEIL} fill="url(#ch-pipe)" />
      <rect x={x - 44} y={y - 160} width={88} height={190} rx={18} fill="#4d5b6b" />
      <rect x={x - 44} y={y - 160} width={30} height={190} rx={15} fill="#ffffff" opacity={0.06} />
      <g transform={`translate(${x} ${y - 112}) rotate(${turn})`}>
        <circle r={30} fill="#c2412d" />
        <circle r={21} fill="#4d5b6b" />
        {[0, 60, 120].map(a => <rect key={a} x={-26} y={-4} width={52} height={8} rx={4} fill="#c2412d" transform={`rotate(${a})`} />)}
        <circle r={8} fill="#8b2a1c" />
      </g>
      <circle cx={x} cy={y - 58} r={42} fill={tone} opacity={0.18 * glow} />
      <circle cx={x} cy={y - 58} r={14} fill={tone} opacity={0.6 + 0.4 * Math.min(1, glow)} />
      <circle cx={x - 4} cy={y - 62} r={4.5} fill="#ffffff" opacity={0.6} />
      {green && <circle cx={x} cy={y - 58} r={14 + 60 * prog(t, CUE.green, CUE.green + 0.5)} fill="none" stroke={tone} strokeWidth={4} opacity={0.6 * (1 - prog(t, CUE.green, CUE.green + 0.5))} />}
      <circle cx={x} cy={y} r={19} fill="#1c222b" />
      <circle cx={x} cy={y} r={11} fill="#8f9bab" />
      <circle cx={x} cy={y} r={5} fill="#1c222b" />
      {t >= CUE.plugged - 0.1 && <circle cx={x} cy={y} r={20 + 46 * prog(t, CUE.plugged - 0.1, CUE.plugged + 0.3)} fill="none" stroke="#ffffff" strokeWidth={3} opacity={0.5 * (1 - prog(t, CUE.plugged - 0.1, CUE.plugged + 0.3))} />}
    </g>
  );
};

/** The floor, seen a little from above, with the lower hatch: open and lit from below, then shut. */
const Floor: React.FC<{ t: number }> = ({ t }) => {
  const shut = lowerShut(t), phi = (1 - shut) * Math.PI * 0.5;
  return (
    <g>
      <rect x={-WALL} y={FLOOR} width={WALL * 2} height={1400} fill="#151c25" />
      <ellipse cx={0} cy={FLOOR} rx={WALL} ry={WALL * TILT_F} fill="url(#ch-floor)" />
      {[-220, 220].map(x => <ellipse key={x} cx={x} cy={FLOOR + 14} rx={36} ry={8} fill="#0c1118" />)}
      <ellipse cx={0} cy={HOLE.y} rx={HOLE.r + 14} ry={(HOLE.r + 14) * TILT_F} fill="#5b6a7c" />
      <ellipse cx={0} cy={HOLE.y} rx={HOLE.r} ry={HOLE.r * TILT_F} fill="#0a0d12" />
      <ellipse cx={0} cy={HOLE.y} rx={HOLE.r} ry={HOLE.r * TILT_F} fill="url(#ch-below)" opacity={1 - shut} />
      {/* the lid, standing up on its hinge behind the hatch until it swings shut */}
      <g transform={floorLid(HOLE.y, HOLE.r, phi)}>
        <circle r={HOLE.r + 4} fill="url(#ch-lid)" />
        <circle r={HOLE.r * 0.55} fill="#7e8ea1" opacity={0.35} />
      </g>
    </g>
  );
};

/** The top hatch: the passage through the hull (dark, then the lit sea), the ring, the lid and its wheel. */
const TopHatch: React.FC<{ t: number }> = ({ t }) => {
  const open = lidOpen(t), turn = (wheelTurn(t) * 180) / Math.PI, phi = open * 1.3, R = 150;
  const n = [26 * Math.sin(phi), 26 * Math.cos(phi) * Math.sqrt(1 - TILT_C * TILT_C)];   // along the lid's normal
  return (
    <g>
      <rect x={-WALL - 40} y={HULL} width={WALL * 2 + 80} height={CEIL - HULL} fill="#1a222d" />
      <rect x={-WALL - 40} y={CEIL - 14} width={WALL * 2 + 80} height={14} fill="#3b4756" />
      <rect x={-R} y={HULL - 4} width={R * 2} height={CEIL - HULL + 4} fill="#0f151d" />
      <rect x={-R} y={HULL - 4} width={R * 2} height={CEIL - HULL + 4} fill="url(#ch-passage)" opacity={open} />
      <rect x={-R} y={HULL - 4} width={R * 2} height={CEIL - HULL + 4} fill="url(#ch-trunk)" />
      <ellipse cx={0} cy={HULL} rx={R * 2.2} ry={R * 1.3} fill="url(#ch-opening)" opacity={open} />
      <ellipse cx={0} cy={CEIL} rx={R + 22} ry={(R + 22) * TILT_C} fill="#4f5d6e" />
      <ellipse cx={0} cy={CEIL} rx={R} ry={R * TILT_C} fill="#0f151d" />
      <ellipse cx={0} cy={CEIL} rx={R} ry={R * TILT_C} fill="url(#ch-sea)" opacity={open} />
      <g transform={ceilingLid(R, phi)}>
        <circle r={R} fill="url(#ch-lid)" />
        <circle cx={-30} r={R * 0.5} fill="#ffffff" opacity={0.06} />
      </g>
      {/* the hand wheel on the lid's underside, turning on the hatch's axis */}
      <g transform={`translate(${n[0]} ${n[1]})`}>
        <g transform={ceilingLid(R, phi)}>
          <g transform={`rotate(${turn})`}>
            <path d="M -82 0 A 82 82 0 1 0 82 0 A 82 82 0 1 0 -82 0 Z M -66 0 A 66 66 0 1 1 66 0 A 66 66 0 1 1 -66 0 Z" fill="#e0b03a" fillRule="evenodd" />
            <rect x={-70} y={-6} width={140} height={12} rx={6} fill="#b88a2c" />
            <rect x={-6} y={-70} width={12} height={140} rx={6} fill="#b88a2c" />
            <circle r={16} fill="#2a333f" />
          </g>
        </g>
      </g>
    </g>
  );
};

function waterSurface(t: number) {
  const level = waterLevel(t), pts: string[] = [];
  for (let x = -WALL; x <= WALL; x += 20) pts.push(`${x},${level + 7 * Math.sin(x / 38 + t * 4.2) + 4 * Math.sin(x / 21 - t * 3.1)}`);
  return { level, pts, body: `M ${-WALL} ${FLOOR + 80} L ${pts.join(' L ')} L ${WALL} ${FLOOR + 80} Z` };
}
/** The water behind him: it takes the wall and the valve under. */
const WaterBehind: React.FC<{ t: number }> = ({ t }) => {
  const { level, body } = waterSurface(t);
  if (level > FLOOR + 40) return null;
  return <g clipPath="url(#ch-inside)"><path d={body} fill="url(#ch-water-back)" /></g>;
};
/** The water in front: a light tint over him, a moving surface, light patterns, bubbles; jets from the vents as it starts. */
const Water: React.FC<{ t: number; sx: number; sy: number }> = ({ t, sx, sy }) => {
  const { level, pts, body } = waterSurface(t);
  if (level > FLOOR + 40) return null;
  const surface = level > CEIL + 6;
  const jets = 1 - prog(t, CUE.floodFrom + 0.5, CUE.floodFrom + 1.4);
  const inf = inflation(t), hood = sy - 486 - 18 * inf - 86 * (1 + 0.24 * inf);
  return (
    <g clipPath="url(#ch-inside)">
      <path d={body} fill="url(#ch-water)" />
      {surface && <path d={`M ${pts.join(' L ')}`} fill="none" stroke="#c9f2ff" strokeWidth={6} opacity={0.6} />}
      {Array.from({ length: 7 }, (_, k) => {
        const y = lerp(level + 60, FLOOR - 20, random(`cau-y${k}`));
        if (y < level + 30) return null;
        return <ellipse key={k} cx={-260 + 520 * random(`cau-x${k}`) + 30 * noise(t * 0.9, k)} cy={y} rx={46 + 30 * random(`cau-r${k}`)} ry={10} fill="#d8f6ff" opacity={0.08 + 0.05 * noise(t * 1.4, k + 9)} />;
      })}
      {[-220, 220].map((x, k) => (
        <g key={x}>
          {jets > 0 && Array.from({ length: 6 }, (_, j) => (
            <ellipse key={j} cx={x + (j - 2.5) * 9 + 6 * Math.sin(t * 20 + j)} cy={FLOOR - 26 - 30 * j * jets} rx={7} ry={34 + 20 * random(`jet${k}${j}`)} fill="#e6fbff" opacity={0.5 * jets} />
          ))}
          <Bubbles id="ch" t={t} seed={`vent${k}`} n={14} x0={x - 30} x1={x + 30} y={FLOOR + 8} rise={Math.max(60, FLOOR - level)} r0={4} r1={12} speed={340} from={CUE.floodFrom} />
        </g>
      ))}
      {hood > level + 20 && <Bubbles id="ch" t={t} seed="hood" n={10} x0={sx - 12} x1={sx + 12} y={hood} rise={Math.max(40, hood - Math.max(level, CEIL) - 10)} r0={3} r1={8} speed={180} />}
    </g>
  );
};

/** Light shafts from the open hatch down into the flooded chamber, and the air rushing up and out. */
const HatchLight: React.FC<{ t: number }> = ({ t }) => {
  const open = lidOpen(t);
  if (open <= 0) return null;
  return (
    <g opacity={open}>
      <g clipPath="url(#ch-inside)">
        <path d={`M -150 ${CEIL} L 150 ${CEIL} L 300 ${FLOOR} L -300 ${FLOOR} Z`} fill="url(#ch-shaft)" />
        {[-90, -20, 60, 120].map((x, k) => (
          <path key={k} d={`M ${x - 14} ${CEIL} L ${x + 14} ${CEIL} L ${x * 1.9 + 34} ${FLOOR} L ${x * 1.9 - 10} ${FLOOR} Z`} fill="#e6f8ff" opacity={0.1 + 0.06 * noise(t * 2, k)} />
        ))}
      </g>
      <Bubbles id="ch" t={t} seed="rush" n={26} x0={-120} x1={120} y={CEIL + 260} rise={600} r0={4} r1={13} speed={800} from={CUE.open} />
    </g>
  );
};

const Hose: React.FC<{ t: number; s: ReturnType<typeof sailorAt> }> = ({ t, s }) => {
  // when the hatch opens he rises off the hose: its end stays where it was and sinks
  const free = t > CUE.open + 0.05, sc = free ? sailorAt(CUE.open + 0.05) : s;
  const g = sailorGeometry(sc.pose.inflate);
  const c = [sc.x + g.connector[0], sc.y + g.connector[1] + (free ? 150 * easeIn(prog(t, CUE.open + 0.05, CUE.open + 0.9)) : 0)];
  const e = s.plugged ? SOCKET : [s.x + s.gloveRight[0], s.y + s.gloveRight[1]];
  const d = `M ${c[0]} ${c[1]} C ${c[0] + 30} ${c[1] + 150}, ${e[0] - 10} ${e[1] + 170}, ${e[0]} ${e[1]}`;
  const flow = clamp((t - CUE.green) / 0.3) * (1 - prog(t, CUE.fillTo, CUE.fillTo + 0.4));
  return (
    <g>
      <path d={d} fill="none" stroke="#252c36" strokeWidth={19} strokeLinecap="round" />
      <path d={d} fill="none" stroke="#5c6878" strokeWidth={5} strokeLinecap="round" opacity={0.55} transform="translate(-4 -4)" />
      {flow > 0 && <path d={d} fill="none" stroke="#bdf3ff" strokeWidth={6} strokeLinecap="round" strokeDasharray="10 26" strokeDashoffset={t * 150} opacity={0.75 * flow} />}
      <rect x={e[0] - 15} y={e[1] - 15} width={30} height={30} rx={9} fill="#39424e" />
      <circle cx={c[0]} cy={c[1]} r={14} fill="#39424e" />
    </g>
  );
};

// ---------------------------------------------------------------- the scene

export const Chamber: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const cam = camera(t, L.portrait), s = sailorAt(t);
  const clunk = bump(t, CUE.open, 14), shake: [number, number] = [5 * clunk * Math.sin(t * 90), 4 * clunk * Math.cos(t * 77)];
  // below the floor he is hidden, except where he comes up through the hatch; once he has
  // stepped forward onto the floor the line moves with him
  const clipY = lerp(HOLE.y, STAND + 80, s.step);
  return (
    <Stage zoom={cam.zoom} fx={cam.fx} fy={cam.fy} at={cam.at} shake={shake} bg={<Gradient id="ch-bg" stops={[[0, '#0b1017'], [1, '#070a0f']]} />}>
      <defs>
        <BubbleDefs id="ch" />
        <linearGradient id="ch-wall" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#1f2833" /><stop offset="0.3" stopColor="#3b4857" /><stop offset="0.55" stopColor="#465567" /><stop offset="1" stopColor="#1c242e" />
        </linearGradient>
        <radialGradient id="ch-lamp" cx="0.5" cy="0.05" r="0.75">
          <stop offset="0" stopColor="#ffd9a3" stopOpacity={0.42} /><stop offset="0.5" stopColor="#ffb36b" stopOpacity={0.1} /><stop offset="1" stopColor="#ffb36b" stopOpacity={0} />
        </radialGradient>
        <linearGradient id="ch-pipe" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#2b3541" /><stop offset="0.4" stopColor="#566577" /><stop offset="1" stopColor="#222a34" />
        </linearGradient>
        <linearGradient id="ch-floor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#323d4a" /><stop offset="1" stopColor="#4d5b6c" />
        </linearGradient>
        <radialGradient id="ch-below" cx="0.5" cy="0.5" r="0.6">
          <stop offset="0" stopColor="#ffc27a" stopOpacity={0.85} /><stop offset="1" stopColor="#ff9a4d" stopOpacity={0.15} />
        </radialGradient>
        <linearGradient id="ch-lid" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#6b7a8c" /><stop offset="1" stopColor="#3e4a58" />
        </linearGradient>
        <radialGradient id="ch-sea" cx="0.5" cy="0.4" r="0.7">
          <stop offset="0" stopColor="#a8e3fb" /><stop offset="0.6" stopColor="#5db8e4" /><stop offset="1" stopColor="#2f8fc6" />
        </radialGradient>
        <linearGradient id="ch-passage" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#3f9bcc" /><stop offset="1" stopColor="#1d6f9f" />
        </linearGradient>
        <linearGradient id="ch-trunk" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#05080c" stopOpacity={0.7} /><stop offset="0.22" stopColor="#05080c" stopOpacity={0} />
          <stop offset="0.78" stopColor="#05080c" stopOpacity={0} /><stop offset="1" stopColor="#05080c" stopOpacity={0.7} />
        </linearGradient>
        <radialGradient id="ch-opening">
          <stop offset="0" stopColor="#bfeaff" stopOpacity={0.35} /><stop offset="1" stopColor="#bfeaff" stopOpacity={0} />
        </radialGradient>
        <linearGradient id="ch-sea-out" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0f4468" /><stop offset="1" stopColor="#072035" />
        </linearGradient>
        <linearGradient id="ch-water" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5cc2ea" stopOpacity={0.2} /><stop offset="1" stopColor="#1a6c96" stopOpacity={0.32} />
        </linearGradient>
        <linearGradient id="ch-water-back" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#2f93c4" stopOpacity={0.55} /><stop offset="1" stopColor="#0b4767" stopOpacity={0.75} />
        </linearGradient>
        <linearGradient id="ch-shaft" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#dff6ff" stopOpacity={0.45} /><stop offset="1" stopColor="#dff6ff" stopOpacity={0} />
        </linearGradient>
        <clipPath id="ch-inside"><rect x={-WALL} y={CEIL} width={WALL * 2} height={FLOOR - CEIL + 80} /></clipPath>
        <clipPath id="ch-above-hull"><rect x={-1500} y={-2200} width={3000} height={2200 + HULL} /></clipPath>
        <clipPath id="ch-above-floor">
          <rect x={-1500} y={-2000} width={3000} height={2000 + clipY} />
          <ellipse cx={0} cy={HOLE.y} rx={HOLE.r} ry={HOLE.r * TILT_F} />
        </clipPath>
      </defs>
      <Surround t={t} />
      <BackWall />
      <Valve t={t} />
      <Floor t={t} />
      <WaterBehind t={t} />
      <g clipPath="url(#ch-above-floor)">
        <g transform={`translate(${s.x} ${s.y})`}><Sailor id="ch-sailor" {...s.pose} /></g>
        <Hose t={t} s={s} />
      </g>
      <TopHatch t={t} />
      <Water t={t} sx={s.x} sy={s.y} />
      <HatchLight t={t} />
      {[-1, 1].map(k => <rect key={k} x={k > 0 ? WALL : -WALL - 44} y={HULL + 36} width={44} height={FLOOR - HULL + 120} fill="url(#ch-pipe)" />)}
    </Stage>
  );
};
