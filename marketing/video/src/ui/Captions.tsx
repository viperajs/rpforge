import { fitText } from '@remotion/layout-utils';
import { C, FONT } from '../brand';
import { useLayout } from '../layout';
import { CAPTIONS, CAPTION_TIMES, WORDS } from '../timing';
import { clamp, easeOut } from '../art/primitives';

/** A group's words as the caption shows them: punctuation off, lowercase or uppercase. */
export const captionText = (k: number) => {
  const g = CAPTIONS[k];
  const text = g.words.map(i => WORDS[i].text.replace(/\.\.\.$/, '').replace(/[,.]+$/, '')).join(' ');
  return g.loud ? text.toUpperCase() : text.toLowerCase();
};

/**
 * The captions, synced to the voice: each group comes in whole on its first
 * word and stays until the next one. Scenes 1–4: white, lowercase, bold, one
 * to three words, lower third, a soft shadow. Scene 5: big uppercase in the
 * brand orange. A group is always one line: its size is fitted to the safe
 * width (never above the style's size).
 */
export const Captions: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const k = CAPTION_TIMES.findIndex(c => t >= c.start && t < c.end);
  if (k < 0) return null;
  const { start, end } = CAPTION_TIMES[k], loud = CAPTIONS[k].loud, last = k === CAPTIONS.length - 1;
  const text = captionText(k);
  const inP = easeOut(clamp((t - start) / 0.2)), outP = last ? 0 : clamp((t - (end - 0.1)) / 0.1);
  const family = loud ? 'Outfit' : 'Inter', weight = loud ? '900' : '800', letterSpacing = loud ? '-0.02em' : '-0.01em';
  const max = loud ? (CAPTIONS[k].words.length === 1 ? (L.portrait ? 150 : 140) : (L.portrait ? 104 : 100)) : (L.portrait ? 80 : 72);
  const width = loud && L.portrait ? L.caption.wLoud : L.caption.w;
  const fitted = fitText({ text, withinWidth: width - 8, fontFamily: family, fontWeight: weight, letterSpacing }).fontSize;
  const size = Math.min(max, fitted);
  return (
    <div style={{ position: 'absolute', left: (L.W - width) / 2, width, top: L.caption.y, height: L.caption.h,
      display: 'flex', alignItems: 'flex-end', justifyContent: 'center' }}>
      <div style={{ whiteSpace: 'nowrap', textAlign: 'center', lineHeight: 1.05, opacity: inP * (1 - outP),
        transform: `translateY(${(1 - inP) * 16}px) scale(${0.94 + 0.06 * inP})`,
        fontFamily: loud ? FONT.display : FONT.sans, fontWeight: Number(weight), fontSize: size, letterSpacing,
        color: loud ? C.accent : '#ffffff',
        textShadow: loud ? '0 6px 30px rgba(249,115,22,0.35), 0 3px 10px rgba(0,0,0,0.6)'
          : '0 4px 22px rgba(0,0,0,0.75), 0 2px 6px rgba(0,0,0,0.6)' }}>{text}</div>
    </div>
  );
};
