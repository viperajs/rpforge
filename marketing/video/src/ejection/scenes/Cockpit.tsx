/**
 * Scene 2 — the cockpit, seen from the instrument panel. Dusk sky rushes past
 * the canopy behind the seat; the side consoles blink; the red warning light
 * flashes on the visor with the alarm. On "pilot" the gloves leave the thighs
 * for the striped handle between the knees, take it on "pulls" and pull it up
 * on "handle"; the camera pushes in on the handle and the seat shudders.
 */
import { useLayout } from '../../kit/layout';
import { bump, ease, easeOut, lerp, prog } from '../../kit/motion';
import { Gradient, Stage } from '../../kit/Stage';
import { FrontPilot, PilotDefs } from '../art/Pilot';
import { CloudField, SkyDefs } from '../art/Sky';
import { CUE, CUT } from '../timing';
import { alarm } from './Hook';

/** The canopy's window behind the seat: an arch over the pilot's shoulders. */
const WINDOW = 'M -640 60 C -660 -560 -380 -900 0 -900 C 380 -900 660 -560 640 60 Z';

const Console: React.FC<{ side: 1 | -1; light: number }> = ({ side, light }) => (
  <g transform={`scale(${side} 1)`}>
    <path d="M 250 -40 L 700 -150 L 760 420 L 260 420 Z" fill="#1c2129" />
    <path d="M 262 -24 L 690 -128 L 700 -70 L 272 30 Z" fill="#2b323e" />
    {[0, 1, 2, 3].map(k => <rect key={k} x={330 + k * 62} y={60 + k * 4} width={40} height={22} rx={6} fill={k === 1 ? '#34d399' : '#3a4250'} opacity={k === 1 ? 0.8 : 1} />)}
    {[0, 1, 2].map(k => <circle key={k} cx={360 + k * 90} cy={150} r={20} fill="#2f3642" />)}
    {side === -1 && (
      <g>
        <circle cx={430} cy={250} r={70} fill="#ff2e2e" opacity={0.2 * light} />
        <circle cx={430} cy={250} r={30} fill={light > 0.5 ? '#ff4d4d' : '#6b1c1c'} />
      </g>
    )}
  </g>
);

export const Cockpit: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const light = alarm(t);
  const reach = ease(prog(t, CUE.reach, CUE.grip));
  const pull = easeOut(prog(t, CUE.pull, CUE.pull + 0.32));
  const jolt = bump(t, CUE.pull + 0.1, 9);
  const push = ease(prog(t, CUE.reach, CUE.pull + 0.5));
  const zoom = lerp(1.0, 1.42, push) + 0.03 * jolt;
  const fy = lerp(-170, 10, push), aty = lerp(L.portrait ? 0.43 : 0.47, L.portrait ? 0.5 : 0.52, push);
  const shake: [number, number] = [9 * jolt * Math.sin(t * 95), 7 * jolt * Math.cos(t * 83)];
  return (
    <Stage zoom={zoom} fx={0} fy={fy} at={[0.5, aty]} shake={shake}
      bg={<Gradient id="ck-bg" stops={[[0, '#11151c'], [1, '#0b0e13']]} />}>
      <defs>
        <linearGradient id="ck-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#2a3358" /><stop offset="0.6" stopColor="#5d4a6e" /><stop offset="1" stopColor="#a8634f" />
        </linearGradient>
      </defs>
      <SkyDefs id="ck" tint="#c3b6c9" />
      <PilotDefs id="ck" />
      <defs><clipPath id="ck-window"><path d={WINDOW} /></clipPath></defs>
      {/* the cockpit's dark inside, the sky only through the canopy behind the seat, its frame */}
      <rect x={-1600} y={-1600} width={3200} height={3200} fill="#11151c" />
      <g clipPath="url(#ck-window)">
        <rect x={-900} y={-1100} width={1800} height={1200} fill="url(#ck-sky)" />
        <CloudField id="ck" seed="ck" n={7} travel={1400 * (t - CUT.cockpit)} xr={L.portrait ? 600 : 800} s0={0.4} s1={0.9} opacity={0.45} />
      </g>
      <path d={WINDOW} fill="none" stroke="#252c37" strokeWidth={46} />
      <path d={WINDOW} fill="none" stroke="#3a4352" strokeWidth={8} transform="translate(0 -14)" opacity={0.6} />
      <Console side={-1} light={light} />
      <Console side={1} light={light} />
      <FrontPilot id="ck" reach={reach} pull={pull} glow={light} />
      <rect x={-1500} y={-1500} width={3000} height={3000} fill="#ff2e2e" opacity={0.06 * light} />
    </Stage>
  );
};
