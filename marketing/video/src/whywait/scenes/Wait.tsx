/**
 * Shot 2 — the wait (2–4 s). Cold light. One line a beat: "PC PLAYERS" /
 * "WILL HAVE" / "TO WAIT." The last line stretches as time drags; behind it
 * a clock face spins its hands. On the desk a monitor waits on a bar that
 * never moves, and its padlock snaps shut on "WAIT".
 */
import { AbsoluteFill } from 'remotion';
import { ease, lerp, noise, prog } from '../../kit/motion';
import { PcSetup } from '../art/PcSetup';
import { burst, frameSeed, RgbTxt, shake, Slam, Slices } from '../fx/Type';
import { FROST, K, useBox } from '../theme';
import { COPY, CUE, CUT, type Variant } from '../timing';

const Dial: React.FC<{ t: number; x: number; y: number; r: number }> = ({ t, x, y, r }) => (
  <g transform={`translate(${x} ${y})`} opacity={0.13}>
    <circle r={r + 16} fill="none" stroke={K.ice} strokeWidth={3} />
    {Array.from({ length: 60 }, (_, k) => (
      <rect key={k} x={-2} y={-r} width={k % 5 === 0 ? 6 : 3} height={k % 5 === 0 ? 46 : 22} fill={K.ice} transform={`rotate(${k * 6})`} />
    ))}
    <rect x={-5} y={-r * 0.82} width={10} height={r * 0.82} rx={5} fill={K.ice} transform={`rotate(${(t - CUT.wait) * 540})`} />
    <rect x={-8} y={-r * 0.52} width={16} height={r * 0.52} rx={8} fill={K.ice} transform={`rotate(${40 + (t - CUT.wait) * 45})`} />
    <circle r={22} fill={K.ice} />
  </g>
);

export const Wait: React.FC<{ t: number; variant: Variant }> = ({ t, variant }) => {
  const { W, H, portrait, safe } = useBox();
  const [l1, l2, l3] = COPY[variant].wait;
  const col = portrait ? { x: safe.x + 15, w: safe.w - 30, top: 318, align: 'center' as const } : { x: 290, w: 760, top: 196, align: 'flex-start' as const };
  const pc = portrait ? { x: 540, y: 1128, s: 0.94 } : { x: 1420, y: 468, s: 0.9 };
  const dial = portrait ? { x: 540, y: 850, r: 470 } : { x: 960, y: 540, r: 430 };
  const drag = prog(t, CUE.w3, CUT.turn);
  const [sx, sy] = shake(t, CUE.w3, 18, 10);
  const flick = noise(t * 16, 9) > 0.78 ? 4 : 0;
  const tear = 60 * burst(t, CUT.turn - 0.14, 0.14);
  const size = portrait ? [200, 200, 268] : [150, 150, 210];
  return (
    <AbsoluteFill style={{ background: `linear-gradient(to bottom, ${K.cold} 0%, ${K.navy} 60%, #060c18 100%)` }}>
      <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
        <defs>
          <radialGradient id="wt-fog"><stop offset="0" stopColor={K.steel} stopOpacity={0.3} /><stop offset="1" stopColor={K.steel} stopOpacity={0} /></radialGradient>
        </defs>
        {[0, 1, 2].map(k => (
          <ellipse key={k} cx={W * (0.2 + 0.3 * k) + 80 * noise(t * 0.25, k)} cy={H * (0.3 + 0.22 * k) + 60 * noise(t * 0.2, k + 5)} rx={W * 0.55} ry={H * 0.2} fill="url(#wt-fog)" />
        ))}
        <Dial t={t} {...dial} />
        <g transform={`translate(${pc.x + sx} ${pc.y + sy}) scale(${pc.s * (1 + 0.03 * ease(prog(t, CUT.wait, CUT.turn)))})`}>
          <PcSetup t={t} locked={CUE.w3} />
        </g>
      </svg>

      <div style={{ position: 'absolute', left: col.x, width: col.w, top: col.top, display: 'flex', flexDirection: 'column', alignItems: col.align,
        gap: portrait ? 4 : 0, transform: `scale(${1 + 0.035 * drag})`, transformOrigin: portrait ? '50% 40%' : '0% 40%' }}>
        <Slices amount={tear} seed={frameSeed(t, 'wait')}>
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: col.align }}>
            <Slam t={t} at={CUE.w1} from={1.7} origin={portrait ? '50% 50%' : '0% 50%'}>
              <RgbTxt text={l1} width={col.w} split={18 * burst(t, CUE.w1, 0.22) + flick} face={{ size: size[0], color: '#ffffff' }} />
            </Slam>
            <Slam t={t} at={CUE.w2} from={1.7} origin={portrait ? '50% 50%' : '0% 50%'}>
              <RgbTxt text={l2} width={col.w} split={18 * burst(t, CUE.w2, 0.22) + flick} face={{ size: size[1], color: K.ice }} />
            </Slam>
            <Slam t={t} at={CUE.w3} from={2.1} dur={0.16} origin={portrait ? '50% 50%' : '0% 50%'}>
              <RgbTxt text={l3} width={col.w} split={26 * burst(t, CUE.w3, 0.25) + flick}
                face={{ size: size[2], fill: FROST, tracking: lerp(-0.005, 0.07, ease(drag)), glow: '0 0 46px rgba(120,170,235,0.55)' }} />
            </Slam>
          </div>
        </Slices>
      </div>
      {/* the light drains as the bar goes nowhere */}
      <AbsoluteFill style={{ background: '#02050b', opacity: 0.4 * ease(prog(t, CUT.turn - 0.6, CUT.turn)) }} />
    </AbsoluteFill>
  );
};
