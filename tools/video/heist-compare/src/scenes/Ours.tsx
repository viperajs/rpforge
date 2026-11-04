import React from 'react';
import { AbsoluteFill, Sequence, useCurrentFrame } from 'remotion';
import { C, F } from '../theme';
import { LABELS, STAGES } from '../data';
import { Footage, Rect } from '../Footage';
import { OURS as OURS_LONG, Cut } from '../timeline';
import { Backdrop, CutFlash, Pill, Rise } from '../ui';

// Our mini-game panel sits at x 760–1160, y 390–690 of the page; the board at x 385–1535, y 385–695, its stage bar at y 30–90.
const GAME_WIDE: Rect = [745, 375, 430, 330];
const BOARD_WIDE: Rect = [365, 300, 1190, 470];
const GAME_TALL: Rect = [745, 375, 430, 330];
const BOARD_TALL: [Rect, Rect] = [[372, 368, 560, 340], [985, 368, 560, 340]];

const Tracker: React.FC<{ current: number; vertical: boolean }> = ({ current, vertical }) => (
  <div style={{ display: 'flex', flexDirection: vertical ? 'row' : 'column', gap: vertical ? 12 : 16, justifyContent: 'center' }}>
    {STAGES.map((name, i) => {
      const done = i < current, now = i === current;
      const col = now ? C.cyan : done ? C.blue : 'rgba(255,255,255,0.18)';
      return (
        <div key={i} style={{ display: 'flex', flexDirection: vertical ? 'column' : 'row', alignItems: 'center', gap: vertical ? 8 : 18,
          width: vertical ? 228 : undefined, padding: vertical ? '14px 6px' : '12px 18px', borderRadius: 16,
          background: now ? C.cyanSoft : 'rgba(255,255,255,0.03)', border: `2px solid ${now ? C.cyan : done ? `${C.blue}99` : C.line}` }}>
          <span style={{ width: vertical ? 44 : 46, height: vertical ? 44 : 46, borderRadius: 99, flex: 'none', display: 'grid', placeItems: 'center',
            background: done || now ? col : 'transparent', border: `2px solid ${col}`, fontFamily: F.display, fontWeight: 900, fontSize: vertical ? 24 : 24,
            color: done || now ? '#05060b' : C.muted }}>{done ? '✓' : i + 1}</span>
          <span style={{ fontFamily: F.display, fontWeight: 800, fontSize: vertical ? 24 : 30, textAlign: 'center', lineHeight: 1.1,
            color: now ? C.text : done ? '#c9d0f2' : C.muted }}>{name}</span>
        </div>
      );
    })}
  </div>
);

export const Ours: React.FC<{ vertical: boolean; OURS?: readonly Cut[] }> = ({ vertical, OURS = OURS_LONG }) => {
  const frame = useCurrentFrame();
  const cut = [...OURS].reverse().find((c) => frame >= c.from) || OURS[0];
  // One label per run of cuts that share it.
  const runs: { key: keyof typeof LABELS; from: number; to: number }[] = [];
  OURS.forEach((c) => {
    const last = runs[runs.length - 1];
    if (last && last.key === c.label) last.to = c.from + c.dur; else runs.push({ key: c.label, from: c.from, to: c.from + c.dur });
  });
  return (
    <AbsoluteFill>
      <Backdrop accent={C.cyan} second={C.blue} />
      {OURS.map((c, i) => {
        const board = c.clip === 'board';
        return (
          <Sequence key={i} from={c.from} durationInFrames={c.dur} layout="none">
            <div style={{ position: 'absolute', left: vertical ? 60 : 720, top: vertical ? (board ? 520 : 430) : (board ? 330 : 130) }}>
              <Footage clip={c.clip} trim={c.trim} rate={c.rate} w={vertical ? 960 : (board ? 1140 : 1100)} radius={20} border={`${C.cyan}55`}
                crop={vertical ? (board ? BOARD_TALL[0] : GAME_TALL) : (board ? BOARD_WIDE : GAME_WIDE)}
                to={vertical && board ? BOARD_TALL[1] : undefined} dur={c.dur} />
            </div>
            <CutFlash color={C.cyan} />
          </Sequence>
        );
      })}
      {vertical ? (
        <>
          <div style={{ position: 'absolute', left: 0, right: 0, top: 200, display: 'flex', justifyContent: 'center' }}>
            <Rise delay={2}><Pill text="RPForge AI" color={C.cyan} size={32} /></Rise>
          </div>
          <div style={{ position: 'absolute', left: 60, right: 60, top: 280 }}><Tracker current={cut.stage} vertical /></div>
        </>
      ) : (
        <div style={{ position: 'absolute', left: 80, top: 62, width: 560 }}>
          <Rise delay={2}><Pill text="RPForge AI" color={C.cyan} size={28} /></Rise>
          <div style={{ marginTop: 40 }}><Tracker current={cut.stage} vertical={false} /></div>
        </div>
      )}
      {runs.map((r) => (
        <Sequence key={r.key} from={r.from} durationInFrames={r.to - r.from} layout="none">
          <div style={{ position: 'absolute', left: vertical ? 60 : 80, right: vertical ? 60 : undefined, top: vertical ? 1200 : 640, width: vertical ? undefined : 560,
            textAlign: vertical ? 'center' : 'left' }}>
            <Rise delay={3} dist={30}>
              <div style={{ width: 90, height: 8, borderRadius: 4, background: C.cyan, margin: vertical ? '0 auto 26px' : '0 0 26px', boxShadow: `0 0 24px ${C.cyan}` }} />
              {/* Each line whole: "client-trusted" must not break at its hyphen. */}
              <div style={{ fontFamily: F.display, fontWeight: 900, fontSize: vertical ? 76 : 54, lineHeight: 1.08, letterSpacing: -1, color: C.text }}>
                {LABELS[r.key].split('\n').map((line, i) => <div key={i} style={{ whiteSpace: 'nowrap' }}>{line}</div>)}
              </div>
            </Rise>
          </div>
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
