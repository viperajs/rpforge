/**
 * Scene 1 (0–3 s) — the forge. Coals glow up from the dark, a grey steel bar
 * slides onto them and heats through dull red to orange; the chip counts
 * 430 °C to 1200 °C, done just before the cut to the anvil on "heated".
 * Changes: coals up (0), bar in (0.15), chip (0.45), the bar reddens (~1.1),
 * a flare of the fire (1.5), the full glow (2.65) and a closer push.
 */
import { random } from 'remotion';
import { C } from '../brand';
import { useLayout } from '../layout';
import { CUT } from '../timing';
import { Arrow, Chip } from '../ui/Chip';
import { bump, clamp, ease, easeOut, Embers, heatColor, lerp, noise, prog } from '../art/primitives';
import { Backdrop, Stage } from './Stage';

const BAR_Y = 70;           // the bar's centre, resting on the coals
const LIFT = -110;          // the whole forge sits this much higher on the stage
export const HEAT_START = 0.5;
export const HEAT_END = () => CUT.anvil - 0.35;
export const heatAt = (t: number) => ease(prog(t, HEAT_START, HEAT_END()));   // orange before the cut

export const Forge: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const up = easeOut(prog(t, 0, 0.7));                       // the coals come up
  const flare = bump(t, 1.5, 1.6) * (t >= 1.5 ? 1 : 0);     // the fire breathes once
  const glowWord = bump(t, HEAT_END(), 2.2) * (t >= HEAT_END() ? 1 : 0);
  const heat = heatAt(t);
  const barIn = easeOut(prog(t, 0.15, 0.75));
  const zoom = 1 + 0.06 * ease(prog(t, 0, CUT.anvil)) + 0.08 * ease(prog(t, CUT.anvil - 0.9, CUT.anvil + 0.3));
  const temp = Math.round(lerp(430, 1200, ease(prog(t, HEAT_START, HEAT_END()))));
  const chipIn = easeOut(prog(t, 0.45, 0.8));
  const done = t >= HEAT_END();

  const coals = [];
  for (let i = 0; i < 30; i++) {
    const r = (k: string) => random(`coal-${i}-${k}`);
    const x = lerp(-380, 380, r('x')), y = 150 + 70 * r('y') - 40 * Math.cos((x / 380) * Math.PI / 2);
    const rad = 34 + 34 * r('r');
    const live = clamp(up * (0.55 + 0.25 * noise(t * 1.6 + i, i) + 0.35 * flare + 0.25 * heat));
    coals.push(<circle key={i} cx={x} cy={y} r={rad} fill={`url(#coal${i % 3})`} opacity={0.35 + 0.65 * live} />);
  }
  const flames = [];
  for (let i = 0; i < 9; i++) {
    const r = (k: string) => random(`flame-${i}-${k}`);
    const x = lerp(-330, 330, r('x')) + 18 * noise(t * 1.3, i + 50);
    const h = (110 + 120 * r('h')) * (0.7 + 0.25 * noise(t * 2.2, i + 9) + 0.6 * flare) * up;
    const w = 46 + 30 * r('w');
    flames.push(<path key={i} d={`M${x - w} 150 Q${x - w * 0.6} ${150 - h * 0.6} ${x + 8 * noise(t * 3, i)} ${150 - h} Q${x + w * 0.6} ${150 - h * 0.6} ${x + w} 150 Z`}
      fill="url(#flame)" opacity={0.55 + 0.25 * noise(t * 2.7, i + 3)} />);
  }
  return (
    <>
      <Stage zoom={zoom} fx={0} fy={BAR_Y + LIFT} bg={<Backdrop id="forge" top="#0a0708" bottom="#1d0f08" glow={{ x: 0.5, y: L.portrait ? 0.55 : 0.62, r: 0.55, color: C.accent, a: 0.18 + 0.2 * up + 0.12 * flare }} />}>
        <defs>
          {[['#fff1c9', '#ffb347', '#c2410c'], ['#ffd29a', '#f97316', '#7c2d12'], ['#ffb347', '#ea580c', '#451a03']].map((c, k) => (
            <radialGradient key={k} id={`coal${k}`}><stop offset="0" stopColor={c[0]} /><stop offset="0.45" stopColor={c[1]} /><stop offset="1" stopColor={c[2]} stopOpacity={0.85} /></radialGradient>
          ))}
          <linearGradient id="flame" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stopColor="#f97316" stopOpacity={0.9} /><stop offset="0.6" stopColor="#ffb347" stopOpacity={0.5} /><stop offset="1" stopColor="#ffd29a" stopOpacity={0} /></linearGradient>
          <linearGradient id="hearth" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2a1a12" /><stop offset="1" stopColor="#120b08" /></linearGradient>
          <radialGradient id="pit"><stop offset="0" stopColor="#3b1608" /><stop offset="1" stopColor="#120806" /></radialGradient>
          <filter id="barGlow" x="-40%" y="-200%" width="180%" height="500%"><feGaussianBlur stdDeviation="30" /></filter>
        </defs>
        <g transform={`translate(0 ${LIFT})`}>
        {/* the hood over the fire, its chimney, and the glow the fire throws on it */}
        <rect x={-90} y={-900} width={180} height={420} fill="#140d0a" />
        <path d="M-90 -520 L90 -520 L470 -150 L-470 -150 Z" fill="#1a110c" />
        <path d="M-470 -150 L470 -150 L470 -118 L-470 -118 Z" fill="#24170f" />
        <ellipse cx={0} cy={-150} rx={420} ry={60} fill={C.accent} opacity={0.08 + 0.1 * up + 0.12 * flare} />
        {/* the hearth: a deep firepot and its brick face */}
        <rect x={-500} y={110} width={1000} height={620} rx={60} fill="url(#hearth)" />
        <ellipse cx={0} cy={175} rx={430} ry={92} fill="url(#pit)" />
        {[0, 1, 2].map(row => [0, 1, 2, 3, 4].map(k => (
          <rect key={`${row}-${k}`} x={-470 + k * 190 + (row % 2) * 95} y={300 + row * 110} width={170} height={92} rx={14} fill="#1b110c" opacity={0.9} />
        )))}
        <g style={{ mixBlendMode: 'screen' }}>{flames}</g>
        {coals}
        {/* the bar */}
        <g transform={`translate(${lerp(900, 0, barIn)} ${BAR_Y})`}>
          {heat > 0.02 && <rect x={-300} y={-40} width={600} height={80} rx={30} fill={C.accent} opacity={0.65 * heat + 0.3 * glowWord} filter="url(#barGlow)" />}
          <rect x={-290} y={-26} width={580} height={52} rx={16} fill={heatColor(heat)} />
          <rect x={-290} y={-26} width={580} height={20} rx={10} fill={heatColor(heat, true)} />
          <rect x={150} y={-14} width={360} height={28} rx={14} fill="#3f3f46" />{/* tongs' grip on the cold end */}
        </g>
        <Embers t={t} x0={-360} x1={360} y={170} n={26} rise={520} seed="forge" strength={0.4 + 0.6 * up + flare} />
        </g>
      </Stage>
      <Chip label="HEAT" show={chipIn} pulse={done ? bump(t, HEAT_END(), 4) : 0} dot={heatColor(Math.max(0.5, heat), true)}>
        <span style={{ color: C.muted }}>430°C</span><Arrow color={C.muted} />
        <span style={{ color: done ? C.ember : C.text }}>{temp}°C</span>
      </Chip>
    </>
  );
};
