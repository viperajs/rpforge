/**
 * Shot 3 — the turn (4–6 s), on the drop. The cold breaks: a flash, speed
 * lines, heat. "WHY" / "WAIT?" fill the frame on two hits, then punch out
 * through the camera for the rest of the question: "TO EXPERIENCE" /
 * "THE NEXT" / "LEVEL" / "OF ROLEPLAY?".
 */
import { AbsoluteFill } from 'remotion';
import { bump, ease, lerp, prog } from '../../kit/motion';
import { Embers, Flash, SpeedLines } from '../fx/Overlays';
import { burst, RgbTxt, Rise, shake, Slam, Txt } from '../fx/Type';
import { HEAT, K, useBox } from '../theme';
import { CUE, CUT } from '../timing';

export const Turn: React.FC<{ t: number }> = ({ t }) => {
  const { W, H, portrait, safe, cy } = useBox();
  const [sx, sy] = shake(t, CUE.why, 26, 8), [wx, wy] = shake(t, CUE.wait, 20, 9), [lx, ly] = shake(t, CUE.level, 16, 10);
  const leave = prog(t, CUE.sub - 0.05, CUE.sub + 0.13), out = leave * leave;   // "WHY WAIT?" leaves through the camera
  const pulse = 0.5 + 0.5 * Math.sin(t * 5);
  const wide = portrait ? safe.w - 56 : 1100;
  return (
    <AbsoluteFill style={{ background: K.bg }}>
      <AbsoluteFill style={{ background: `radial-gradient(circle at 50% ${portrait ? 46 : 50}%, rgba(239,68,68,${0.5 + 0.08 * pulse}) 0%, rgba(124,29,16,0.55) 30%, rgba(7,7,11,0) 72%)`,
        transform: `scale(${1 + 0.12 * ease(prog(t, CUT.turn, CUT.build)) + 0.08 * bump(t, CUE.why, 6)})` }} />
      <Embers t={t} n={70} seed="turn" speed={1.5} />
      <SpeedLines t={t} at={CUE.why} cx={W / 2} cy={cy} color={K.amber} />
      <SpeedLines t={t} at={CUE.level} cx={W / 2} cy={cy} color="#ffffff" n={30} dur={0.4} />

      {/* …to experience the next level of roleplay? */}
      {t >= CUE.sub - 0.02 && (
        <div style={{ position: 'absolute', left: (W - wide) / 2, width: wide, top: portrait ? 368 : 200, display: 'flex', flexDirection: 'column', alignItems: 'center',
          gap: portrait ? 10 : 2, transform: `translate(${lx}px, ${ly}px) scale(${1 + 0.03 * prog(t, CUE.sub, CUT.build)})` }}>
          <Rise t={t} at={CUE.sub} dur={0.22}>
            <Txt text="to experience" width={wide} face={{ size: portrait ? 104 : 80, weight: 700, tracking: 0.1, color: '#ffffff' }} />
          </Rise>
          <Slam t={t} at={CUE.next} from={1.7} dur={0.16}>
            <RgbTxt text="THE NEXT" width={wide} split={18 * burst(t, CUE.next, 0.2)} face={{ size: portrait ? 222 : 170, color: '#ffffff' }} />
          </Slam>
          <Slam t={t} at={CUE.level} from={2.2} dur={0.16}>
            <RgbTxt text="LEVEL" width={wide} split={26 * burst(t, CUE.level, 0.22)} face={{ size: portrait ? 330 : 236, fill: HEAT, glow: `0 0 ${60 + 40 * bump(t, CUE.level, 4)}px rgba(249,115,22,0.75)` }} />
          </Slam>
          <Rise t={t} at={CUE.roleplay} dur={0.22}>
            <Txt text="of roleplay?" width={wide} face={{ size: portrait ? 156 : 118, color: '#ffffff' }} />
          </Rise>
        </div>
      )}

      {/* WHY / WAIT? */}
      {t < CUE.sub + 0.13 && (
        <div style={{ position: 'absolute', left: 0, right: 0, top: portrait ? 400 : 330, display: 'flex', flexDirection: portrait ? 'column' : 'row', alignItems: 'center', justifyContent: 'center',
          gap: portrait ? 0 : 50, transform: `translate(${sx + wx}px, ${sy + wy}px) scale(${lerp(1, 3.4, out)})`, opacity: 1 - out, filter: out > 0.02 ? `blur(${(out * 18).toFixed(1)}px)` : undefined }}>
          <Slam t={t} at={CUE.why} from={2.4} dur={0.16}>
            <RgbTxt text="WHY" width={wide} split={30 * burst(t, CUE.why, 0.25)} face={{ size: portrait ? 440 : 330, color: '#ffffff', glow: '0 0 60px rgba(255,180,90,0.6)' }} />
          </Slam>
          <Slam t={t} at={CUE.wait} from={2.4} dur={0.16}>
            <RgbTxt text="WAIT?" width={wide} split={30 * burst(t, CUE.wait, 0.25)} face={{ size: portrait ? 440 : 330, fill: HEAT, glow: '0 0 70px rgba(249,115,22,0.7)' }} />
          </Slam>
        </div>
      )}

      <Flash t={t} at={CUE.why} color="#ffe6c2" peak={0.95} dur={0.3} />
      <Flash t={t} at={CUE.level} color={K.orange} peak={0.35} dur={0.2} />
    </AbsoluteFill>
  );
};
