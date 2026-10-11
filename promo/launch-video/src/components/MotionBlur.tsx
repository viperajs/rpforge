import React from 'react';
import {AbsoluteFill, Freeze, useCurrentFrame} from 'remotion';

/**
 * Temporal supersampling: the children are rendered `samples` times across
 * the shutter interval and averaged. Samples are centred on the current
 * frame, so changing the sample count between frames never shifts timing.
 *
 * Averaging is progressive — sample k is laid over the first k-1 at opacity
 * 1/k — and every sample is opaque (it carries the background). Additive
 * blending at 1/N each looks equivalent but rounds each channel to 8 bits
 * N times, which tints near-black surfaces blue during fast moves.
 *
 * Children must read the time with useCurrentFrame() *inside* this wrapper.
 */
export const MotionBlur: React.FC<{
  samples: number;
  shutter?: number; // fraction of a frame the shutter is open (0.5 = 180°)
  background: string;
  children: React.ReactNode;
}> = ({samples, shutter = 0.5, background, children}) => {
  const frame = useCurrentFrame();
  if (samples <= 1) return <AbsoluteFill style={{background}}>{children}</AbsoluteFill>;
  return (
    <AbsoluteFill style={{background}}>
      {Array.from({length: samples}, (_, i) => (
        <AbsoluteFill key={i} style={{background, opacity: 1 / (i + 1)}}>
          <Freeze frame={frame + shutter * ((i + 0.5) / samples - 0.5)}>{children}</Freeze>
        </AbsoluteFill>
      ))}
    </AbsoluteFill>
  );
};
