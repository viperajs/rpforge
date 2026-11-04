import React from 'react';
import { AbsoluteFill, Img, staticFile } from 'remotion';
import { C, F } from '../theme';
import { SITE } from '../data';
import { Backdrop, Rise, useIn } from '../ui';

// "RPForge AI — scripts that actually run." and the site.
export const Cta: React.FC<{ vertical: boolean }> = ({ vertical }) => {
  const k = useIn(0, 14, 160);
  return (
    <AbsoluteFill>
      <Backdrop accent="#ff8a3d" second={C.blue} />
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center', textAlign: 'center' }}>
        <Img src={staticFile('mark.png')} style={{ width: vertical ? 420 : 380, transform: `scale(${0.85 + 0.15 * k})`, opacity: Math.min(1, k * 1.4),
          filter: 'drop-shadow(0 20px 50px rgba(255,138,61,0.35))' }} />
        <Rise delay={4}>
          <div style={{ fontFamily: F.display, fontWeight: 900, fontSize: vertical ? 120 : 132, letterSpacing: -3, lineHeight: 1.05, marginTop: 26 }}>
            <span style={{ color: '#f4f4f8' }}>RP</span>
            <span style={{ background: 'linear-gradient(90deg, #ff8a3d, #fb923c)', WebkitBackgroundClip: 'text', color: 'transparent' }}>Forge</span>
            <span style={{ color: '#f4f4f8' }}> AI</span>
          </div>
        </Rise>
        <Rise delay={10}>
          <div style={{ fontFamily: F.display, fontWeight: 800, fontSize: vertical ? 64 : 60, lineHeight: 1.15, color: C.text, marginTop: 18, maxWidth: vertical ? 900 : 1400 }}>
            Scripts that actually run.
          </div>
        </Rise>
        <Rise delay={18}>
          <div style={{ marginTop: vertical ? 56 : 46, display: 'inline-block', fontFamily: F.ui, fontWeight: 700, fontSize: vertical ? 56 : 48, color: C.text,
            padding: vertical ? '18px 46px' : '16px 42px', borderRadius: 999, border: `3px solid ${C.cyan}`, background: C.cyanSoft, boxShadow: `0 0 40px ${C.cyan}44` }}>
            {SITE}
          </div>
        </Rise>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
