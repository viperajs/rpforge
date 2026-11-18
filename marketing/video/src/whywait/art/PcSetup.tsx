/**
 * A PC desk in cold light, our own: a monitor on its stand, a keyboard and a
 * mouse. On the screen a padlock — open until `locked`, then it snaps shut
 * and turns red — over a "WAITING" line and a bar that never moves.
 * Origin at the middle of the screen; about 620 units wide.
 */
import { bump, lerp, prog } from '../../kit/motion';
import { backOut } from '../fx/Type';
import { K } from '../theme';

export const PcSetup: React.FC<{ t: number; locked: number }> = ({ t, locked }) => {
  const shut = backOut(prog(t, locked, locked + 0.16), 2.4);
  const isLocked = t >= locked;
  const tone = isLocked ? K.red : K.ice;
  const dots = '.'.repeat(1 + (Math.floor(t * 3) % 3));
  const stripes = (t * 46) % 28;
  return (
    <g>
      <defs>
        <linearGradient id="pc-body" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#24344f" /><stop offset="1" stopColor="#0d1626" /></linearGradient>
        <linearGradient id="pc-screen" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#0d1d38" /><stop offset="1" stopColor="#060d1a" /></linearGradient>
        <radialGradient id="pc-glow"><stop offset="0" stopColor={tone} stopOpacity={0.3} /><stop offset="1" stopColor={tone} stopOpacity={0} /></radialGradient>
        <clipPath id="pc-bar"><rect x={-190} y={96} width={380} height={18} rx={9} /></clipPath>
      </defs>
      {/* the screen's light on the desk */}
      <ellipse cx={0} cy={300} rx={420} ry={90} fill="url(#pc-glow)" opacity={0.8} />
      {/* stand, base */}
      <rect x={-36} y={170} width={72} height={86} fill="#0f1a2c" />
      <rect x={-160} y={246} width={320} height={22} rx={11} fill="#16233a" />
      {/* monitor */}
      <rect x={-310} y={-196} width={620} height={376} rx={24} fill="url(#pc-body)" />
      <rect x={-310} y={-196} width={620} height={5} rx={2.5} fill="#8fb0dc" opacity={0.5} />
      <rect x={-288} y={-174} width={576} height={318} rx={10} fill="url(#pc-screen)" />
      <circle cx={0} cy={-30} r={230} fill="url(#pc-glow)" />
      <polygon points="-288,-174 -60,-174 -200,144 -288,144" fill="#ffffff" opacity={0.03} />
      {/* the padlock */}
      <g transform={`translate(0 -52) scale(${1 + 0.16 * bump(t, locked, 9)})`}>
        <g transform={`translate(0 ${lerp(-26, 0, shut)}) rotate(${lerp(-28, 0, shut)} 36 -18)`}>
          <path d="M -36 -18 L -36 -52 A 36 36 0 0 1 36 -52 L 36 -18" fill="none" stroke={tone} strokeWidth={17} strokeLinecap="round" />
        </g>
        <rect x={-62} y={-22} width={124} height={98} rx={18} fill={tone} />
        <circle cx={0} cy={18} r={13} fill="#060d1a" />
        <rect x={-5.5} y={20} width={11} height={30} rx={5} fill="#060d1a" />
      </g>
      {/* waiting, and a bar that never moves */}
      <text x={0} y={76} textAnchor="middle" fontFamily="'JetBrains Mono', monospace" fontWeight={700} fontSize={27} letterSpacing={5} fill={K.ice} opacity={0.85}>
        {`WAITING${dots}`}
      </text>
      <rect x={-190} y={96} width={380} height={18} rx={9} fill="#12233d" />
      <g clipPath="url(#pc-bar)">
        <rect x={-190} y={96} width={22} height={18} fill={tone} opacity={0.5 + 0.5 * Math.abs(Math.sin(t * 5))} />
        {Array.from({ length: 18 }, (_, k) => <polygon key={k} points={`${-200 + k * 28 + stripes},114 ${-188 + k * 28 + stripes},96 ${-180 + k * 28 + stripes},96 ${-192 + k * 28 + stripes},114`} fill="#ffffff" opacity={0.05} />)}
      </g>
      {/* keyboard and mouse */}
      <rect x={-290} y={312} width={470} height={74} rx={14} fill="#111c30" />
      {Array.from({ length: 3 }, (_, r) => Array.from({ length: 13 }, (_, c) => (
        <rect key={`${r}-${c}`} x={-278 + c * 34.6} y={322 + r * 21} width={28} height={15} rx={4} fill="#1d2d49" opacity={0.9} />
      )))}
      <rect x={216} y={312} width={62} height={96} rx={31} fill="#111c30" />
      <rect x={244} y={326} width={6} height={22} rx={3} fill="#2a3f63" />
    </g>
  );
};
