/**
 * Scene 1 — the hook. A dusk sky; the jet falls nose-down through it,
 * trailing smoke, its cockpit flashing red with the alarm; clouds rise past
 * as the camera falls with it. The question sits at the top. Changes: the
 * title (0.1), the alarm's flashes, a lurch and thicker smoke on "falling",
 * a slow push-in throughout.
 */
import { fitText } from '@remotion/layout-utils';
import { FONT } from '../../brand';
import { useLayout } from '../../kit/layout';
import { ease, easeOut, lerp, noise, prog } from '../../kit/motion';
import { Gradient, Stage } from '../../kit/Stage';
import { JET, Jet } from '../art/Jet';
import { CloudField, SkyDefs, SmokeTrail } from '../art/Sky';
import { CUE, CUT } from '../timing';

/** The warning light and the alarm: a double flash every 0.8 s from 0 s, never quite dark. */
export const alarm = (t: number) => {
  const p = t % 0.8;
  const flash = (a: number) => (p >= a && p < a + 0.16 ? Math.sin((Math.PI * (p - a)) / 0.16) : 0);
  return 0.15 + 0.85 * Math.max(flash(0), flash(0.2));
};

/** Where the jet is at time t (stage units), its turn (degrees) and scale. */
export function jetAt(t: number) {
  const p = prog(t, 0, CUT.cockpit), lurch = ease(prog(t, CUE.falling - 0.1, CUE.falling + 0.5));
  return {
    x: lerp(-70, 50, p) + 30 * lurch, y: lerp(-10, 110, p) + 70 * lurch + 6 * noise(t * 3, 2),
    rot: lerp(14, 22, p) + 9 * lurch + 2 * noise(t * 2.2, 5), s: 0.92,
  };
}
const exhaustAt = (te: number): [number, number] => {
  const j = jetAt(te), a = (j.rot * Math.PI) / 180, ex = JET.exhaust[0] * j.s, ey = JET.exhaust[1] * j.s;
  return [j.x + ex * Math.cos(a) - ey * Math.sin(a), j.y + ex * Math.sin(a) + ey * Math.cos(a)];
};

const Title: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const lines = L.portrait ? ['How does a fighter pilot', 'escape a falling jet?'] : ['How does a fighter pilot escape a falling jet?'];
  const w = L.title.w, max = L.portrait ? 78 : 70;
  const inP = easeOut(prog(t, 0.1, 0.55)), outP = prog(t, CUT.cockpit - 0.12, CUT.cockpit);
  return (
    <div style={{ position: 'absolute', left: (L.W - w) / 2, width: w, top: L.title.y, textAlign: 'center', opacity: inP * (1 - outP) }}>
      {lines.map((line, k) => {
        const size = Math.min(max, fitText({ text: line, withinWidth: w - 8, fontFamily: 'Outfit', fontWeight: '800', letterSpacing: '-0.025em' }).fontSize);
        const p = easeOut(prog(t, 0.1 + k * 0.12, 0.55 + k * 0.12));
        return <div key={k} style={{ fontFamily: FONT.display, fontWeight: 800, fontSize: size, lineHeight: 1.08, letterSpacing: '-0.025em',
          color: k === 1 ? '#ffd5c2' : '#ffffff', whiteSpace: 'nowrap', opacity: p, transform: `translateY(${(1 - p) * 14}px)`,
          textShadow: '0 6px 30px rgba(0,0,0,0.7), 0 2px 6px rgba(0,0,0,0.55)' }}>{line}</div>;
      })}
    </div>
  );
};

export const Hook: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const j = jetAt(t), light = alarm(t);
  const thick = 1 + 0.6 * ease(prog(t, CUE.falling - 0.1, CUE.falling + 0.4));
  return (
    <>
      <Stage zoom={1 + 0.07 * ease(prog(t, 0, CUT.cockpit))} fx={0} fy={40}
        bg={<Gradient id="hk-bg" stops={[[0, '#141c36'], [0.45, '#2f2f58'], [0.78, '#7a4f6a'], [1, '#c2704f']]} />}>
        <SkyDefs id="hk" tint="#b9b2c9" />
        <defs>
          <radialGradient id="hk-alarm"><stop offset="0" stopColor="#ff3b3b" stopOpacity={0.45} /><stop offset="1" stopColor="#ff3b3b" stopOpacity={0} /></radialGradient>
        </defs>
        <CloudField id="hk" seed="hk-far" n={7} travel={-140 + 420 * t} xr={L.portrait ? 620 : 1350} s0={0.5} s1={0.9} opacity={0.32} />
        <CloudField id="hk" seed="hk-near" n={4} travel={-300 + 900 * t} xr={L.portrait ? 640 : 1400} s0={0.9} s1={1.5} opacity={0.4} />
        <SmokeTrail id="hk" t={t} from={-1.4} every={0.04} life={1.8} source={exhaustAt} drift={[-170, -190]} r0={22 * thick} r1={130 * thick} opacity={0.95} />
        <g transform={`translate(${j.x} ${j.y}) rotate(${j.rot}) scale(${j.s})`}>
          <circle cx={JET.canopy[0]} cy={JET.canopy[1]} r={260} fill="url(#hk-alarm)" opacity={light} />
          <Jet id="hk-jet" light={light} />
        </g>
      </Stage>
      <Title t={t} />
    </>
  );
};
