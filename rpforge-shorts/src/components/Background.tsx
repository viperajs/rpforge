import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {COLORS} from '../theme';

/**
 * The near-black ground every scene sits on: a faint grid that drifts, a soft
 * orange glow and a vignette.
 */
export const Background: React.FC<{glowY?: number; glowStrength?: number}> = ({
  glowY = 0.42,
  glowStrength = 1,
}) => {
  const frame = useCurrentFrame();
  const drift = frame * 0.35;
  const breathe = 1 + 0.06 * Math.sin(frame / 24);
  const glowX = 50 + 6 * Math.sin(frame / 70);

  return (
    <AbsoluteFill style={{backgroundColor: COLORS.bg}}>
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(rgba(255,255,255,0.045) 2px, transparent 2px), linear-gradient(90deg, rgba(255,255,255,0.045) 2px, transparent 2px)',
          backgroundSize: '108px 108px',
          backgroundPosition: `${-2}px ${drift - 2}px`,
          maskImage: 'radial-gradient(ellipse 85% 60% at 50% 46%, #000 25%, transparent 78%)',
          WebkitMaskImage: 'radial-gradient(ellipse 85% 60% at 50% 46%, #000 25%, transparent 78%)',
        }}
      />
      <AbsoluteFill
        style={{
          background: `radial-gradient(${760 * breathe}px ${640 * breathe}px at ${glowX}% ${glowY * 100}%, rgba(249,115,22,${0.15 * glowStrength}), rgba(249,115,22,${0.05 * glowStrength}) 45%, transparent 72%)`,
        }}
      />
      <AbsoluteFill
        style={{background: 'radial-gradient(ellipse 120% 90% at 50% 45%, transparent 55%, rgba(0,0,0,0.55) 100%)'}}
      />
    </AbsoluteFill>
  );
};
