/**
 * Scene 1 — the hook. Deep dark water, faint light from far above, specks of
 * marine snow; the submarine tilts nose-down as it sinks, its one red warning
 * light pulsing; bubbles leak from the hull. The question sits at the top.
 * Changes: the water and the light (0), the title (0.15), the alarm's pulses,
 * bubbles bursting and a deeper tilt on "sinking", a slow push-in throughout.
 */
import { fitText } from '@remotion/layout-utils';
import { random } from 'remotion';
import { FONT } from '../../brand';
import { useLayout } from '../../kit/layout';
import { bump, clamp, ease, easeOut, lerp, noise, prog } from '../../kit/motion';
import { Gradient, Stage } from '../../kit/Stage';
import { BubbleDefs, Bubbles } from '../art/Bubbles';
import { Submarine } from '../art/Submarine';
import { CUE, CUT } from '../timing';

/** The warning light: a beat every 0.8 s (with the alarm's pulse), sharp on, soft off, never quite dark. */
export const alarmLight = (t: number) => { const p = (t % 0.8) / 0.8; return 0.22 + 0.78 * (p < 0.12 ? p / 0.12 : Math.max(0, 1 - (p - 0.12) / 0.6)); };

/** The sea floor far below: low dark ridges. */
const Seabed: React.FC<{ id: string }> = ({ id }) => (
  <g>
    <defs>
      <linearGradient id={`${id}-bed`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#061626" /><stop offset="1" stopColor="#01050a" /></linearGradient>
    </defs>
    <path d="M -1500 760 C -1100 690 -900 720 -620 700 C -380 684 -220 740 40 726 C 300 712 420 668 700 690 C 980 712 1200 680 1500 700 L 1500 1400 L -1500 1400 Z" fill={`url(#${id}-bed)`} />
    <path d="M -1500 840 C -1000 800 -700 860 -300 830 C 100 800 380 860 760 826 C 1100 796 1300 840 1500 820 L 1500 1400 L -1500 1400 Z" fill="#02080f" opacity={0.85} />
  </g>
);

export const Rays: React.FC<{ t: number; strength: number; id: string }> = ({ t, strength, id }) => (
  <g>
    <defs>
      <linearGradient id={`${id}-ray`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#bfe6ff" stopOpacity={0.5} /><stop offset="1" stopColor="#bfe6ff" stopOpacity={0} />
      </linearGradient>
    </defs>
    {[-420, -170, 40, 260, 470].map((x, k) => {
      const sway = 40 * noise(t * 0.3, k + 3), w = 60 + 50 * random(`ray${k}`);
      return <path key={k} d={`M ${x + sway - w / 2} -1000 L ${x + sway + w / 2} -1000 L ${x + sway * 2 + w * 1.6} 1000 L ${x + sway * 2 - w * 0.4} 1000 Z`}
        fill={`url(#${id}-ray)`} opacity={strength * (0.5 + 0.5 * random(`ray-o${k}`)) * (0.75 + 0.25 * noise(t * 0.8, k))} />;
    })}
  </g>
);

export const Snow: React.FC<{ t: number; n: number; seed: string; fall?: number; opacity?: number }> = ({ t, n, seed, fall = 40, opacity = 0.5 }) => {
  const out = [];
  for (let i = 0; i < n; i++) {
    const r = (k: string) => random(`${seed}-${i}-${k}`);
    const y = ((r('y') * 2000 + t * fall * (0.5 + r('v'))) % 2000) - 1000;
    const x = -620 + 1240 * r('x') + 20 * Math.sin(t * 0.7 + i);
    out.push(<circle key={i} cx={x} cy={y} r={1.2 + 2.6 * r('r')} fill="#cfe8ff" opacity={opacity * (0.3 + 0.7 * r('a'))} />);
  }
  return <g>{out}</g>;
};

const Title: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const lines = L.portrait ? ['How do sailors escape', 'a sinking submarine?'] : ['How do sailors escape a sinking submarine?'];
  const w = L.title.w, max = L.portrait ? 78 : 70;
  const inP = easeOut(prog(t, 0.12, 0.6)), outP = prog(t, CUT.chamber - 0.12, CUT.chamber);
  return (
    <div style={{ position: 'absolute', left: (L.W - w) / 2, width: w, top: L.title.y, textAlign: 'center', opacity: inP * (1 - outP),
      transform: `translateY(${(1 - inP) * -18}px)` }}>
      {lines.map((line, k) => {
        const size = Math.min(max, fitText({ text: line, withinWidth: w - 8, fontFamily: 'Outfit', fontWeight: '800', letterSpacing: '-0.025em' }).fontSize);
        const p = easeOut(prog(t, 0.12 + k * 0.12, 0.6 + k * 0.12));
        return <div key={k} style={{ fontFamily: FONT.display, fontWeight: 800, fontSize: size, lineHeight: 1.08, letterSpacing: '-0.025em',
          color: k === 1 ? '#ffd5c2' : '#ffffff', whiteSpace: 'nowrap', opacity: p, transform: `translateY(${(1 - p) * 14}px)`,
          textShadow: '0 6px 30px rgba(0,0,0,0.75), 0 2px 6px rgba(0,0,0,0.6)' }}>{line}</div>;
      })}
    </div>
  );
};

export const Hook: React.FC<{ t: number }> = ({ t }) => {
  const sink = prog(t, 0, CUT.chamber), deep = ease(prog(t, CUE.sinking, CUE.sinking + 0.6));
  const tilt = lerp(-4, -9, ease(sink)) - 4 * deep + 0.6 * Math.sin(t * 1.3);
  const y = lerp(60, 120, sink) + 30 * deep;
  const zoom = 1 + 0.07 * ease(sink);
  const light = alarmLight(t);
  const burst = bump(t, CUE.sinking, 2.5);
  return (
    <>
      <Stage zoom={zoom} fx={0} fy={60} bg={<Gradient id="hook-bg" stops={[[0, '#062038'], [0.45, '#03111f'], [1, '#01050a']]} />}>
        <BubbleDefs id="hook" />
        <defs>
          <radialGradient id="hook-wash"><stop offset="0" stopColor="#ff3b3b" stopOpacity={0.22} /><stop offset="1" stopColor="#ff3b3b" stopOpacity={0} /></radialGradient>
        </defs>
        <Rays t={t} strength={0.22} id="hook" />
        <Snow t={t} n={70} seed="hook-snow" />
        <Seabed id="hook" />
        <g transform={`translate(0 ${y}) rotate(${tilt})`}>
          <circle cx={-146} cy={-186} r={420} fill="url(#hook-wash)" opacity={light} />
          <Bubbles id="hook" t={t} seed="leak-a" n={10} x0={-170} x1={-120} y={-170} rise={520} r0={4} r1={11} speed={220} />
          <Bubbles id="hook" t={t} seed="leak-b" n={8} x0={20} x1={70} y={-66} rise={480} r0={3} r1={9} speed={200} />
          <Bubbles id="hook" t={t} seed="leak-c" n={14 + Math.round(16 * clamp(burst * 3))} x0={-60} x1={160} y={-60} rise={560} r0={5} r1={16} speed={300} from={CUE.sinking} />
          <Submarine id="hook-sub" light={light} />
        </g>
      </Stage>
      <Title t={t} />
    </>
  );
};
