/**
 * Shot 7 — the call to action (16–20 s). On the hit the question from shot 3
 * gets its answer in the same two-word shape: "DON'T / WAIT." then "START /
 * BUILDING.". A dark slash wipes to the end card: the mark and wordmark (one
 * low hit in the mix), rpforge.co, the site's own line, a button, and a note
 * that the ad has nothing to do with the game's makers. It holds to the end.
 */
import { AbsoluteFill, Img, staticFile } from 'remotion';
import { bump, clamp, ease, easeOut, lerp, prog, spring } from '../../kit/motion';
import { Embers, Flash, SpeedLines } from '../fx/Overlays';
import { backOut, burst, RgbTxt, shake, Slam } from '../fx/Type';
import { F, HEAT, K, useBox } from '../theme';
import { BEAT, CUE, CUT } from '../timing';

/** Two words that fill the frame: stacked in 9:16, side by side in 16:9 (`wide` is the type size there, so the pair fits the safe width). */
const Pair: React.FC<{ t: number; at: number; until: number; a: string; b: string; wide: number }> = ({ t, at, until, a, b, wide: size }) => {
  const { portrait, safe } = useBox();
  if (t < at || t >= until) return null;
  const [sx, sy] = shake(t, at, 24, 9), wide = portrait ? safe.w - 30 : 1100;
  return (
    <div style={{ position: 'absolute', left: 0, right: 0, top: portrait ? 420 : 350, display: 'flex', flexDirection: portrait ? 'column' : 'row', alignItems: 'center', justifyContent: 'center',
      gap: portrait ? 0 : 46, transform: `translate(${sx}px, ${sy}px) scale(${1 + 0.05 * prog(t, at, until)})` }}>
      <Slam t={t} at={at} from={2.4} dur={0.15}>
        <RgbTxt text={a} width={wide} split={30 * burst(t, at, 0.25)} face={{ size: portrait ? 400 : size, color: '#ffffff', glow: '0 0 60px rgba(255,180,90,0.6)' }} />
      </Slam>
      <Slam t={t} at={at + 0.04} from={2.4} dur={0.15}>
        <RgbTxt text={b} width={wide} split={30 * burst(t, at + 0.04, 0.25)} face={{ size: portrait ? 400 : size, fill: HEAT, glow: '0 0 70px rgba(249,115,22,0.7)' }} />
      </Slam>
    </div>
  );
};

export const Cta: React.FC<{ t: number }> = ({ t }) => {
  const { W, portrait, cy } = useBox();
  const card = t >= CUE.logo;
  // the end card's pieces
  const logo = spring(t, CUE.logo, 0.55), word = easeOut(prog(t, CUE.logo + 0.1, CUE.logo + 0.5));
  const url = t < CUE.url ? 0 : backOut(prog(t, CUE.url, CUE.url + 0.26), 1.8);
  const tag = easeOut(prog(t, CUE.tag, CUE.tag + 0.4));
  const btn = t < CUE.today ? 0 : backOut(prog(t, CUE.today, CUE.today + 0.28), 1.8);
  const beat = bump(t, CUE.logo + Math.max(0, Math.floor((t - CUE.logo) / BEAT)) * BEAT, 6);       // a pulse on every beat after the logo
  const pulse = bump(t, CUE.logo, 2.2);
  const sheen = prog(t, CUE.logo + 0.35, CUE.logo + 0.95);
  const markW = portrait ? 400 : 300;
  const Y = portrait ? { mark: 306, word: 526, url: 696, tag: 872, btn: 1096, note: 1350 } : { mark: 96, word: 262, url: 400, tag: 520, btn: 640, note: 916 };
  return (
    <AbsoluteFill style={{ background: K.bg }}>
      {!card && (
        <AbsoluteFill>
          <AbsoluteFill style={{ background: `radial-gradient(circle at 50% ${portrait ? 46 : 50}%, rgba(239,68,68,0.56) 0%, rgba(124,29,16,0.55) 30%, rgba(7,7,11,0) 72%)`,
            transform: `scale(${1 + 0.1 * bump(t, CUT.cta, 5) + 0.1 * bump(t, CUE.building, 5)})` }} />
          <Embers t={t} n={80} seed="cta" speed={1.7} />
          <SpeedLines t={t} at={CUT.cta} cx={W / 2} cy={cy} color={K.amber} />
          <SpeedLines t={t} at={CUE.building} cx={W / 2} cy={cy} color="#ffffff" n={34} dur={0.4} />
          <Pair t={t} at={CUE.dont} until={CUE.building} a="DON'T" b="WAIT." wide={270} />
          <Pair t={t} at={CUE.building} until={CUE.logo} a="START" b="BUILDING." wide={228} />
          <Flash t={t} at={CUT.cta} color="#ffe6c2" peak={0.95} dur={0.3} />
          <Flash t={t} at={CUE.building} color={K.orange} peak={0.5} dur={0.22} />
        </AbsoluteFill>
      )}

      {card && (
        <AbsoluteFill>
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 80% 48% at 50% ${portrait ? 40 : 46}%, rgba(249,115,22,${0.2 + 0.16 * pulse + 0.05 * beat}) 0%, rgba(239,68,68,${0.07 + 0.06 * pulse}) 46%, rgba(7,7,11,0) 100%)` }} />
          <Embers t={t} n={56} seed="card" speed={0.8} />
          <div style={{ position: 'absolute', left: 0, right: 0, top: Y.mark, display: 'flex', justifyContent: 'center', opacity: clamp(logo * 2.5),
            transform: `translateY(${(1 - Math.min(1, logo)) * -70}px) scale(${0.6 + 0.4 * logo})` }}>
            <Img src={staticFile('brand/mark.png')} style={{ width: markW, height: markW / 2, filter: `drop-shadow(0 0 ${30 + 50 * pulse}px rgba(249,115,22,${0.5 + 0.4 * pulse}))` }} />
          </div>
          <div style={{ position: 'absolute', left: 0, right: 0, top: Y.word, display: 'flex', justifyContent: 'center', opacity: clamp(word * 1.6), transform: `translateY(${(1 - word) * 36}px)` }}>
            <div style={{ position: 'relative', fontFamily: F.brand, fontWeight: 800, fontSize: portrait ? 138 : 108, letterSpacing: '-0.035em', lineHeight: 1, color: '#ffffff', whiteSpace: 'nowrap' }}>
              RP <span style={{ backgroundImage: HEAT, WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent' }}>Forge</span>
              {/* one pass of light over the wordmark */}
              <span style={{ position: 'absolute', inset: 0, backgroundImage: `linear-gradient(105deg, rgba(255,255,255,0) ${sheen * 140 - 40}%, rgba(255,255,255,0.95) ${sheen * 140 - 25}%, rgba(255,255,255,0) ${sheen * 140 - 10}%)`,
                WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent', opacity: sheen > 0 && sheen < 1 ? 1 : 0 }}>RP Forge</span>
            </div>
          </div>
          <div style={{ position: 'absolute', left: 0, right: 0, top: Y.url, display: 'flex', justifyContent: 'center', opacity: clamp(url * 3), transform: `scale(${0.6 + 0.4 * url})` }}>
            <div style={{ fontFamily: F.ui, fontWeight: 800, fontSize: portrait ? 72 : 54, color: '#ffffff', letterSpacing: '0.01em', padding: portrait ? '16px 48px' : '12px 38px', borderRadius: 999,
              background: 'rgba(249,115,22,0.16)', boxShadow: `0 0 0 2.5px ${K.orange}, 0 0 ${26 + 40 * bump(t, CUE.url, 4)}px rgba(249,115,22,0.55)` }}>rpforge.co</div>
          </div>
          <div style={{ position: 'absolute', left: 0, right: 0, top: Y.tag, textAlign: 'center', fontFamily: F.ui, fontWeight: 600, fontSize: portrait ? 52 : 42, lineHeight: 1.28, color: K.ink,
            opacity: tag, transform: `translateY(${(1 - tag) * 26}px)` }}>
            Describe a FiveM script.{portrait ? <br /> : ' '}<span style={{ color: K.amber }}>It gets built.</span>
          </div>
          <div style={{ position: 'absolute', left: 0, right: 0, top: Y.btn, display: 'flex', justifyContent: 'center', opacity: clamp(btn * 3), transform: `scale(${(0.6 + 0.4 * btn) * (1 + 0.03 * beat)})` }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 18, padding: portrait ? '24px 40px' : '20px 46px', borderRadius: 24, background: HEAT,
              boxShadow: `0 24px 70px -18px rgba(249,115,22,${0.7 + 0.3 * beat}), 0 0 0 1px rgba(255,255,255,0.18) inset` }}>
              <span style={{ fontFamily: F.head, fontWeight: 900, fontStyle: 'italic', fontSize: portrait ? 66 : 62, lineHeight: 1, color: '#ffffff', letterSpacing: '0.01em', whiteSpace: 'nowrap' }}>START BUILDING TODAY</span>
              <svg width={portrait ? 46 : 44} height={portrait ? 46 : 44} viewBox="0 0 24 24" style={{ transform: `translateX(${6 * beat}px)` }}>
                <path d="M4 12h15M12 5l7 7-7 7" fill="none" stroke="#ffffff" strokeWidth={3.2} strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
          </div>
          <div style={{ position: 'absolute', left: 0, right: 0, top: Y.note, textAlign: 'center', fontFamily: F.ui, fontWeight: 500, fontSize: portrait ? 24 : 20, lineHeight: 1.4, color: K.muted,
            opacity: 0.9 * ease(prog(t, CUE.today, CUE.today + 0.5)) }}>
            Not affiliated with Rockstar Games or Take-Two Interactive.{portrait ? <br /> : ' '}RPForge makes scripts for FiveM servers.
          </div>
          <Flash t={t} at={CUE.logo + 0.02} color={K.orange} peak={0.4} dur={0.35} />
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};
