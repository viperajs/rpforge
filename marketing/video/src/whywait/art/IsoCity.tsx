/**
 * A city built block by block, our own, in isometric view. First the plan
 * draws itself on the ground; then every block rises as a wireframe and
 * fills in, low ones first and the towers last; at `lit` the windows and the
 * roof lines switch on in a wave from the back, and traffic starts to move.
 *
 * Drawn around the middle of the ground plan: about 940 wide, the ground
 * 480 tall, the tallest tower some 420 above the middle. Deterministic —
 * heights, windows and colours come from seeds.
 */
import { random } from 'remotion';
import { bump, clamp, lerp, prog } from '../../kit/motion';
import { backOut } from '../fx/Type';
import { K } from '../theme';

const N = 6, A = 78, B = 40, INSET = 0.74;
const FA = A * INSET, FB = B * INSET;
const RISE = 0.42;

type Win = { face: 0 | 1; u: number; y: number; thr: number; tone: string };
type Block = { i: number; j: number; x: number; y: number; h: number; neon: string; roof: number; cap: number; wins: Win[]; rank: number };

const NEON = [K.orange, K.amber, K.red, K.orange, K.amber, K.magenta, K.cyan];
const TONES = ['#ffd08a', '#ffd08a', '#ffb45c', '#ff8a3c', '#fff1d0'];
/** Grid position (may be fractional) → the ground point on screen. */
const at = (gi: number, gj: number): [number, number] => [(gi - gj) * A, (gi + gj - (N - 1)) * B];

const BLOCKS: Block[] = (() => {
  const out: Block[] = [];
  for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) {
    const r = (k: string) => random(`iso-${i}-${j}-${k}`);
    const d = Math.hypot(i - (N - 1) / 2, j - (N - 1) / 2) / 3.6;
    const depth = (i + j) / (2 * N - 2);                                  // 0 at the back, 1 at the front
    const h = Math.round(lerp(60, 350, Math.pow(1 - clamp(d), 1.3)) * (0.6 + 0.6 * r('h')) * lerp(1.2, 0.58, depth));
    const roof = r('roof') < 0.3 ? 1 : r('roof') < 0.52 ? 2 : r('roof') < 0.64 && h < 130 ? 3 : 0;
    const wins: Win[] = [];
    const rows = Math.floor((h - 20) / 27);
    for (const face of [0, 1] as const) for (let c = 0; c < 3; c++) for (let q = 0; q < rows; q++) {
      const k = `${face}-${c}-${q}`;
      if (r(`w${k}`) < 0.6) wins.push({ face, u: 0.2 + 0.3 * c, y: 12 + q * 27, thr: r(`t${k}`), tone: TONES[Math.floor(r(`c${k}`) * TONES.length)] });
    }
    const [x, y] = at(i, j);
    out.push({ i, j, x, y, h, neon: NEON[Math.floor(r('n') * NEON.length)], roof, cap: 26 + Math.round(34 * r('cap')), wins, rank: 0 });
  }
  [...out].sort((p, q) => p.h - q.h).forEach((b, k) => { b.rank = k / (out.length - 1); });
  return out.sort((p, q) => (p.i + p.j) - (q.i + q.j) || p.i - q.i);        // back to front
})();

/** The middle of a block's roof once it has risen, for a label to stand on. */
export function roofOf(i: number, j: number): [number, number] {
  const b = BLOCKS.find(q => q.i === i && q.j === j)!;
  return [b.x, b.y - b.h - (b.roof === 1 ? b.cap : 0)];
}
/** One box: left, right and top faces, as a wireframe (`solid` 0) or a building (1). */
const Box: React.FC<{ x: number; y: number; fa: number; fb: number; h: number; solid: number; neon: string; glow: number }> = ({ x, y, fa, fb, h, solid, neon, glow }) => {
  const left = `${x - fa},${y} ${x},${y + fb} ${x},${y + fb - h} ${x - fa},${y - h}`;
  const right = `${x},${y + fb} ${x + fa},${y} ${x + fa},${y - h} ${x},${y + fb - h}`;
  const top = `${x},${y - fb - h} ${x + fa},${y - h} ${x},${y + fb - h} ${x - fa},${y - h}`;
  const wire = 1 - solid;
  return (
    <g>
      <polygon points={left} fill="#1d1828" opacity={solid} />
      <polygon points={right} fill="#100d19" opacity={solid} />
      <polygon points={top} fill="#2b2438" opacity={solid} />
      {glow > 0.01 && <polygon points={left} fill="url(#iso-under)" opacity={glow * solid} />}
      {glow > 0.01 && <polygon points={right} fill="url(#iso-under)" opacity={glow * solid * 0.7} />}
      {wire > 0.01 && <g fill={neon} fillOpacity={0.1 * wire} stroke={neon} strokeOpacity={0.95 * wire} strokeWidth={2} strokeLinejoin="round">
        <polygon points={left} /><polygon points={right} /><polygon points={top} />
      </g>}
      <polygon points={top} fill="none" stroke={neon} strokeWidth={2.5} strokeLinejoin="round" opacity={solid * (0.25 + 0.75 * glow)} />
    </g>
  );
};

export const IsoCity: React.FC<{ t: number; from: number; lit: number }> = ({ t, from, lit }) => {
  const plan = prog(t, from, from + 0.5);
  const lines = [];
  for (let k = 0; k <= N; k++) {
    const p = clamp(plan * 2.2 - k * 0.12);
    const [x0, y0] = at(k - 0.5, -0.5), [x1, y1] = at(k - 0.5, N - 0.5), [x2, y2] = at(-0.5, k - 0.5), [x3, y3] = at(N - 0.5, k - 0.5);
    lines.push(<line key={`a${k}`} x1={x0} y1={y0} x2={lerp(x0, x1, p)} y2={lerp(y0, y1, p)} />);
    lines.push(<line key={`b${k}`} x1={x2} y1={y2} x2={lerp(x2, x3, p)} y2={lerp(y2, y3, p)} />);
  }
  const on = prog(t, lit, lit + 0.7);
  const ground = `${at(-0.5, -0.5)} ${at(N - 0.5, -0.5)} ${at(N - 0.5, N - 0.5)} ${at(-0.5, N - 0.5)}`;
  // traffic: lights running along the streets between the blocks
  const cars = [];
  for (let k = 0; k < 14 && on > 0; k++) {
    const r = (s: string) => random(`car-${k}-${s}`);
    const lane = 1 + Math.floor(r('lane') * (N - 1)) - 0.5, along = r('axis') > 0.5, dir = r('dir') > 0.5 ? 1 : -1;
    const q = (((t * (0.22 + 0.2 * r('v')) * dir + r('o')) % 1) + 1) % 1, pos = -0.5 + q * N, tail = pos - dir * 0.34;
    const [hx, hy] = along ? at(lane, pos) : at(pos, lane), [tx, ty] = along ? at(lane, tail) : at(tail, lane);
    const fade = Math.min(1, q * 8, (1 - q) * 8) * on;
    cars.push(<line key={`t${k}`} x1={tx} y1={ty} x2={hx} y2={hy} stroke={dir > 0 ? '#fff3d6' : K.red} strokeWidth={3} strokeLinecap="round" opacity={0.5 * fade} />);
    cars.push(<circle key={`h${k}`} cx={hx} cy={hy} r={4} fill={dir > 0 ? '#ffffff' : '#ff6a5a'} opacity={fade} />);
  }
  return (
    <g>
      <defs>
        <linearGradient id="iso-under" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={K.orange} stopOpacity={0} /><stop offset="0.55" stopColor={K.orange} stopOpacity={0.05} /><stop offset="1" stopColor="#ff7a2f" stopOpacity={0.5} />
        </linearGradient>
        <radialGradient id="iso-pool"><stop offset="0" stopColor={K.orange} stopOpacity={0.5} /><stop offset="1" stopColor={K.orange} stopOpacity={0} /></radialGradient>
      </defs>
      <polygon points={ground} fill="#0a0911" opacity={plan} />
      <ellipse cx={0} cy={0} rx={N * A * 0.95} ry={N * B * 0.95} fill="url(#iso-pool)" opacity={0.55 * on + 0.25 * bump(t, lit, 3)} />
      <g stroke={K.orange} strokeWidth={2} strokeLinecap="round" opacity={lerp(0.7, 0.28, on)}>{lines}</g>
      {cars}
      {BLOCKS.map(b => {
        const start = from + 0.15 + b.rank;
        if (t < start) return null;
        const grow = backOut(prog(t, start, start + RISE), 1.5), solid = prog(t, start + 0.26, start + 0.5);
        const h = Math.max(1, b.h * grow);
        const wave = lit + 0.45 * (b.i + b.j) / (2 * N - 2), glow = prog(t, wave, wave + 0.25);
        const cap = b.roof === 1 ? b.cap * prog(t, start + RISE - 0.1, start + RISE + 0.14) : 0;
        return (
          <g key={`${b.i}-${b.j}`}>
            <Box x={b.x} y={b.y} fa={FA} fb={FB} h={h} solid={solid} neon={b.neon} glow={glow} />
            {solid > 0.5 && glow > 0 && b.wins.map((w, k) => {
              if (t < wave + w.thr * 0.5) return null;
              const u0 = w.u - 0.1, u1 = w.u + 0.1, y0 = -b.h + w.y, y1 = y0 + 15;
              const px = (u: number) => (w.face === 0 ? b.x - FA + u * FA : b.x + u * FA);
              const py = (u: number, yd: number) => (w.face === 0 ? b.y + u * FB : b.y + FB - u * FB) + yd;
              const tw = 0.82 + 0.18 * Math.sin(t * (1.5 + 3 * w.thr) + k);
              return <polygon key={k} points={`${px(u0)},${py(u0, y0)} ${px(u1)},${py(u1, y0)} ${px(u1)},${py(u1, y1)} ${px(u0)},${py(u0, y1)}`}
                fill={w.tone} opacity={(w.face === 0 ? 1 : 0.62) * tw} />;
            })}
            {b.roof === 1 && cap > 1 && <Box x={b.x} y={b.y - h} fa={FA * 0.55} fb={FB * 0.55} h={cap} solid={solid} neon={b.neon} glow={glow} />}
            {b.roof === 2 && solid > 0.9 && <g opacity={solid}>
              <rect x={b.x - 1.5} y={b.y - h - 46} width={3} height={46} fill="#3a3148" />
              <circle cx={b.x} cy={b.y - h - 48} r={4} fill={K.red} opacity={glow * (0.4 + 0.6 * (Math.sin(t * 6 + b.i) > 0 ? 1 : 0.2))} />
            </g>}
            {b.roof === 3 && solid > 0.9 && <g opacity={solid * (0.35 + 0.65 * glow)}>
              <ellipse cx={b.x} cy={b.y - h} rx={FA * 0.46} ry={FB * 0.46} fill="none" stroke={K.amber} strokeWidth={2.5} />
            </g>}
          </g>
        );
      })}
    </g>
  );
};
