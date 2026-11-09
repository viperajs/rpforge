import React from 'react';
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C, F, GRADIENT } from '../theme';
import { Shockwave } from '../components/Burst';
import type { SceneProps } from '../Video';

/** Showreel 5: the mark spins in, the wordmark lands, the address slides up
 * and "Free." stamps down with a shockwave. */
export const Stamp: React.FC<SceneProps> = ({ format }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const vertical = format === '9x16';
  const pop = (at: number, d = 12, damping = 13) => spring({ frame: frame - at, fps, durationInFrames: d, config: { damping, stiffness: 180, mass: 0.7 } });
  const mark = pop(0, 14, 12);
  const word = pop(5, 10);
  const url = pop(10, 9);
  const stampAt = 15;
  const stamp = pop(stampAt, 10, 11);
  const glow = 0.5 + 0.5 * Math.sin(frame / 6);
  const markSize = vertical ? 300 : 230;
  const top = vertical ? 330 : 90;

  return (
    <AbsoluteFill>
      <div style={{ position: 'absolute', left: 0, right: 0, top, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: vertical ? 22 : 12 }}>
        <div style={{
          transform: `scale(${interpolate(mark, [0, 1], [0.3, 1])}) rotate(${interpolate(mark, [0, 1], [-120, 0])}deg)`, opacity: mark,
          filter: `drop-shadow(0 0 ${30 + glow * 40}px rgba(249,115,22,0.6))`,
        }}>
          <Img src={staticFile('brand/mark.png')} style={{ width: markSize, height: markSize, borderRadius: markSize * 0.22 }} />
        </div>
        <div style={{
          fontFamily: F.display, fontWeight: 800, fontSize: vertical ? 120 : 96, letterSpacing: '-0.03em', lineHeight: 1,
          backgroundImage: GRADIENT, WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent',
          transform: `scale(${interpolate(word, [0, 1], [1.6, 1])})`, opacity: word,
        }}>
          RP Forge
        </div>
        <div style={{
          fontFamily: F.mono, fontWeight: 500, fontSize: vertical ? 38 : 34, color: C.text,
          padding: '14px 28px', borderRadius: 16, border: `1px solid ${C.lineStrong}`, background: 'rgba(19,19,26,0.85)',
          transform: `translateY(${(1 - url) * 40}px)`, opacity: url,
        }}>
          rpforge.co/fivem-script-checker
        </div>
        <div style={{
          fontFamily: F.display, fontWeight: 900, fontSize: vertical ? 64 : 52, color: C.bg, background: C.accent,
          padding: '12px 36px', borderRadius: 999, boxShadow: '0 10px 40px rgba(249,115,22,0.5)',
          transform: `scale(${interpolate(stamp, [0, 1], [2.2, 1])}) rotate(${interpolate(stamp, [0, 1], [-12, -3])}deg)`, opacity: stamp,
        }}>
          Free. No signup.
        </div>
      </div>
      <Shockwave at={stampAt + 3} cx={L.width / 2} cy={top + markSize + (vertical ? 330 : 270)} size={Math.min(L.width, L.height) * 0.8} />
    </AbsoluteFill>
  );
};
