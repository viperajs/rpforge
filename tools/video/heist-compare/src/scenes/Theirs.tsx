import React from 'react';
import { AbsoluteFill, Sequence, interpolate, useCurrentFrame } from 'remotion';
import { C, F } from '../theme';
import { BUGS } from '../data';
import { Code } from '../Code';
import { Footage, Rect } from '../Footage';
import { THEIRS as THEIRS_LONG } from '../timeline';

type Beats = typeof THEIRS_LONG;
import { Backdrop, CutFlash, Mark, Pill, Rise, clamp, useIn } from '../ui';

// Their panel sits at x 660–1260, y 302–778 of the page.
const CROP_WIDE: Rect = [500, 250, 920, 517];
const CROP_TALL: Rect = [630, 280, 660, 514];

const BugCard: React.FC<{ i: number; vertical: boolean; bugDur: number }> = ({ i, vertical, bugDur }) => {
  const frame = useCurrentFrame();
  const bug = BUGS[i];
  const k = useIn(0, 16, 190);
  const out = interpolate(frame, [bugDur - 7, bugDur], [0, 1], clamp);
  const last = i === BUGS.length - 1;
  return (
    <div style={{ opacity: Math.min(1, k * 1.5) * (last ? 1 : 1 - out), transform: `translateY(${(1 - k) * 40 - (last ? 0 : out * 20)}px)`,
      width: '100%', borderRadius: 24, background: C.panel, border: `2px solid ${C.red}55`, boxShadow: `0 30px 90px rgba(0,0,0,0.55), 0 0 60px ${C.red}18`,
      padding: vertical ? '30px 32px 34px' : '34px 40px 38px', display: 'flex', flexDirection: 'column', gap: vertical ? 18 : 20 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 18, flexWrap: 'wrap' }}>
        <Pill text={`Bug ${i + 1}/3`} color={C.red} size={vertical ? 26 : 22} />
        <span style={{ fontFamily: F.mono, fontSize: vertical ? 28 : 22, color: C.muted }}>{bug.where}</span>
      </div>
      <div style={{ fontFamily: F.display, fontWeight: 900, fontSize: vertical ? 68 : 74, lineHeight: 1.04, letterSpacing: -1, color: C.red }}>{bug.title}</div>
      <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: vertical ? 34 : 32, lineHeight: 1.35, color: C.text }}>{bug.detail}</div>
      <div style={{ borderRadius: 16, background: 'rgba(5, 6, 12, 0.85)', border: `1.5px solid ${C.line}`, padding: vertical ? '20px 14px 22px 4px' : '22px 22px 24px 8px' }}>
        <Code blocks={bug.blocks} size={vertical ? 27 : 22} cols={vertical ? 48 : 60} />
      </div>
      <div style={{ alignSelf: 'flex-start', fontFamily: F.mono, fontWeight: 600, fontSize: vertical ? 27 : 22, color: C.red, background: C.redSoft,
        border: `1.5px solid ${C.red}66`, borderRadius: 12, padding: '8px 16px' }}>{bug.note}</div>
    </div>
  );
};

// The three titles collect under the frozen footage (16:9 only).
const Tally: React.FC<{ THEIRS: Beats }> = ({ THEIRS }) => {
  const frame = useCurrentFrame();
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {BUGS.map((b, i) => {
        const at = THEIRS.bug0 + i * THEIRS.bugDur;
        const k = interpolate(frame, [at + 4, at + 14], [0, 1], clamp);
        return (
          <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 18, opacity: k, transform: `translateX(${(1 - k) * -30}px)` }}>
            <Mark ok={false} size={50} />
            <span style={{ fontFamily: F.display, fontWeight: 800, fontSize: 36, color: C.text }}>{b.title}</span>
          </div>
        );
      })}
    </div>
  );
};

// quick (the short): already frozen on the frame the hook ended on (their clip at 6.6 s), no "It looks fine…".
export const Theirs: React.FC<{ vertical: boolean; THEIRS?: Beats; quick?: boolean }> = ({ vertical, THEIRS = THEIRS_LONG, quick = false }) => {
  const frame = useCurrentFrame();
  const shrink = quick ? 1 : interpolate(frame, [THEIRS.freeze, THEIRS.freeze + 14], [0, 1], { ...clamp, easing: (t) => 1 - Math.pow(1 - t, 3) });
  const looks = quick ? 0 : interpolate(frame, [36, 48], [0, 1], clamp) * (1 - interpolate(frame, [THEIRS.freeze - 4, THEIRS.freeze + 4], [0, 1], clamp));
  const until = interpolate(frame, [THEIRS.freeze + 6, THEIRS.freeze + 16], [0, 1], clamp);
  const lerp = (a: number, b: number) => a + (b - a) * shrink;
  const footW = vertical ? 960 : 1440;
  // Where the footage sits: full size, then (frozen) small in the corner.
  const box = vertical
    ? { x: lerp(60, 60), y: lerp(330, 280), s: lerp(1, 0.36) }
    : { x: lerp(240, 80), y: lerp(170, 175), s: lerp(1, 0.5) };
  return (
    <AbsoluteFill>
      <Backdrop accent={C.red} />
      <div style={{ position: 'absolute', left: vertical ? 0 : 80, right: vertical ? 0 : undefined, top: vertical ? 200 : 62, display: 'flex', justifyContent: vertical ? 'center' : 'flex-start' }}>
        <Rise delay={2}><Pill text="Another AI generator" color={C.red} size={vertical ? 32 : 28} /></Rise>
      </div>
      <div style={{ position: 'absolute', left: box.x, top: box.y, transform: `scale(${box.s})`, transformOrigin: '0 0' }}>
        <Footage clip="theirs" crop={vertical ? CROP_TALL : CROP_WIDE} w={footW} trim={quick ? 6.6 : 0.3} rate={1.3} freezeAt={THEIRS.freeze}
          border={frame >= THEIRS.freeze ? `${C.red}aa` : C.line} radius={vertical ? 22 : 18} />
        {frame >= THEIRS.freeze ? (
          <div style={{ position: 'absolute', top: 24, right: 24, fontFamily: F.display, fontWeight: 900, fontSize: vertical ? 40 : 46, letterSpacing: 4,
            color: '#fff', background: C.red, padding: '6px 18px', borderRadius: 10, opacity: until }}>FROZEN</div>
        ) : null}
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: vertical ? 1130 : 1000, textAlign: 'center', opacity: looks,
        fontFamily: F.display, fontWeight: 800, fontSize: vertical ? 64 : 52, color: C.text }}>
        It looks fine…
      </div>
      {vertical ? (
        <div style={{ position: 'absolute', left: 440, right: 60, top: 330, opacity: until,
          fontFamily: F.display, fontWeight: 800, fontSize: 48, lineHeight: 1.15, color: C.text }}>{quick ? <>Score 100+?<br />Rejected.</> : <>…until you<br />read the code.</>}</div>
      ) : (
        <div style={{ position: 'absolute', left: 80, top: 175 + 809 * 0.5 + 34, width: 720, opacity: until }}>
          <div style={{ fontFamily: F.display, fontWeight: 800, fontSize: 40, color: C.text, marginBottom: 30 }}>…until you read the code.</div>
          <Tally THEIRS={THEIRS} />
        </div>
      )}
      {BUGS.map((_, i) => (
        <Sequence key={i} from={THEIRS.bug0 + i * THEIRS.bugDur} durationInFrames={i === BUGS.length - 1 ? undefined : THEIRS.bugDur} layout="none">
          <div style={{ position: 'absolute', left: vertical ? 60 : 850, top: vertical ? 590 : 150, width: vertical ? 960 : 1000 }}>
            <BugCard i={i} vertical={vertical} bugDur={THEIRS.bugDur} />
          </div>
        </Sequence>
      ))}
      <CutFlash color={C.red} at={THEIRS.freeze} />
    </AbsoluteFill>
  );
};
