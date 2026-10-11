import React from 'react';
import {AbsoluteFill} from 'remotion';
import {ANCHOR, type Cam, projectPlane, type Vec3} from '../lib/camera';
import {clamp} from '../lib/motion';

/**
 * One scene's flat layer, laid out in frame pixels (1080x1920) and projected
 * through the camera. Fades out as the camera gets close enough to fly
 * through it, so nothing ever fills the lens as a smear.
 */
export const Plane: React.FC<{
  plane: Vec3;
  cam: Cam;
  opacity?: number;
  blur?: number; // px of defocus, for the rack-focus transition
  children: React.ReactNode;
}> = ({plane, cam, opacity = 1, blur = 0, children}) => {
  const {d, s, dx, dy} = projectPlane(plane, cam);
  if (d < 40 || opacity <= 0.001) return null;
  const near = clamp((d - 100) / (230 - 100));
  // Far planes surface out of the dark as the camera approaches.
  const far = clamp((4600 - d) / (4600 - 3500));
  const o = opacity * near * far;
  if (o <= 0.001) return null;
  return (
    <AbsoluteFill
      style={{
        transform: `translate(${dx}px, ${dy}px) scale(${s})`,
        transformOrigin: `${ANCHOR.x}px ${ANCHOR.y}px`,
        opacity: o,
        filter: blur > 0.05 ? `blur(${blur}px)` : undefined,
      }}
    >
      {children}
    </AbsoluteFill>
  );
};
