import React from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';
import { C, F } from '../theme';
import { PROMPT } from '../data';
import { Backdrop, Pill, Rise } from '../ui';

// "Same prompt. Two AI generators." and the prompt typing in.
export const Hook: React.FC<{ vertical: boolean }> = ({ vertical }) => {
  const frame = useCurrentFrame();
  const typed = PROMPT.slice(0, Math.max(0, Math.min(PROMPT.length, Math.floor((frame - 28) * 0.85))));
  const caretOn = typed.length < PROMPT.length || Math.floor(frame / 9) % 2 === 0;
  const title = vertical ? 108 : 132;
  return (
    <AbsoluteFill>
      <Backdrop accent={C.red} second={C.blue} />
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center', padding: vertical ? '0 60px' : '0 120px' }}>
        <div style={{ width: vertical ? 960 : 1500, display: 'flex', flexDirection: 'column', alignItems: vertical ? 'center' : 'flex-start', gap: vertical ? 54 : 46 }}>
          <div style={{ fontFamily: F.display, fontWeight: 900, fontSize: title, lineHeight: 1.02, letterSpacing: -2, color: C.text, textAlign: vertical ? 'center' : 'left' }}>
            <Rise delay={2}>Same prompt.</Rise>
            <Rise delay={9}><span style={{ color: C.muted }}>Two AI {vertical ? <br /> : null}generators.</span></Rise>
          </div>
          <Rise delay={18} style={{ width: '100%' }}>
            <div style={{ width: vertical ? 960 : 1500, boxSizing: 'border-box', borderRadius: 22, border: `2px solid ${C.line}`, background: 'rgba(16, 19, 36, 0.85)', padding: vertical ? '30px 34px' : '30px 38px',
              boxShadow: '0 30px 80px rgba(0,0,0,0.5)' }}>
              <div style={{ fontFamily: F.ui, fontWeight: 700, fontSize: vertical ? 26 : 22, letterSpacing: 3, color: C.muted, marginBottom: 14 }}>THE PROMPT</div>
              <div style={{ fontFamily: F.mono, fontWeight: 400, fontSize: vertical ? 48 : 46, lineHeight: 1.35, color: C.text, minHeight: vertical ? 186 : 60 }}>
                {typed}<span style={{ display: 'inline-block', width: '0.55em', height: '1.05em', verticalAlign: '-0.15em', marginLeft: 4,
                  background: caretOn ? C.cyan : 'transparent' }} />
              </div>
            </div>
          </Rise>
          <div style={{ display: 'flex', gap: 24, flexWrap: 'wrap', justifyContent: vertical ? 'center' : 'flex-start' }}>
            <Rise delay={88}><Pill text="Another AI generator" color={C.red} size={vertical ? 30 : 26} /></Rise>
            <Rise delay={94}><Pill text="RPForge AI" color={C.cyan} size={vertical ? 30 : 26} /></Rise>
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
