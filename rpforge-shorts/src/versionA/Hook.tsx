import React, {useMemo} from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {TypedCode} from '../components/Code';
import {Eyebrow} from '../components/Eyebrow';
import {Headline} from '../components/Headline';
import {SafeArea} from '../components/Layout';
import {SAMPLE_HOOK_LUA, VERSION_A} from '../config';
import {springAt} from '../lib/anim';
import {COLORS, SAFE, SPRINGS, VIDEO} from '../theme';

const CODE_SIZE = 30;
const LINE_HEIGHT = 1.6;
const CODE_TOP = 120;
/** Where the line being typed sits on screen (px from the top). */
const TYPING_Y = 1380;
/** The first frame already shows this many lines, so frame 0 is never empty. */
const PRETYPED_LINES = 20;
const CHARS_PER_FRAME = 13;

/** 0–3 s: "Still writing RP scripts by hand?" over fast-typed code. */
export const HookA: React.FC = () => {
  const frame = useCurrentFrame();
  const {hook} = VERSION_A;

  // Looped, so the typing never runs out before the cut, whatever the sample's length.
  const code = useMemo(() => `${SAMPLE_HOOK_LUA}\n\n${SAMPLE_HOOK_LUA}\n\n${SAMPLE_HOOK_LUA}`, []);
  const codeLines = useMemo(() => code.split('\n'), [code]);
  const starts = useMemo(() => {
    let s = 0;
    return codeLines.map((l) => {
      const at = s;
      s += l.length + 1;
      return at;
    });
  }, [codeLines]);

  const chars = starts[Math.min(PRETYPED_LINES, starts.length - 1)] + frame * CHARS_PER_FRAME;
  let line = 0;
  while (line + 1 < starts.length && starts[line + 1] <= chars) line++;
  const within = Math.min(1, (chars - starts[line]) / Math.max(1, codeLines[line].length));
  const anchor = (TYPING_Y - CODE_TOP) / (CODE_SIZE * LINE_HEIGHT);
  const scrollTo = Math.max(0, line + within - anchor);

  // Negative delays: frame 0 (the poster some feeds show) already has the hook on it.
  const eyebrow = springAt(frame, -6, SPRINGS.quick);
  const caretOn = Math.floor(frame / 8) % 2 === 0 || frame < 24;

  return (
    <AbsoluteFill>
      {/* The code being written by hand, behind everything. */}
      <AbsoluteFill
        style={{
          opacity: 0.4,
          maskImage: 'linear-gradient(to bottom, transparent 0%, #000 22%, #000 78%, transparent 100%)',
          WebkitMaskImage: 'linear-gradient(to bottom, transparent 0%, #000 22%, #000 78%, transparent 100%)',
        }}
      >
        <TypedCode
          code={code}
          chars={chars}
          fontSize={CODE_SIZE}
          lineHeight={LINE_HEIGHT}
          scrollTo={scrollTo}
          style={{position: 'absolute', left: 36, top: CODE_TOP}}
        />
      </AbsoluteFill>
      {/* A dark pool behind the headline so it reads over the code. */}
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 760px 600px at 50% ${((SAFE.top + SAFE.bottom) / 2 / VIDEO.height) * 100}%, rgba(11,11,13,0.97), rgba(11,11,13,0.86) 50%, transparent 100%)`,
        }}
      />
      <SafeArea justify="center" gap={44}>
        {hook.eyebrow ? (
          <Eyebrow size={32} style={{opacity: eyebrow, transform: `translateY(${(1 - eyebrow) * 14}px)`}}>
            {hook.eyebrow}
          </Eyebrow>
        ) : null}
        <Headline
          text={hook.headline}
          maxSize={176}
          delay={-5}
          stagger={3}
          lineHeight={1.0}
          suffix={
            <span
              style={{
                display: 'inline-block',
                width: '0.07em',
                height: '0.82em',
                marginLeft: '0.08em',
                verticalAlign: '-0.06em',
                background: COLORS.accent,
                opacity: caretOn ? 1 : 0,
              }}
            />
          }
        />
      </SafeArea>
    </AbsoluteFill>
  );
};
