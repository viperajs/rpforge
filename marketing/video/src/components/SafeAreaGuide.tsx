// Review overlay (never part of a final render): tints the parts of the frame
// Shorts covers with its own UI. Turn it on with
//   --props='{"showSafeArea":true}'
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {HEIGHT, SAFE, WIDTH} from '../theme';

const tint: React.CSSProperties = {
  position: 'absolute',
  background: 'rgba(255, 0, 80, 0.32)',
};

export const SafeAreaGuide: React.FC = () => (
  <AbsoluteFill style={{pointerEvents: 'none'}}>
    <div style={{...tint, left: 0, top: SAFE.bottom, width: WIDTH, height: HEIGHT - SAFE.bottom}} />
    <div style={{...tint, left: SAFE.right, top: 0, width: WIDTH - SAFE.right, height: SAFE.bottom}} />
    <div
      style={{
        position: 'absolute',
        left: SAFE.left,
        top: SAFE.top,
        width: SAFE.right - SAFE.left,
        height: SAFE.bottom - SAFE.top,
        border: '3px dashed rgba(0, 255, 170, 0.9)',
      }}
    />
  </AbsoluteFill>
);
