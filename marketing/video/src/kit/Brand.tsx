/**
 * The end card every short pivots to: near-black with a faint orange glow,
 * the logo mark and wordmark (with one low hit in the mix), a card whose
 * prompt types a request, a short build bar, "Script ready" with a check, and
 * rpforge.co to the last frame. All times come from the short's own words.
 */
import { Img, staticFile } from 'remotion';
import { C, FONT } from '../brand';
import { useLayout } from './layout';
import { bump, clamp, ease, easeOut, prog } from './motion';

/** `end` is the video's length: "Script ready" and the link finish arriving before it, however late "built" is. */
export type BrandTimes = { logo: number; card: number; typeFrom: number; typeTo: number; ready: number; end: number };

export const Brand: React.FC<{ t: number; at: BrandTimes; prompt: string }> = ({ t, at, prompt }) => {
  const L = useLayout();
  const B = L.brand, P = L.portrait;
  const logo = easeOut(prog(t, at.logo, at.logo + 0.45));
  const word = easeOut(prog(t, at.logo + 0.08, at.logo + 0.5));
  const card = easeOut(prog(t, at.card, at.card + 0.4));
  const typed = prompt.slice(0, Math.round(prompt.length * clamp((t - at.typeFrom) / (at.typeTo - at.typeFrom))));
  const caret = t < at.typeTo + 0.1 ? (Math.floor(t * 3.4) % 2 === 0 ? 1 : 0.15) : 0;
  const build = ease(prog(t, at.typeTo + 0.05, at.ready));
  const rd = Math.max(0.12, Math.min(0.3, at.end - 0.06 - at.ready));
  const ready = easeOut(prog(t, at.ready, at.ready + rd));
  const url = easeOut(prog(t, at.ready + 0.04, at.ready + rd));
  const glow = 0.16 + 0.1 * bump(t, at.logo, 2.5);
  const markW = P ? 360 : 290, cardW = P ? 620 : 780;
  return (
    <div style={{ position: 'absolute', inset: 0, background: C.bg, overflow: 'hidden' }}>
      <div style={{ position: 'absolute', left: '50%', top: P ? '62%' : '70%', width: P ? 1500 : 1900, height: P ? 1500 : 1300,
        transform: 'translate(-50%,-50%)', background: `radial-gradient(closest-side, rgba(249,115,22,${glow}), rgba(239,68,68,${glow * 0.35}) 45%, rgba(7,7,11,0) 100%)` }} />
      <div style={{ position: 'absolute', left: 0, right: 0, top: B.markY, display: 'flex', justifyContent: 'center',
        opacity: clamp(logo * 1.6), transform: `translateY(${(1 - logo) * 40}px) scale(${0.85 + 0.15 * logo})` }}>
        <Img src={staticFile('brand/mark.png')} style={{ width: markW, height: markW / 2, filter: `drop-shadow(0 0 ${40 * logo}px rgba(249,115,22,0.45))` }} />
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: B.wordY, textAlign: 'center', fontFamily: FONT.display, fontWeight: 800,
        fontSize: P ? 120 : 100, letterSpacing: '-0.035em', lineHeight: 1, color: C.text,
        opacity: clamp(word * 1.6), transform: `translateY(${(1 - word) * 30}px)` }}>
        RP <span style={{ background: 'linear-gradient(135deg, #f97316 0%, #ef4444 100%)', WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent' }}>Forge</span>
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: B.urlY, display: 'flex', justifyContent: 'center',
        opacity: url, transform: `translateY(${(1 - url) * 16}px) scale(${0.94 + 0.06 * url})` }}>
        <div style={{ fontFamily: FONT.sans, fontWeight: 700, fontSize: P ? 40 : 34, color: C.text, letterSpacing: '0.01em',
          padding: '10px 26px', borderRadius: 999, background: 'rgba(249,115,22,0.12)' }}>rpforge.co</div>
      </div>
      <div style={{ position: 'absolute', left: (L.W - cardW) / 2, width: cardW, top: B.cardY, opacity: card,
        transform: `translateY(${(1 - card) * 50}px) scale(${0.96 + 0.04 * card})`, borderRadius: 26, padding: P ? 30 : 28,
        background: C.surface2, boxShadow: '0 0 0 1px rgba(255,255,255,0.06), 0 40px 100px -40px rgba(249,115,22,0.55), 0 30px 70px -30px rgba(0,0,0,0.9)' }}>
        <div style={{ fontFamily: FONT.sans, fontWeight: 700, fontSize: 20, letterSpacing: '0.18em', color: C.subtle, marginBottom: 14 }}>DESCRIBE YOUR SCRIPT</div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 16, padding: '20px 22px', borderRadius: 16, background: C.surface3 }}>
          <div style={{ width: 12, height: 12, borderRadius: 6, background: C.accent, boxShadow: `0 0 12px ${C.accent}` }} />
          <div style={{ fontFamily: FONT.mono, fontWeight: 600, fontSize: P ? 34 : 32, color: C.text, whiteSpace: 'pre' }}>
            {typed}<span style={{ display: 'inline-block', width: 3, height: '1.05em', marginLeft: 3, verticalAlign: '-0.18em', background: C.accent, opacity: caret }} />
          </div>
        </div>
        <div style={{ height: 6, borderRadius: 3, background: 'rgba(255,255,255,0.06)', marginTop: 18, overflow: 'hidden', opacity: t >= at.typeTo ? 1 - ready * 0.6 : 0 }}>
          <div style={{ height: '100%', width: `${build * 100}%`, background: 'linear-gradient(90deg, #f97316, #ef4444)' }} />
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 16, marginTop: 18, opacity: ready, transform: `translateX(${(1 - ready) * -16}px)` }}>
          <svg width={44} height={44} viewBox="0 0 44 44">
            <circle cx={22} cy={22} r={22} fill={C.ok} opacity={0.18} />
            <circle cx={22} cy={22} r={15} fill={C.ok} />
            <path d="M14.5 22.5 L19.6 27.4 L29.5 17" fill="none" stroke="#07070b" strokeWidth={4.2} strokeLinecap="round" strokeLinejoin="round"
              strokeDasharray={24} strokeDashoffset={24 * (1 - ease(prog(t, at.ready + 0.03, at.ready + rd)))} />
          </svg>
          <div style={{ fontFamily: FONT.sans, fontWeight: 800, fontSize: P ? 36 : 32, color: C.text }}>Script ready</div>
        </div>
      </div>
    </div>
  );
};
