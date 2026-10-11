import React from 'react';
import {ANCHOR, type Cam, FOCAL} from '../lib/camera';

// A field of registration crosses far behind every scene. It is almost
// invisible on a still frame; in motion it is what gives the camera weight.
const FAR_Z = 14000;
const SPACING = 2100; // world units between crosses
const svg = (stroke: number) =>
  `url("data:image/svg+xml,${encodeURIComponent(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><path d='M45 50h10M50 45v10' stroke='white' stroke-opacity='0.065' stroke-width='${stroke}' stroke-linecap='round'/></svg>`,
  )}")`;

export const Backdrop: React.FC<{cam: Cam}> = ({cam}) => {
  const s = FOCAL / (FAR_Z - cam.z);
  const tile = SPACING * s;
  // Screen position of world (0, 0) on the far plane.
  const ox = ANCHOR.x - cam.x * s;
  const oy = ANCHOR.y - cam.y * s;
  return (
    <div
      style={{
        position: 'absolute',
        inset: -320,
        backgroundImage: svg(1.3),
        backgroundSize: `${tile}px ${tile}px`,
        backgroundPosition: `${ox + 320 - tile / 2}px ${oy + 320 - tile / 2}px`,
      }}
    />
  );
};
