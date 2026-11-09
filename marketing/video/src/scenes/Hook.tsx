import React from 'react';
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C, F } from '../theme';
import { Shot, useAppear } from '../components/Shot';
import type { SceneProps } from '../Video';

const FLICKER = [1, 0.25, 1, 1, 0.45, 1, 0.1, 1, 0.7, 1];

/** Scene 1: a console-style "Couldn't start resource" flicker for under a
 * second, then the empty checker page settles in behind the question. */
export const Hook: React.FC<SceneProps> = ({ format, shots }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const hookFrames = Math.round(0.85 * fps); // < 1 s
  const consoleOn = frame < hookFrames;
  const appear = useAppear(hookFrames, 10);
  const vertical = format === '9x16';
  const cardW = vertical ? 940 : 1180;
  const cardY = vertical ? 520 : 250;
  const shake = consoleOn ? Math.sin(frame * 9.3) * 2.2 : 0;
  const fontSize = vertical ? 30 : 32;

  return (
    <AbsoluteFill>
      {!consoleOn && (
        <Shot
          file={shots.shots.empty.file} imgW={shots.viewport.w} imgH={shots.viewport.h}
          box={L.shot} appear={appear} tilt={{ x: 3, y: -5 }} drift={90} progress={interpolate(frame, [hookFrames, hookFrames + 60], [0, 1], { extrapolateRight: 'clamp' })}
          dim={0.35}
        />
      )}
      {consoleOn && (
        <div style={{
          position: 'absolute', left: (L.width - cardW) / 2, top: cardY, width: cardW,
          transform: `translateX(${shake}px)`,
          background: '#0a0a0f', border: `1px solid ${C.lineStrong}`, borderRadius: 18,
          boxShadow: '0 40px 120px rgba(0,0,0,0.7)', padding: '34px 40px',
          fontFamily: F.mono, fontSize, lineHeight: 1.55, color: C.muted,
        }}>
          <div style={{ color: C.faint }}>[   resources] Starting resource <span style={{ color: C.text }}>shop</span></div>
          <div style={{ color: C.faint }}>[      script] Error loading script client/main.lua</div>
          <div style={{ color: C.accent2, fontWeight: 600, opacity: FLICKER[frame % FLICKER.length], textShadow: '0 0 22px rgba(239,68,68,0.7)' }}>
            Couldn't start resource shop.
          </div>
        </div>
      )}
    </AbsoluteFill>
  );
};
