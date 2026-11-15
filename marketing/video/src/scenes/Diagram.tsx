/**
 * Scene 3 — the diagram, from above. A blueprint grid and the blade's shape;
 * on "push" green arrows grow from the weak spots, on "weak spots" the spots
 * pulse, on "out" spots and arrows slide out through the edges, then the
 * steel reads even and the camera leans in.
 */
import { C } from '../brand';
import { useLayout } from '../layout';
import { CUT, ws } from '../timing';
import { Chip } from '../ui/Chip';
import { bump, ease, easeIn, easeOut, lerp, noise, prog } from '../art/primitives';
import { Stage } from './Stage';

const SPOTS = [[-28, -230], [34, -130], [-36, -20], [30, 90], [-22, 180]] as const;
const BLADE = 'M0 -440 L78 -300 L78 230 L-78 230 L-78 -300 Z';
const arrow = (len: number) => `M0 -8 H${len - 30} V-22 L${len} 0 L${len - 30} 22 V8 H0 Z`;

export const Diagram: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const a = CUT.diagram, PUSH = ws(23), WEAK = ws(25), OUT = ws(27);
  const draw = ease(prog(t, a, a + 0.5));
  const grow = easeOut(prog(t, PUSH, PUSH + 0.35));
  const pulse = bump(t, WEAK, 5) * (t >= WEAK ? 1 : 0) + 0.6 * bump(t, ws(26), 6) * (t >= ws(26) ? 1 : 0);
  const exit = easeIn(prog(t, OUT, OUT + 0.55));
  const clean = ease(prog(t, OUT + 0.55, OUT + 0.95));
  const sweep = prog(t, OUT + 0.7, OUT + 1.3);
  const zoom = 1 + 0.05 * ease(prog(t, a, CUT.quench)) + 0.06 * ease(prog(t, OUT + 0.9, CUT.quench + 0.2));
  const even = Math.sin(Math.PI * prog(t, OUT + 1.6, OUT + 2.4));   // the steel reads even: one soft green pulse
  const tilt = -6 * ease(prog(t, OUT + 0.9, CUT.quench + 0.2));
  const grid = [];
  for (let x = 0; x <= L.W; x += 60) grid.push(<rect key={`x${x}`} x={x - 1} y={0} width={2} height={L.H} fill="#7dd3fc" opacity={x % 240 === 0 ? 0.09 : 0.04} />);
  for (let y = 0; y <= L.H; y += 60) grid.push(<rect key={`y${y}`} x={0} y={y - 1} width={L.W} height={2} fill="#7dd3fc" opacity={y % 240 === 0 ? 0.09 : 0.04} />);
  return (
    <>
      <Stage zoom={zoom} fx={0} fy={-40} bg={<>
        <rect x={0} y={0} width={L.W} height={L.H} fill="#0a1222" />
        <g opacity={draw}>{grid}</g>
      </>}>
        <defs>
          <clipPath id="bladeClip"><path d={BLADE} /></clipPath>
          <radialGradient id="spot"><stop offset="0" stopColor="#fca5a5" /><stop offset="0.45" stopColor={C.accent2} stopOpacity={0.85} /><stop offset="1" stopColor={C.accent} stopOpacity={0} /></radialGradient>
          <linearGradient id="sheen" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#fff" stopOpacity={0} /><stop offset="0.5" stopColor="#fff" stopOpacity={0.35} /><stop offset="1" stopColor="#fff" stopOpacity={0} /></linearGradient>
          <filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="10" /></filter>
        </defs>
        <g transform={`translate(0 -40) rotate(${tilt}) scale(${0.92 * lerp(0.94, 1, draw)})`} opacity={draw}>
          {/* the blade from above: two bevels, a guard, a grip, a pommel */}
          <path d="M0 -440 L0 230 L78 230 L78 -300 Z" fill="#2b4766" />
          <path d="M0 -440 L0 230 L-78 230 L-78 -300 Z" fill="#35577c" />
          <g clipPath="url(#bladeClip)">
            <rect x={-80} y={-450} width={160} height={690} fill={C.ok} opacity={0.12 * clean + 0.1 * even} />
            <rect x={-60} y={lerp(-520, 260, sweep)} width={120} height={160} fill="url(#sheen)" opacity={sweep > 0 && sweep < 1 ? 1 : 0} transform="rotate(0)" />
          </g>
          <rect x={-190} y={230} width={380} height={34} rx={17} fill="#3f5f84" />
          <rect x={-32} y={264} width={64} height={130} rx={16} fill="#2b4766" />
          <circle cx={0} cy={420} r={36} fill="#3f5f84" />
          {/* weak spots and the arrows that push them out */}
          {SPOTS.map(([x, y], i) => {
            const dir = x < 0 ? -1 : 1, d = 300 * exit;
            const wob = 1 + 0.25 * pulse + 0.06 * noise(t * 4, i);
            return (
              <g key={i} transform={`translate(${x + dir * d} ${y})`} opacity={1 - prog(t, OUT + 0.3, OUT + 0.6)}>
                <circle r={34 * wob} fill="url(#spot)" filter="url(#soft)" />
                <circle r={14 * wob} fill="#fecaca" opacity={0.8} />
                <path d={arrow(lerp(10, 150, grow))} transform={`scale(${dir} 1) translate(${18} 0)`} fill={C.ok} opacity={grow} />
              </g>
            );
          })}
        </g>
      </Stage>
      <Chip label="TOP VIEW" show={easeOut(prog(t, a + 0.1, a + 0.45))} dot={C.ok} pulse={bump(t, OUT, 5) * (t >= OUT ? 1 : 0)}>
        <span style={{ color: C.ok, fontSize: 26, letterSpacing: '0.12em' }}>STRESS</span>
      </Chip>
    </>
  );
};
