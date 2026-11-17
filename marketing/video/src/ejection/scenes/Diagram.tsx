/**
 * Scene 4b — the side-view diagram ("throwing the pilot clear of the tail.").
 * The jet as a flat profile on a navy grid that scrolls past (it flies on);
 * from "throwing" a green arc draws itself behind the seat as it climbs out of
 * the cockpit and back over the tail. When the seat passes the fin a marker
 * shows the gap; on "tail" the arc is whole and a check lands at its end.
 */
import { useLayout } from '../../kit/layout';
import { bump, clamp, ease, easeOut, lerp, prog } from '../../kit/motion';
import { Gradient, Stage } from '../../kit/Stage';
import { JET, Jet } from '../art/Jet';
import { CUE, CUT } from '../timing';

const GREEN = '#34d399';
const JX = 100, JY = 250, JS = 0.95;                       // where the jet's profile sits
const at = (p: readonly [number, number]) => [JX + JS * p[0], JY + JS * p[1]] as const;
const S = at(JET.seat), FIN = at(JET.finTop);
// the arc: up out of the cockpit, then back over the tail
const P = [S, [S[0] + 6, -280], [-20, -480], [-520, -360]] as const;
function bez(u: number) {
  const v = 1 - u;
  return [0, 1].map(k => v * v * v * P[0][k] + 3 * v * v * u * P[1][k] + 3 * v * u * u * P[2][k] + u * u * u * P[3][k]) as [number, number];
}
const SAMPLES = Array.from({ length: 201 }, (_, k) => bez(k / 200));
const LENGTHS = SAMPLES.map((p, k) => (k ? Math.hypot(p[0] - SAMPLES[k - 1][0], p[1] - SAMPLES[k - 1][1]) : 0)).reduce<number[]>((acc, d) => [...acc, (acc.at(-1) ?? 0) + d], []);
const TOTAL = LENGTHS[200];
/** The point a fraction `f` of the way along the arc (by length). */
function along(f: number) {
  const target = clamp(f) * TOTAL;
  let k = LENGTHS.findIndex(l => l >= target);
  if (k <= 0) return SAMPLES[0];
  const a = SAMPLES[k - 1], b = SAMPLES[k], w = (target - LENGTHS[k - 1]) / Math.max(1e-9, LENGTHS[k] - LENGTHS[k - 1]);
  return [lerp(a[0], b[0], w), lerp(a[1], b[1], w)] as [number, number];
}
// where the arc passes over the fin, and the fraction of the way it is there
const OVER = SAMPLES.reduce((best, p, k) => (Math.abs(p[0] - FIN[0]) < Math.abs(SAMPLES[best][0] - FIN[0]) ? k : best), 0);
const F_FIN = LENGTHS[OVER] / TOTAL;

const SeatIcon: React.FC<{ x: number; y: number; flame: number }> = ({ x, y, flame }) => (
  <g transform={`translate(${x} ${y}) scale(1.8)`}>
    {flame > 0.02 && <path d={`M -12 18 C -12 ${18 + 40 * flame} 0 ${18 + 70 * flame} 0 ${18 + 70 * flame} C 0 ${18 + 70 * flame} 12 ${18 + 40 * flame} 12 18 Z`} fill="#ffb347" opacity={0.9} />}
    <rect x={-22} y={-34} width={16} height={52} rx={6} fill="#e8fff6" />
    <rect x={-22} y={4} width={44} height={14} rx={6} fill="#e8fff6" />
    <circle cx={4} cy={-22} r={13} fill="#e8fff6" />
  </g>
);

export const Diagram: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const f = ease(prog(t, CUT.diagram + 0.05, CUE.tail));
  const seat = along(f);
  const over = f >= F_FIN, overAt = over ? CUT.diagram + 0.05 + (CUE.tail - CUT.diagram - 0.05) * F_FIN : Infinity;
  const marker = easeOut(prog(t, overAt, overAt + 0.3));
  const done = easeOut(prog(t, CUE.tail - 0.12, CUE.tail + 0.18)), pulse = bump(t, CUE.tail - 0.12, 4);
  const scroll = (t * 160) % 80;
  const zoom = lerp(0.9, 0.95, ease(prog(t, CUT.diagram, CUT.descent)));
  const d = `M ${SAMPLES.map(p => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(' L ')}`;
  return (
    <Stage zoom={zoom} fx={-10} fy={-40} at={[0.5, L.portrait ? 0.42 : 0.42]} bg={<Gradient id="dg-bg" stops={[[0, '#0d1f36'], [1, '#06101d']]} />}>
      <defs>
        <filter id="dg-glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="8" /></filter>
      </defs>
      {/* the grid, scrolling past as the jet flies on */}
      {Array.from({ length: 40 }, (_, k) => <rect key={`v${k}`} x={-1600 + k * 80 - scroll} y={-1200} width={2} height={2600} fill="#7fb0e0" opacity={0.08} />)}
      {Array.from({ length: 32 }, (_, k) => <rect key={`h${k}`} x={-1600} y={-1200 + k * 80} width={3200} height={2} fill="#7fb0e0" opacity={0.08} />)}
      <g transform={`translate(${JX} ${JY}) scale(${JS})`}><Jet id="dg-jet" flat="#7d9cc2" canopy={false} /></g>
      {/* the arc so far: a glow under it, the line, the seat at its head */}
      <path d={d} fill="none" stroke={GREEN} strokeWidth={22} strokeLinecap="round" opacity={0.35 + 0.3 * pulse}
        strokeDasharray={`${TOTAL}`} strokeDashoffset={TOTAL * (1 - f)} filter="url(#dg-glow)" />
      <path d={d} fill="none" stroke={GREEN} strokeWidth={9} strokeLinecap="round" strokeDasharray={`${TOTAL}`} strokeDashoffset={TOTAL * (1 - f)} />
      {/* the gap over the fin */}
      {marker > 0 && (
        <g opacity={marker}>
          <rect x={FIN[0] - 2} y={SAMPLES[OVER][1] + 24} width={4} height={(FIN[1] - SAMPLES[OVER][1] - 40) * marker} fill={GREEN} opacity={0.8} />
          <path d={`M ${FIN[0] - 14} ${SAMPLES[OVER][1] + 38} L ${FIN[0]} ${SAMPLES[OVER][1] + 18} L ${FIN[0] + 14} ${SAMPLES[OVER][1] + 38} Z`} fill={GREEN} />
          <path d={`M ${FIN[0] - 14} ${FIN[1] - 22} L ${FIN[0]} ${FIN[1] - 2} L ${FIN[0] + 14} ${FIN[1] - 22} Z`} fill={GREEN} />
        </g>
      )}
      <SeatIcon x={seat[0]} y={seat[1]} flame={1 - prog(f, 0.25, 0.4)} />
      {/* clear: a check at the arc's end */}
      {done > 0 && (
        <g transform={`translate(${P[3][0] + 20} ${P[3][1] - 110}) scale(${0.6 + 0.4 * done})`} opacity={done}>
          <circle r={46} fill={GREEN} opacity={0.2} />
          <circle r={32} fill={GREEN} />
          <path d="M -14 0 L -4 11 L 15 -10" fill="none" stroke="#06101d" strokeWidth={7} strokeLinecap="round" strokeLinejoin="round" />
        </g>
      )}
    </Stage>
  );
};
