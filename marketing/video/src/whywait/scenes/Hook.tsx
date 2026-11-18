/**
 * Shot 1 — the hook (0–2 s). "GTA 6" lands on the first frame over a lit
 * night city; "IS COMING." rises under it on the next beat; on beat three a
 * red "NOT ON PC." slams across and the city powers down — windows out, the
 * sun cold — while the first two lines fade to ice. A glitch tears it into
 * the next shot.
 */
import { AbsoluteFill } from 'remotion';
import { bump, ease, lerp, noise, prog } from '../../kit/motion';
import { Skyline } from '../art/Skyline';
import { mix } from '../fx/color';
import { Flash } from '../fx/Overlays';
import { burst, frameSeed, RgbTxt, Rise, shake, Slam, Slices, Txt } from '../fx/Type';
import { K, useBox } from '../theme';
import { COPY, CUE, CUT, type Variant } from '../timing';

export const Hook: React.FC<{ t: number; variant: Variant }> = ({ t, variant }) => {
  const { W, H, portrait, safe } = useBox();
  const power = 1 - ease(prog(t, CUE.stamp + 0.02, CUE.stamp + 0.55));
  const [sx, sy] = shake(t, CUE.stamp, 24, 9), [hx, hy] = shake(t, 0, 12, 13);
  const flicker = noise(t * 14, 4) > 0.72 ? 5 : 0;
  const split = 34 * Math.exp(-Math.max(0, t) * 8) + flicker + 22 * burst(t, CUE.glitchOut, 0.25);
  const slice = 34 * burst(t, 0.03, 0.1) + 70 * burst(t, CUE.glitchOut + 0.05, 0.2);
  const horizon = portrait ? 1400 : 850, top = portrait ? 330 : 96;
  const tone = mix(K.ice, '#ffffff', power);
  return (
    <AbsoluteFill style={{ background: K.bg }}>
      <AbsoluteFill style={{ transform: `translate(${sx * 0.5 + hx}px, ${sy * 0.5 + hy}px) scale(${1.02 + 0.05 * prog(t, 0, CUT.wait) + 0.025 * bump(t, CUE.stamp, 8)})`, transformOrigin: `50% ${horizon}px` }}>
        <Skyline t={t} power={power} W={W} H={H} horizon={horizon} sunR={portrait ? 330 : 250} scale={portrait ? 1.1 : 0.7} />
      </AbsoluteFill>
      <AbsoluteFill style={{ background: 'linear-gradient(to bottom, rgba(5,5,9,0.82) 0%, rgba(5,5,9,0.5) 38%, rgba(5,5,9,0) 62%)' }} />

      <div style={{ position: 'absolute', left: safe.x, width: safe.w, top, display: 'flex', flexDirection: 'column', alignItems: 'center',
        transform: `translate(${sx + hx}px, ${sy + hy}px)`, opacity: lerp(0.5, 1, power) }}>
        <Slices amount={slice} seed={frameSeed(t, 'hook')}>
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: portrait ? 6 : 0 }}>
            <Slam t={t} at={-0.05} from={1.9} dur={0.2}>
              <RgbTxt text="GTA 6" width={portrait ? safe.w - 40 : 760} split={split}
                face={{ size: portrait ? 420 : 320, color: tone, glow: `0 0 ${50 * power}px rgba(249,115,22,${0.55 * power})` }} />
            </Slam>
            <Rise t={t} at={CUE.coming}>
              <RgbTxt text={COPY[variant].hook} width={portrait ? safe.w - 40 : safe.w} split={split * 0.5} face={{ size: portrait ? 176 : 140, color: tone }} />
            </Rise>
          </div>
        </Slices>
      </div>

      {/* the stamp */}
      <div style={{ position: 'absolute', left: 0, right: 0, top: portrait ? 868 : 548, display: 'flex', justifyContent: 'center', transform: `translate(${sx}px, ${sy}px)` }}>
        <Slam t={t} at={CUE.stamp} from={2.7} dur={0.14} rot={-5}>
          <Slices amount={70 * burst(t, CUE.glitchOut + 0.05, 0.2)} seed={frameSeed(t, 'stamp')}>
            <div style={{ padding: portrait ? '14px 44px 8px' : '10px 38px 6px', background: K.red, borderRadius: 10,
              boxShadow: `0 0 ${70 + 60 * bump(t, CUE.stamp, 5)}px rgba(239,68,68,0.6), 0 14px 0 #8f1d1d` }}>
              <Txt text="NOT ON PC." face={{ size: portrait ? 168 : 132, color: '#ffffff' }} width={portrait ? 640 : 620} />
            </div>
          </Slices>
        </Slam>
      </div>

      <Flash t={t} at={0} color={K.amber} peak={0.4} dur={0.3} />
      <Flash t={t} at={CUE.stamp} color={K.red} peak={0.55} dur={0.25} />
    </AbsoluteFill>
  );
};
