/**
 * A night city over water, our own: a low sun cut by slits, three layers of
 * towers with lit windows, palms in front, the sun's light on the water.
 * `power` runs it from lit and warm (1) to dark and cold (0): windows go out
 * in a cascade, the sun dies down, the sky turns steel blue.
 *
 * Drawn around a horizon line: x from the frame's centre, y from the horizon
 * (up is negative). Deterministic — every tower and window comes from a seed.
 */
import { random } from 'remotion';
import { clamp, lerp, noise } from '../../kit/motion';
import { mix } from '../fx/color';

type Tower = { x: number; w: number; h: number; top: number; windows: { x: number; y: number; thr: number }[] };

function towers(seed: string, from: number, to: number, wMin: number, wMax: number, hMin: number, hMax: number, lit: number): Tower[] {
  const out: Tower[] = [];
  let x = from, i = 0;
  while (x < to) {
    const r = (k: string) => random(`${seed}-${i}-${k}`);
    const w = wMin + (wMax - wMin) * r('w');
    const open = 0.5 + 0.5 * Math.min(1, Math.abs(x + w / 2) / 430);       // lower toward the middle, where the sun is
    const h = (hMin + (hMax - hMin) * Math.pow(r('h'), 1.6)) * open;
    const windows = [];
    if (lit > 0) {
      const cols = Math.max(1, Math.floor((w - 16) / 24)), rows = Math.max(1, Math.floor((h - 24) / 30));
      for (let c = 0; c < cols; c++) for (let q = 0; q < rows; q++) {
        if (random(`${seed}-${i}-${c}-${q}`) < lit) windows.push({ x: 10 + c * 24, y: 16 + q * 30, thr: random(`${seed}-${i}-${c}-${q}-t`) });
      }
    }
    out.push({ x, w, h, top: Math.floor(r('t') * 4), windows });
    x += w + 6 + 30 * r('g');
    i++;
  }
  return out;
}
const FAR = towers('far', -1300, 1300, 70, 150, 200, 520, 0);
const MID = towers('mid', -1300, 1300, 60, 130, 140, 400, 0.2);
const NEAR = towers('near', -1300, 1300, 80, 170, 60, 240, 0.26);

const Layer: React.FC<{ list: Tower[]; fill: string; scale: number; power: number; glow: string }> = ({ list, fill, scale, power, glow }) => (
  <g>
    {list.map((b, k) => {
      const h = b.h * scale;
      return (
        <g key={k} transform={`translate(${b.x} ${-h})`}>
          <rect width={b.w} height={h + 4} fill={fill} />
          {b.top === 1 && <rect x={b.w * 0.2} y={-22} width={b.w * 0.6} height={24} fill={fill} />}
          {b.top === 2 && <rect x={b.w * 0.46} y={-64} width={5} height={66} fill={fill} />}
          {b.top === 3 && <polygon points={`0,0 ${b.w * 0.55},-30 ${b.w},0`} fill={fill} />}
          {b.windows.map((w, j) => (w.y < h - 12 && power > w.thr * 0.92
            ? <rect key={j} x={w.x} y={w.y} width={11} height={15} fill={glow} opacity={0.55 + 0.45 * random(`wo-${k}-${j}`)} />
            : null))}
        </g>
      );
    })}
  </g>
);

const Palm: React.FC<{ x: number; h: number; t: number; flip?: boolean }> = ({ x, h, t, flip }) => {
  const sway = 3 * Math.sin(t * 1.3 + x), top = [26 * (flip ? -1 : 1) + sway * 2, -h] as const;
  const frond = (ang: number, len: number, k: number) => {
    const a = ((ang + sway * 0.6) * Math.PI) / 180, ex = top[0] + len * Math.cos(a), ey = top[1] + len * Math.sin(a) + len * 0.34;
    const mx = top[0] + len * 0.55 * Math.cos(a), my = top[1] + len * 0.55 * Math.sin(a) - len * 0.14;
    return <path key={k} d={`M ${top[0]} ${top[1]} Q ${mx} ${my - 16} ${ex} ${ey} Q ${mx} ${my + 14} ${top[0]} ${top[1] + 6} Z`} fill="#04050a" />;
  };
  return (
    <g transform={`translate(${x} 0)`}>
      <path d={`M -8 6 Q ${top[0] * 0.3} ${-h * 0.5} ${top[0] - 5} ${top[1]} L ${top[0] + 5} ${top[1]} Q ${top[0] * 0.3 + 12} ${-h * 0.5} 9 6 Z`} fill="#04050a" />
      {[-168, -138, -100, -62, -28, 4, 196].map((a, k) => frond(a, h * (0.36 + 0.06 * (k % 3)), k))}
    </g>
  );
};

export const Skyline: React.FC<{ t: number; power: number; W: number; H: number; horizon: number; sunR: number; scale?: number }> = ({ t, power, W, H, horizon, sunR, scale = 1 }) => {
  const p = clamp(power), cx = W / 2;
  const warm = '#ffd9a0', slits = [0.1, 0.24, 0.39, 0.55, 0.72, 0.9];
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <linearGradient id="sk-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={mix('#03060d', '#08060f', p)} />
          <stop offset="0.62" stopColor={mix('#071223', '#2a0c22', p)} />
          <stop offset="1" stopColor={mix('#12233c', '#7a1f24', p)} />
        </linearGradient>
        <linearGradient id="sk-sun" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={mix('#56708f', '#ffd27a', p)} /><stop offset="0.45" stopColor={mix('#3a5272', '#f97316', p)} />
          <stop offset="1" stopColor={mix('#22344d', '#ef4444', p)} />
        </linearGradient>
        <radialGradient id="sk-haze" cx="0.5" cy="1" r="0.75">
          <stop offset="0" stopColor={mix('#3d5f8a', '#ff8a3c', p)} stopOpacity={lerp(0.22, 0.6, p)} />
          <stop offset="1" stopColor={mix('#3d5f8a', '#ff8a3c', p)} stopOpacity={0} />
        </radialGradient>
        <linearGradient id="sk-water" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={mix('#0a1626', '#2a0f1c', p)} /><stop offset="1" stopColor="#030408" />
        </linearGradient>
        <mask id="sk-slits">
          <circle cx={0} cy={0} r={sunR} fill="#ffffff" />
          {slits.map((s, k) => <rect key={k} x={-sunR} y={sunR * (s - 0.02) + ((t * 9) % (sunR * 0.14))} width={sunR * 2} height={3 + k * 3.2} fill="#000000" />)}
        </mask>
      </defs>
      <rect width={W} height={horizon} fill="url(#sk-sky)" />
      {Array.from({ length: 46 }, (_, k) => (
        <circle key={k} cx={W * random(`st-x${k}`)} cy={horizon * 0.8 * random(`st-y${k}`)} r={0.8 + 1.4 * random(`st-r${k}`)} fill="#ffffff"
          opacity={(0.25 + 0.5 * random(`st-o${k}`)) * (0.7 + 0.3 * Math.sin(t * 3 + k))} />
      ))}
      <rect x={0} y={horizon - sunR * 2.4} width={W} height={sunR * 2.4} fill="url(#sk-haze)" />
      <g transform={`translate(${cx} ${horizon - sunR * 0.62})`}>
        <circle r={sunR * 1.5} fill={mix('#3d5f8a', '#ff7a2f', p)} opacity={lerp(0.05, 0.18, p)} />
        <circle r={sunR} fill="url(#sk-sun)" mask="url(#sk-slits)" opacity={lerp(0.32, 1, p)} />
      </g>
      <g transform={`translate(${cx} ${horizon})`}>
        <Layer list={FAR} fill={mix('#0c1524', '#2a1226', p)} scale={scale} power={p} glow={warm} />
        <Layer list={MID} fill={mix('#080e19', '#170b18', p)} scale={scale} power={p} glow={warm} />
        <Layer list={NEAR} fill="#05070c" scale={scale} power={p} glow={mix('#9fb8d8', warm, clamp(p * 2))} />
      </g>
      {/* the water: the sun's streak, ripples */}
      <rect x={0} y={horizon} width={W} height={H - horizon} fill="url(#sk-water)" />
      {Array.from({ length: 16 }, (_, k) => {
        const y = horizon + 14 + k * k * 1.9 + 6 * k, w = sunR * (1.5 - k * 0.07) * (0.8 + 0.2 * noise(t * 1.4, k));
        return <rect key={k} x={cx - w / 2 + 14 * noise(t * 0.9, k + 30)} y={y} width={w} height={4 + k * 0.8} rx={3}
          fill={mix('#4f6f99', '#ff9a4a', p)} opacity={lerp(0.1, 0.5, p) * (1 - k / 18)} />;
      })}
      {Array.from({ length: 22 }, (_, k) => {
        const y = horizon + 10 + (H - horizon) * random(`rp-y${k}`), w = 60 + 220 * random(`rp-w${k}`);
        return <rect key={k} x={((W + w) * ((random(`rp-x${k}`) + t * 0.02 * (0.5 + random(`rp-v${k}`))) % 1)) - w} y={y} width={w} height={2} fill="#ffffff" opacity={0.05} />;
      })}
      <g transform={`translate(${cx} ${horizon + 6})`}>
        <Palm x={-W * 0.42} h={420 * scale} t={t} />
        <Palm x={-W * 0.3} h={300 * scale} t={t} flip />
        <Palm x={W * 0.4} h={380 * scale} t={t} flip />
      </g>
    </svg>
  );
};
