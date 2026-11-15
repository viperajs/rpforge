import { C, FONT } from '../brand';
import { useLayout } from '../layout';
import { CAPTIONS, CAPTION_TIMES, WORDS } from '../timing';
import { clamp, easeOut } from '../art/primitives';

/**
 * The captions, synced to the voice. Scenes 1–4: white, lowercase, bold, one
 * to three words, lower third, a soft shadow. Scene 5: big uppercase in the
 * brand orange. Each word comes in on its own start time.
 */
export const Captions: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const k = CAPTION_TIMES.findIndex(c => t >= c.start && t < c.end);
  if (k < 0) return null;
  const group = CAPTIONS[k], { start, end } = CAPTION_TIMES[k];
  const last = k === CAPTIONS.length - 1, fade = last ? 0.2 : 0.12, stop = last ? end - 0.1 : end;
  const inP = easeOut(clamp((t - start) / 0.22)), outP = clamp((t - (stop - fade)) / fade);
  const loud = group.loud;
  const words = group.words.map(i => {
    const w = WORDS[i];
    const text = loud ? w.text.replace(/[,.…]+$/g, '').replace(/\.\.\.$/, '').toUpperCase()
      : w.text.replace(/[,.…]+$/g, '').replace(/\.\.\.$/, '').toLowerCase();
    return { text, p: easeOut(clamp((t - w.start + 0.03) / 0.16)) };
  });
  const big = loud && words.length === 1; // "RPFORGE" on its own
  const size = loud ? (big ? (L.portrait ? 150 : 130) : (L.portrait ? 96 : 92)) : (L.portrait ? 80 : 70);
  return (
    <div style={{ position: 'absolute', left: (L.W - L.caption.w) / 2, width: L.caption.w, top: L.caption.y, height: L.caption.h,
      display: 'flex', alignItems: 'flex-end', justifyContent: 'center' }}>
      <div style={{ textAlign: 'center', lineHeight: loud ? 0.98 : 1.05, opacity: 1 - outP,
        transform: `translateY(${(1 - inP) * 18}px)` }}>
        {words.map((w, j) => (
          <span key={j} style={{ display: 'inline-block', margin: loud ? '0 0.13em' : '0 0.14em',
            opacity: w.p, transform: `translateY(${(1 - w.p) * 14}px) scale(${0.9 + 0.1 * w.p})`,
            fontFamily: loud ? FONT.display : FONT.sans, fontWeight: loud ? 900 : 800, fontSize: size,
            letterSpacing: loud ? '-0.02em' : '-0.01em', color: loud ? C.accent : '#ffffff',
            textShadow: loud ? '0 6px 30px rgba(249,115,22,0.35), 0 3px 10px rgba(0,0,0,0.6)'
              : '0 4px 22px rgba(0,0,0,0.75), 0 2px 6px rgba(0,0,0,0.6)' }}>{w.text}</span>
        ))}
      </div>
    </div>
  );
};
