import React from 'react';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C, F } from '../theme';
import { Particles, Shockwave } from '../components/Burst';
import type { SceneProps } from '../Video';

const FLICKER = [1, 0.2, 1, 1, 0.5, 1, 0.1, 1, 0.75, 1];

/** Showreel 1: the hook. A wall of console lines rushes past, the red
 * "Couldn't start resource" flickers, and the question slams in as hero type. */
export const Slam: React.FC<SceneProps> = ({ format }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const vertical = format === '9x16';
  const fontSize = vertical ? 30 : 30;
  const rush = spring({ frame, fps, durationInFrames: 40, config: { damping: 40, stiffness: 60 } });
  const lines = [
    '[   resources] Starting resource shop',
    '[      script] Error loading script client/main.lua',
    "Couldn't start resource shop.",
    '[   resources] Starting resource shop',
    '[      script] Error loading script client/main.lua',
    "Couldn't start resource shop.",
  ];
  const lh = fontSize * 1.7;
  const wallTop = interpolate(rush, [0, 1], [L.height * 0.55, L.height * 0.08]);

  return (
    <AbsoluteFill>
      <div style={{
        position: 'absolute', left: vertical ? 70 : 300, top: wallTop, width: vertical ? 940 : 1320,
        fontFamily: F.mono, fontSize, lineHeight: `${lh}px`, color: C.faint, opacity: 0.75,
        maskImage: 'linear-gradient(180deg, transparent, black 15%, black 85%, transparent)', WebkitMaskImage: 'linear-gradient(180deg, transparent, black 15%, black 85%, transparent)',
      }}>
        {lines.map((l, i) => (
          <div key={i} style={l.startsWith("Couldn't")
            ? { color: C.accent2, fontWeight: 600, opacity: FLICKER[(frame + i) % FLICKER.length], textShadow: '0 0 22px rgba(239,68,68,0.7)' }
            : {}}>
            {l}
          </div>
        ))}
      </div>
      <Shockwave at={2} cx={L.width / 2} cy={L.height / 2} size={Math.min(L.width, L.height) * 1.2} color={C.accent2} />
      <Particles at={2} cx={L.width / 2} cy={L.height / 2} count={18} radius={420} />
    </AbsoluteFill>
  );
};
