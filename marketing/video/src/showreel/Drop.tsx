import React from 'react';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { Paste } from '../scenes/Paste';
import { Shockwave } from '../components/Burst';
import type { SceneProps } from '../Video';

/** Showreel 2: the pasted resource drops in with a 3D flip and lands with a
 * shockwave, then the Check press from the main cut. */
export const Drop: React.FC<SceneProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[props.format];
  const fly = spring({ frame, fps, durationInFrames: 16, config: { damping: 16, stiffness: 140, mass: 0.9 } });
  const rotateY = interpolate(fly, [0, 1], [55, 0]);
  const translateY = interpolate(fly, [0, 1], [L.height * 0.5, 0]);
  const scale = interpolate(fly, [0, 1], [0.6, 1]);
  const landed = fly > 0.85;
  return (
    <AbsoluteFill>
      <div style={{ position: 'absolute', inset: 0, perspective: 2400, perspectiveOrigin: '50% 60%' }}>
        <div style={{ position: 'absolute', inset: 0, transform: `translateY(${translateY}px) rotateY(${rotateY}deg) scale(${scale})`, transformOrigin: '50% 50%', transformStyle: 'preserve-3d' }}>
          <Paste {...props} />
        </div>
      </div>
      {landed && <Shockwave at={frame - (frame % 1)} cx={L.width / 2} cy={L.shot.y + L.shot.h / 2} size={Math.min(L.width, L.height) * 0.9} />}
    </AbsoluteFill>
  );
};
