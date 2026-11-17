/**
 * The two parachutes, seen from the side: domes of alternating orange and
 * white panels (no insignia), lines drawn as fine strokes to one point below.
 * Each is drawn with that point at the origin and the canopy above it, and
 * `open` (0..1, may overshoot) inflates it from a narrow bundle.
 */
const ORANGE = '#f97316', ORANGE_D = '#d9590f', WHITE = '#f6f2ea';

function Dome({ id, w, h, gores, open }: { id: string; w: number; h: number; gores: number; open: number }) {
  const sx = Math.max(0.08, open), sy = 0.55 + 0.45 * Math.min(1.2, open);
  const dome = `M ${-w} 0 C ${-w} ${-h * 1.3} ${w} ${-h * 1.3} ${w} 0 C ${w * 0.6} ${-h * 0.12} ${w * 0.2} ${h * 0.08} 0 0 C ${-w * 0.2} ${h * 0.08} ${-w * 0.6} ${-h * 0.12} ${-w} 0 Z`;
  return (
    <g transform={`scale(${sx} ${sy})`}>
      <defs><clipPath id={`${id}-dome`}><path d={dome} /></clipPath></defs>
      <path d={dome} fill={WHITE} />
      <g clipPath={`url(#${id}-dome)`}>
        {Array.from({ length: gores }, (_, k) => {
          const x0 = -w + (2 * w * k) / gores, x1 = -w + (2 * w * (k + 1)) / gores;
          return k % 2 === 0 ? <rect key={k} x={x0} y={-h * 1.4} width={x1 - x0} height={h * 1.6} fill={ORANGE} /> : null;
        })}
        <ellipse cx={-w * 0.35} cy={-h * 0.75} rx={w * 0.45} ry={h * 0.3} fill="#ffffff" opacity={0.18} />
        <rect x={-w} y={-h * 0.3} width={w * 2} height={h * 0.5} fill="#000000" opacity={0.12} />
      </g>
      {/* the skirt's shadow side */}
      <path d={`M ${-w} 0 C ${-w * 0.6} ${-h * 0.12} ${-w * 0.2} ${h * 0.08} 0 0 C ${w * 0.2} ${h * 0.08} ${w * 0.6} ${-h * 0.12} ${w} 0 L ${w} ${-h * 0.08} C ${w * 0.6} ${-h * 0.2} ${-w * 0.6} ${-h * 0.2} ${-w} ${-h * 0.08} Z`}
        fill={ORANGE_D} opacity={0.35} />
    </g>
  );
}

/** Lines from the skirt to the point (0, len) below it, `n` of them. */
function Lines({ w, len, n, open }: { w: number; len: number; n: number; open: number }) {
  const sx = Math.max(0.08, open);
  return (
    <g>
      {Array.from({ length: n }, (_, k) => {
        const x = (-w + (2 * w * k) / (n - 1)) * sx;
        return <line key={k} x1={x} y1={0} x2={0} y2={len} stroke="#e8e4dc" strokeWidth={2.5} opacity={0.75} />;
      })}
    </g>
  );
}

/** The small stabilising chute: its point at the origin, the canopy `len` above. */
export const Drogue: React.FC<{ id: string; open: number; len?: number; sway?: number }> = ({ id, open, len = 230, sway = 0 }) => (
  <g transform={`rotate(${sway})`}>
    <g transform={`translate(0 ${-len})`}>
      <Lines w={70} len={len} n={5} open={open} />
      <Dome id={`${id}-d`} w={70} h={56} gores={6} open={open} />
    </g>
  </g>
);

/** The main canopy: its risers' point at the origin, the canopy `len` above. */
export const MainChute: React.FC<{ id: string; open: number; len?: number; sway?: number }> = ({ id, open, len = 560, sway = 0 }) => (
  <g transform={`rotate(${sway})`}>
    <g transform={`translate(0 ${-len})`}>
      <Lines w={360} len={len} n={9} open={open} />
      <Dome id={`${id}-m`} w={360} h={230} gores={10} open={open} />
    </g>
  </g>
);

/** The main canopy still bagged: a short streamer of fabric pulled out above the pack. */
export const Streamer: React.FC<{ len: number; t: number }> = ({ len, t }) => {
  if (len <= 1) return null;
  const pts: string[] = [];
  for (let k = 0; k <= 10; k++) { const y = -len * (k / 10); pts.push(`${10 * Math.sin(t * 18 + k)} ${y}`); }
  return (
    <g>
      <path d={`M ${pts.join(' L ')}`} fill="none" stroke={ORANGE} strokeWidth={26} strokeLinecap="round" />
      <path d={`M ${pts.join(' L ')}`} fill="none" stroke={WHITE} strokeWidth={8} strokeLinecap="round" strokeDasharray="22 18" />
    </g>
  );
};
