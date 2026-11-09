import React from 'react';
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C, F, GRADIENT } from '../theme';
import type { SceneProps } from '../Video';

/** Scene 7 / end card: the mark and wordmark, the address, "Free. No signup." */
export const EndCard: React.FC<SceneProps> = ({ format }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const vertical = format === '9x16';
  const pop = (at: number, d = 10) => spring({ frame: frame - at, fps, durationInFrames: d, config: { damping: 14, stiffness: 170, mass: 0.7 } });
  const mark = pop(0, 10);
  const word = pop(4, 9);
  const url = pop(10, 9);
  const free = pop(16, 9);
  const glow = 0.5 + 0.5 * Math.sin(frame / 7);
  const top = vertical ? 470 : 150;
  const markSize = vertical ? 300 : 230;

  return (
    <AbsoluteFill>
      <div style={{ position: 'absolute', left: 0, right: 0, top, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: vertical ? 22 : 12 }}>
        <div style={{ transform: `scale(${interpolate(mark, [0, 1], [0.6, 1])})`, opacity: mark, filter: `drop-shadow(0 0 ${30 + glow * 30}px rgba(249,115,22,0.55))` }}>
          <Img src={staticFile('brand/mark.png')} style={{ width: markSize, height: markSize, borderRadius: markSize * 0.22 }} />
        </div>
        <div style={{
          fontFamily: F.display, fontWeight: 800, fontSize: vertical ? 120 : 96, letterSpacing: '-0.03em', lineHeight: 1,
          backgroundImage: GRADIENT, WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent',
          transform: `scale(${interpolate(word, [0, 1], [0.85, 1])})`, opacity: word,
        }}>
          RP Forge
        </div>
        <div style={{
          fontFamily: F.mono, fontWeight: 500, fontSize: vertical ? 38 : 34, color: C.text, letterSpacing: '-0.01em',
          padding: '14px 28px', borderRadius: 16, border: `1px solid ${C.lineStrong}`, background: 'rgba(19,19,26,0.8)',
          transform: `translateY(${(1 - url) * 20}px)`, opacity: url,
        }}>
          rpforge.co/fivem-script-checker
        </div>
        <div style={{
          fontFamily: F.display, fontWeight: 800, fontSize: vertical ? 48 : 40, color: C.bg, background: C.accent,
          padding: '12px 30px', borderRadius: 999, boxShadow: '0 10px 40px rgba(249,115,22,0.45)',
          transform: `scale(${interpolate(free, [0, 1], [0.7, 1])})`, opacity: free,
        }}>
          Free. No signup.
        </div>
      </div>
    </AbsoluteFill>
  );
};
