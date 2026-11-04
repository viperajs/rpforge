import React from 'react';
import { AbsoluteFill, interpolate, useCurrentFrame } from 'remotion';
import { C, F } from '../theme';
import { PROMPT } from '../data';
import { Footage, Rect } from '../Footage';
import { Backdrop, Pill, clamp, useIn } from '../ui';

const tag = { position: 'absolute', top: -24, left: 24 } as const;

// Both UIs at once, the prompt over them and what is wrong between them, from the first frame.
// Their clip ends at 6.6 s (score past 100), where the next scene holds it frozen.
const THEIRS_CROP: Rect = [600, 310, 700, 379];
const OURS_CROP: Rect = [715, 385, 490, 265];

// The headline is whole on the first frame (what a scrolling viewer sees); the red line punches in from 1.3x.
const Punch: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const k = useIn(0, 11, 240);
  return <div style={{ transform: `scale(${1.3 - 0.3 * k})`, transformOrigin: '50% 60%' }}>{children}</div>;
};

export const HookShort: React.FC = () => {
  const frame = useCurrentFrame();
  const redEdge = interpolate(frame, [4, 12], [0, 1], clamp);
  return (
    <AbsoluteFill>
      <Backdrop accent={C.red} second={C.blue} />
      <div style={{ position: 'absolute', left: 60, right: 60, top: 150, textAlign: 'center' }}>
        <div style={{ fontFamily: F.display, fontWeight: 900, fontSize: 30, letterSpacing: 5, color: C.muted }}>SAME PROMPT</div>
        <div style={{ fontFamily: F.mono, fontSize: 32, lineHeight: 1.3, color: C.text, marginTop: 8 }}>"{PROMPT}"</div>
      </div>
      <div style={{ position: 'absolute', left: 60, top: 330 }}>
        <Footage clip="theirs" crop={THEIRS_CROP} w={960} trim={2.7} rate={1.3} radius={22} border={redEdge > 0 ? `rgba(255,59,78,${0.3 + 0.55 * redEdge})` : 'rgba(255,255,255,0.12)'} />
        <Pill text="Another AI" color={C.red} size={26} style={{ ...tag, background: '#2a0d14' }} />
      </div>
      <div style={{ position: 'absolute', left: 40, right: 40, top: 866, textAlign: 'center', fontFamily: F.display, fontWeight: 900, letterSpacing: -1 }}>
        <div style={{ fontSize: 62, lineHeight: 1.05, color: C.text }}>One of these heists</div>
        <Punch><div style={{ fontSize: 92, lineHeight: 1.05, color: C.red, marginTop: 6, textShadow: '0 0 40px rgba(255,59,78,0.45)' }}>can't be won.</div></Punch>
      </div>
      <div style={{ position: 'absolute', left: 60, top: 1090 }}>
        <Footage clip="lockpick" crop={OURS_CROP} w={960} trim={1.0} rate={1.3} radius={22} border={`${C.cyan}66`} />
        <Pill text="RPForge AI" color={C.cyan} size={26} style={{ ...tag, background: '#062634' }} />
      </div>
    </AbsoluteFill>
  );
};
