import React from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';
import { C } from '../theme';

/** The page header's own glow: an orange ellipse off the top-right corner. */
export const Backdrop: React.FC = () => (
  <AbsoluteFill style={{
    background: `radial-gradient(ellipse 70% 45% at 85% 0%, rgba(249,115,22,0.13), transparent 60%), ${C.bg}`,
  }} />
);

export const Vignette: React.FC = () => (
  <AbsoluteFill style={{
    pointerEvents: 'none',
    background: 'radial-gradient(ellipse at center, rgba(0,0,0,0) 48%, rgba(0,0,0,0.62) 100%)',
  }} />
);

/** Film grain: fractal noise with a new seed every frame, barely there. */
export const Grain: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ pointerEvents: 'none', opacity: 0.065, mixBlendMode: 'overlay' }}>
      <svg width="100%" height="100%">
        <filter id="grain">
          <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" stitchTiles="stitch" seed={frame % 97} />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter="url(#grain)" />
      </svg>
    </AbsoluteFill>
  );
};
