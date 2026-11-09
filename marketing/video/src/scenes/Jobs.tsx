import React from 'react';
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { LAYOUT } from '../layout';
import { C, F } from '../theme';
import { Chip } from '../components/Chip';
import { wordStart } from '../components/words';
import snippet from '../generated/snippet.json';
import type { SceneProps } from '../Video';

type Tok = { c: string; color?: string };
const LINES = (snippet as { lines: Tok[][] }).lines;

// Which lines the three callouts light up (0-based, matching the snippet).
const RANK_LINES = [11, 12, 13, 14];
const JOB_LINES = [5, 6, 7, 8, 9];

/** Scene 6: an animated code card — our own QBCore server snippet: the job
 * check, then grade compared to grade — with the three callouts from the line. */
export const Jobs: React.FC<SceneProps> = ({ scene, format }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const vertical = format === '9x16';
  const font = L.code.font;
  const lh = font * 1.62;
  const rankAt = Math.round(wordStart(scene.text, scene.seconds, /^rank/) * fps);
  const ledgerAt = Math.round(wordStart(scene.text, scene.seconds, /^ledger/) * fps);
  const stashAt = Math.round(wordStart(scene.text, scene.seconds, /^stash/) * fps);
  const appear = spring({ frame, fps, durationInFrames: 9, config: { damping: 16, stiffness: 170 } });
  const drift = interpolate(frame, [0, scene.durationInFrames], [0, -24]);
  const chipSize = vertical ? 30 : 32;

  const highlight = (i: number) => {
    const inRank = RANK_LINES.includes(i) && frame >= rankAt;
    const inJob = JOB_LINES.includes(i) && frame >= 14 && frame < rankAt;
    if (!inRank && !inJob) return 'transparent';
    const at = inRank ? rankAt : 14;
    const s = spring({ frame: frame - at, fps, durationInFrames: 10, config: { damping: 20, stiffness: 160 } });
    return `rgba(249,115,22,${0.14 * s})`;
  };

  return (
    <AbsoluteFill>
      <div style={{ position: 'absolute', left: L.code.x, top: L.code.y, width: L.code.w, perspective: 2000 }}>
        <div style={{
          transform: `rotateX(2deg) rotateY(-3deg) scale(${0.9 + 0.1 * appear}) translateY(${drift}px)`, opacity: appear,
          background: C.surface, border: `1px solid ${C.lineStrong}`, borderRadius: 26, overflow: 'hidden',
          boxShadow: '0 60px 140px rgba(0,0,0,0.7), 0 0 80px rgba(249,115,22,0.08)',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '18px 26px', borderBottom: `1px solid ${C.line}`, background: C.surface2 }}>
            {[C.accent2, C.warn, C.ok].map((c) => <span key={c} style={{ width: 13, height: 13, borderRadius: 999, background: c, opacity: 0.85 }} />)}
            <span style={{ marginLeft: 12, fontFamily: F.mono, fontSize: font * 0.8, color: C.subtle }}>server/jobs.lua</span>
            <span style={{ marginLeft: 'auto', fontFamily: F.mono, fontSize: font * 0.7, color: C.faint }}>QBCore</span>
          </div>
          <div style={{ padding: `${font * 0.8}px ${font * 1.1}px`, fontFamily: F.mono, fontSize: font, lineHeight: `${lh}px` }}>
            {LINES.map((line, i) => {
              const s = spring({ frame: frame - 4 - i * 1.6, fps, durationInFrames: 8, config: { damping: 18, stiffness: 180 } });
              return (
                <div key={i} style={{
                  display: 'flex', whiteSpace: 'pre', opacity: s, transform: `translateX(${(1 - s) * -30}px)`,
                  background: highlight(i), borderRadius: 8, margin: `0 -${font * 0.5}px`, padding: `0 ${font * 0.5}px`,
                  borderLeft: RANK_LINES.includes(i) && frame >= rankAt ? `3px solid ${C.accent}` : '3px solid transparent',
                }}>
                  <span style={{ flexShrink: 0, width: font * 2.3, color: C.faint, userSelect: 'none', textAlign: 'right', paddingRight: font * 0.9, boxSizing: 'border-box' }}>{i + 1}</span>
                  <span style={{ whiteSpace: 'pre', flexShrink: 0 }}>
                    {line.length === 0 ? ' ' : line.map((t, j) => <span key={j} style={{ color: t.color ?? C.text }}>{t.c}</span>)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
      <div style={vertical
        ? { position: 'absolute', left: 0, right: 0, top: L.chipsY + 20, display: 'flex', justifyContent: 'center', gap: 16, flexWrap: 'wrap', padding: '0 60px' }
        : { position: 'absolute', left: L.code.x + L.code.w + 70, top: 250, display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 26 }}>
        <Chip at={rankAt} size={chipSize}>rank checked on the server</Chip>
        <Chip at={ledgerAt} size={chipSize} color={C.ok}>society ledger</Chip>
        <Chip at={stashAt} size={chipSize} color={C.info}>job stash locked</Chip>
      </div>
    </AbsoluteFill>
  );
};
