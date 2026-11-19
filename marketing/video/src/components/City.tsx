// A generic night city drawn in SVG: three flat rows of buildings, an empty
// street in perspective, street lamps and one blinking amber light. Nothing in
// it is taken from a game or a real place; every size comes from a seeded
// random number, so each render is the same.
import React from 'react';
import {random} from 'remotion';
import {HEIGHT, WIDTH} from '../theme';

const HORIZON = 1180;
const ROAD_TOP_HALF = 54;
const ROAD_BOTTOM_HALF = 500;
const CENTER = WIDTH / 2;

type Building = {x: number; w: number; h: number; id: string};
type LitWindow = {x: number; y: number; w: number; h: number; offAt: number; warm: boolean};

const makeRow = (
  seed: string,
  from: number,
  to: number,
  width: [number, number],
  height: (centerX: number, roll: number) => number,
  gap: number,
): Building[] => {
  const out: Building[] = [];
  let x = from;
  let i = 0;
  while (x < to) {
    const w = width[0] + random(`${seed}-w-${i}`) * (width[1] - width[0]);
    out.push({x, w, h: height(x + w / 2, random(`${seed}-h-${i}`)), id: `${seed}-${i}`});
    x += w + gap;
    i++;
  }
  return out;
};

const sideness = (x: number): number => Math.min(1, Math.abs(x - CENTER) / 420);

const FAR = makeRow('far', -20, WIDTH, [70, 150], (x, r) => 190 + r * 300 + sideness(x) * 90, 2);
const MID = makeRow('mid', -30, WIDTH, [90, 170], (x, r) => 150 + r * 250 + sideness(x) * 260, 6);
const NEAR = [
  ...makeRow('near-l', -40, 300, [120, 190], (_x, r) => 470 + r * 300, 10),
  ...makeRow('near-r', 790, WIDTH + 40, [120, 190], (_x, r) => 470 + r * 300, 10),
];

const CELL_W = 26;
const CELL_H = 34;
const WIN_W = 12;
const WIN_H = 18;

// A few windows are lit when the short opens; most of those go dark in the
// first seconds.
const litWindows = (rows: Building[], chance: number): LitWindow[] => {
  const out: LitWindow[] = [];
  for (const b of rows) {
    const cols = Math.floor((b.w - 14) / CELL_W);
    const lines = Math.floor((b.h - 30) / CELL_H);
    const pad = (b.w - cols * CELL_W) / 2;
    for (let c = 0; c < cols; c++) {
      for (let l = 0; l < lines; l++) {
        const key = `${b.id}-${c}-${l}`;
        if (random(`lit-${key}`) > chance) continue;
        const stays = random(`stay-${key}`) < 0.22;
        out.push({
          x: b.x + pad + c * CELL_W + (CELL_W - WIN_W) / 2,
          y: HORIZON - b.h + 22 + l * CELL_H,
          w: WIN_W,
          h: WIN_H,
          offAt: stays ? Infinity : 6 + random(`off-${key}`) * 70,
          warm: random(`warm-${key}`) < 0.75,
        });
      }
    }
  }
  return out;
};

const MID_LIT = litWindows(MID, 0.1);
const NEAR_LIT = litWindows(NEAR, 0.12);

const STARS = new Array(90).fill(0).map((_, i) => ({
  x: random(`star-x-${i}`) * WIDTH,
  y: random(`star-y-${i}`) * 820,
  r: 0.8 + random(`star-r-${i}`) * 1.8,
  phase: random(`star-p-${i}`) * Math.PI * 2,
}));

// Depth 0 is the horizon, 1 the bottom edge of the frame.
const roadHalf = (d: number): number => ROAD_TOP_HALF + (ROAD_BOTTOM_HALF - ROAD_TOP_HALF) * d;
const depthY = (d: number): number => HORIZON + (HEIGHT - HORIZON) * d;

const LAMP_DEPTHS = [0.09, 0.2, 0.4, 0.74];
const DASHES = new Array(11).fill(0).map((_, i) => {
  const d0 = Math.pow((i + 0.35) / 11, 1.9);
  const d1 = Math.pow((i + 0.8) / 11, 1.9);
  return {d0, d1};
});

const Windows: React.FC<{list: LitWindow[]; frame: number}> = ({list, frame}) => (
  <>
    {list.map((w, i) => {
      const on = frame < w.offAt ? 1 : Math.max(0, 1 - (frame - w.offAt) / 4);
      if (on <= 0) return null;
      return (
        <rect
          key={i}
          x={w.x}
          y={w.y}
          width={w.w}
          height={w.h}
          rx={1.5}
          fill={w.warm ? '#ffc56b' : '#9ad1ff'}
          opacity={0.9 * on}
        />
      );
    })}
  </>
);

const Row: React.FC<{rows: Building[]; fill: string; pattern?: string}> = ({rows, fill, pattern}) => (
  <>
    {rows.map((b) => (
      <g key={b.id}>
        <rect x={b.x} y={HORIZON - b.h} width={b.w} height={b.h + 4} fill={fill} />
        {pattern ? (
          <rect
            x={b.x + (b.w - Math.floor((b.w - 14) / CELL_W) * CELL_W) / 2}
            y={HORIZON - b.h + 22}
            width={Math.floor((b.w - 14) / CELL_W) * CELL_W}
            height={Math.floor((b.h - 30) / CELL_H) * CELL_H}
            fill={`url(#${pattern})`}
          />
        ) : null}
        {random(`roof-${b.id}`) < 0.45 ? (
          <rect
            x={b.x + b.w * (0.2 + random(`roof-x-${b.id}`) * 0.5)}
            y={HORIZON - b.h - 26}
            width={4}
            height={26}
            fill={fill}
          />
        ) : null}
      </g>
    ))}
  </>
);

const Lamp: React.FC<{d: number; side: -1 | 1; glow: number}> = ({d, side, glow}) => {
  const baseX = CENTER + side * (roadHalf(d) + 34 * d + 8);
  const baseY = depthY(d);
  const pole = 430 * d + 14;
  const arm = 70 * d + 4;
  const headX = baseX - side * arm;
  const headY = baseY - pole;
  const stroke = Math.max(2, 11 * d);
  return (
    <g>
      <ellipse
        cx={headX - side * 30 * d}
        cy={baseY + 6 * d}
        rx={230 * d + 14}
        ry={54 * d + 4}
        fill="url(#lamp-pool)"
        opacity={0.5 * glow}
      />
      <path
        d={`M ${baseX} ${baseY} L ${baseX} ${headY + 10 * d} Q ${baseX} ${headY} ${headX} ${headY}`}
        stroke="#05060d"
        strokeWidth={stroke}
        strokeLinecap="round"
        fill="none"
      />
      <circle cx={headX} cy={headY} r={300 * d + 26} fill="url(#lamp-glow)" opacity={0.85 * glow} />
      <ellipse cx={headX} cy={headY + 3 * d} rx={18 * d + 3} ry={7 * d + 2} fill="#ffe2b0" opacity={0.25 + 0.75 * glow} />
    </g>
  );
};

export const City: React.FC<{frame: number}> = ({frame}) => {
  const blink = Math.floor(frame / 15) % 2 === 0 ? 1 : 0.12;
  // The nearest lamp on the left stutters now and then.
  const stutter = random(`stutter-${Math.floor(frame / 3)}`) < 0.16 ? 0.35 : 1;
  const signalY = HORIZON - 96;

  return (
    <svg width={WIDTH} height={HEIGHT} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} style={{display: 'block'}}>
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#04050d" />
          <stop offset="0.38" stopColor="#0a0e25" />
          <stop offset="0.6" stopColor="#1a1740" />
          <stop offset="0.64" stopColor="#2a1c44" />
          <stop offset="1" stopColor="#0a0a12" />
        </linearGradient>
        <radialGradient id="horizon-glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#f97316" stopOpacity="0.5" />
          <stop offset="0.45" stopColor="#b4452a" stopOpacity="0.18" />
          <stop offset="1" stopColor="#f97316" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="lamp-glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#ffd9a0" stopOpacity="0.95" />
          <stop offset="0.12" stopColor="#ffb866" stopOpacity="0.5" />
          <stop offset="0.45" stopColor="#f97316" stopOpacity="0.12" />
          <stop offset="1" stopColor="#f97316" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="lamp-pool" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#ffc98a" stopOpacity="0.55" />
          <stop offset="1" stopColor="#ffc98a" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="moon-glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#dfe7ff" stopOpacity="0.35" />
          <stop offset="1" stopColor="#dfe7ff" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="road" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#15151f" />
          <stop offset="1" stopColor="#0a0a10" />
        </linearGradient>
        <linearGradient id="ground" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1b1a2a" />
          <stop offset="1" stopColor="#0c0c14" />
        </linearGradient>
        <linearGradient id="haze" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1a1740" stopOpacity="0" />
          <stop offset="0.75" stopColor="#2a1c44" stopOpacity="0.55" />
          <stop offset="1" stopColor="#2a1c44" stopOpacity="0" />
        </linearGradient>
        <mask id="crescent">
          <rect width={WIDTH} height={400} fill="#fff" />
          <circle cx={258} cy={114} r={43} fill="#000" />
        </mask>
        <pattern id="win-mid" width={CELL_W} height={CELL_H} patternUnits="userSpaceOnUse">
          <rect x={(CELL_W - WIN_W) / 2} y={0} width={WIN_W} height={WIN_H} rx={1.5} fill="#1a1f42" />
        </pattern>
        <pattern id="win-near" width={CELL_W} height={CELL_H} patternUnits="userSpaceOnUse">
          <rect x={(CELL_W - WIN_W) / 2} y={0} width={WIN_W} height={WIN_H} rx={1.5} fill="#111530" />
        </pattern>
      </defs>

      <rect width={WIDTH} height={HEIGHT} fill="url(#sky)" />

      {STARS.map((s, i) => (
        <circle
          key={i}
          cx={s.x}
          cy={s.y}
          r={s.r}
          fill="#dfe7ff"
          opacity={(0.25 + 0.55 * (0.5 + 0.5 * Math.sin(frame / 14 + s.phase))) * (1 - s.y / 900)}
        />
      ))}

      <circle cx={236} cy={128} r={170} fill="url(#moon-glow)" />
      <circle cx={236} cy={128} r={46} fill="#e9eeff" mask="url(#crescent)" />

      <ellipse cx={CENTER} cy={HORIZON - 30} rx={620} ry={330} fill="url(#horizon-glow)" />

      <Row rows={FAR} fill="#161a3c" />
      <rect x={0} y={HORIZON - 420} width={WIDTH} height={420} fill="url(#haze)" />
      <Row rows={MID} fill="#0d1028" pattern="win-mid" />
      <Windows list={MID_LIT} frame={frame} />
      <Row rows={NEAR} fill="#080a18" pattern="win-near" />
      <Windows list={NEAR_LIT} frame={frame} />

      {/* Ground, pavement and the empty road. */}
      <rect x={0} y={HORIZON} width={WIDTH} height={HEIGHT - HORIZON} fill="url(#ground)" />
      <polygon
        points={`${CENTER - ROAD_TOP_HALF},${HORIZON} ${CENTER + ROAD_TOP_HALF},${HORIZON} ${CENTER + ROAD_BOTTOM_HALF},${HEIGHT} ${CENTER - ROAD_BOTTOM_HALF},${HEIGHT}`}
        fill="url(#road)"
      />
      {[-1, 1].map((side) => (
        <line
          key={side}
          x1={CENTER + side * ROAD_TOP_HALF}
          y1={HORIZON}
          x2={CENTER + side * ROAD_BOTTOM_HALF}
          y2={HEIGHT}
          stroke="#3a3950"
          strokeWidth={3}
        />
      ))}
      {DASHES.map((dash, i) => {
        const w0 = 1.5 + 9 * dash.d0;
        const w1 = 1.5 + 9 * dash.d1;
        const y0 = depthY(dash.d0);
        const y1 = depthY(dash.d1);
        return (
          <polygon
            key={i}
            points={`${CENTER - w0},${y0} ${CENTER + w0},${y0} ${CENTER + w1},${y1} ${CENTER - w1},${y1}`}
            fill="#c9b27a"
            opacity={0.5}
          />
        );
      })}

      {/* One amber light, blinking over a junction nobody is waiting at. */}
      <line x1={CENTER - 120} y1={signalY - 26} x2={CENTER + 120} y2={signalY - 26} stroke="#05060d" strokeWidth={3} />
      <rect x={CENTER - 9} y={signalY - 26} width={18} height={40} rx={5} fill="#05060d" />
      <circle cx={CENTER} cy={signalY - 6} r={46} fill="url(#lamp-glow)" opacity={0.7 * blink} />
      <circle cx={CENTER} cy={signalY - 6} r={6} fill="#ffb347" opacity={blink} />

      {LAMP_DEPTHS.map((d, i) => (
        <React.Fragment key={d}>
          <Lamp d={d} side={-1} glow={i === LAMP_DEPTHS.length - 1 ? stutter : 1} />
          <Lamp d={d} side={1} glow={1} />
        </React.Fragment>
      ))}
    </svg>
  );
};
