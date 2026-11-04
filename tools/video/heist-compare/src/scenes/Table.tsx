import React from 'react';
import { AbsoluteFill } from 'remotion';
import { C, F } from '../theme';
import { TABLE, Cell } from '../data';
import { Backdrop, Mark, Rise } from '../ui';

const Value: React.FC<{ v: Cell; ours: boolean; size: number }> = ({ v, ours, size }) => typeof v === 'boolean'
  ? <Mark ok={v} size={size} />
  : <span style={{ fontFamily: F.display, fontWeight: 900, fontSize: size * 0.95, lineHeight: 1, color: ours ? C.cyan : C.red }}>{v}</span>;

export const Table: React.FC<{ vertical: boolean; fast?: boolean }> = ({ vertical, fast = false }) => {
  const w = vertical ? 960 : 1460, labelW = vertical ? 470 : 700, colW = (w - labelW) / 2, rowH = vertical ? 168 : 132, icon = vertical ? 92 : 80;
  const head = (text: string, col: string) => (
    <div style={{ width: colW, textAlign: 'center', fontFamily: F.display, fontWeight: 800, fontSize: vertical ? 30 : 32, lineHeight: 1.15, color: col,
      textTransform: 'uppercase', letterSpacing: 1, whiteSpace: 'pre-line' }}>{text}</div>
  );
  return (
    <AbsoluteFill>
      <Backdrop accent={C.blue} second={C.red} />
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center' }}>
        <div style={{ width: w }}>
          <Rise delay={0}>
            <div style={{ fontFamily: F.display, fontWeight: 900, fontSize: vertical ? 70 : 64, letterSpacing: -1, color: C.text, marginBottom: vertical ? 50 : 40,
              textAlign: vertical ? 'center' : 'left', whiteSpace: 'pre-line' }}>{vertical ? 'Same prompt.\nSide by side.' : 'Same prompt. Side by side.'}</div>
          </Rise>
          <Rise delay={4}>
            <div style={{ display: 'flex', alignItems: 'flex-end', paddingBottom: 18, borderBottom: `2px solid ${C.line}` }}>
              <div style={{ width: labelW }} />
              {head(vertical ? 'Another AI\ngenerator' : 'Another AI generator', C.red)}
              {head('RPForge AI', C.cyan)}
            </div>
          </Rise>
          {TABLE.map(([label, theirs, ours], i) => (
            <Rise key={i} delay={fast ? 6 + i * 7 : 10 + i * 12} dist={30}>
              <div style={{ display: 'flex', alignItems: 'center', height: rowH, borderBottom: `2px solid ${C.line}` }}>
                <div style={{ width: labelW, fontFamily: F.ui, fontWeight: 700, fontSize: vertical ? 44 : 46, lineHeight: 1.15, color: C.text, paddingRight: 20 }}>{label}</div>
                <div style={{ width: colW, display: 'grid', placeItems: 'center' }}><Value v={theirs} ours={false} size={icon} /></div>
                <div style={{ width: colW, display: 'grid', placeItems: 'center', background: C.cyanSoft, height: '100%' }}><Value v={ours} ours size={icon} /></div>
              </div>
            </Rise>
          ))}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
