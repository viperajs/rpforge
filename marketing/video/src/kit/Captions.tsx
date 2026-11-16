import { fitText } from '@remotion/layout-utils';
import { C, FONT } from '../brand';
import { useLayout } from './layout';
import { clamp, easeOut } from './motion';
import type { CaptionGroup, Word } from './words';

/**
 * Captions synced to the voice: each group comes in whole on its first word
 * and stays until the next one. Quiet groups: white, lowercase, bold, a soft
 * shadow. Loud groups: big uppercase in the brand orange. A group is always
 * one line: its size is fitted to the safe width (never above the style's).
 */
export const Captions: React.FC<{ t: number; words: Word[]; groups: CaptionGroup[]; times: { start: number; end: number }[] }> =
  ({ t, words, groups, times }) => {
    const L = useLayout();
    const k = times.findIndex(c => t >= c.start && t < c.end);
    if (k < 0) return null;
    const { start, end } = times[k], loud = groups[k].loud, last = k === groups.length - 1;
    const raw = groups[k].words.map(i => words[i].text.replace(/\.\.\.$/, '').replace(/[,.]+$/, '')).join(' ');
    const text = loud ? raw.toUpperCase() : raw.toLowerCase();
    const inP = easeOut(clamp((t - start) / 0.2)), outP = last ? 0 : clamp((t - (end - 0.1)) / 0.1);
    const family = loud ? 'Outfit' : 'Inter', weight = loud ? '900' : '800', letterSpacing = loud ? '-0.02em' : '-0.01em';
    const max = loud ? (groups[k].words.length === 1 ? (L.portrait ? 150 : 140) : (L.portrait ? 104 : 100)) : (L.portrait ? 80 : 72);
    const width = loud && L.portrait ? L.caption.wLoud : L.caption.w;
    const size = Math.min(max, fitText({ text, withinWidth: width - 8, fontFamily: family, fontWeight: weight, letterSpacing }).fontSize);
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
