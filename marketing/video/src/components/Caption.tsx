// Burned-in captions: heavy white type with a dark outline. Each word lands on
// its own frame (its cue), so with the voice-over the words arrive as they are
// spoken. Lines are given one by one (no automatic wrapping), so what a line
// holds and where it breaks is decided here and checked on the stills.
// *Stars* mark the words drawn in the accent colour.
import React from 'react';
import {interpolate, interpolateColors, random, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {COLORS, FONT_DISPLAY, SAFE, SAFE_WIDTH} from '../theme';

type Word = {text: string; accent: boolean};

export const parseLine = (line: string): Word[] => {
  const words: Word[] = [];
  line.split('*').forEach((part, i) => {
    for (const text of part.split(' ')) {
      if (text) words.push({text, accent: i % 2 === 1});
    }
  });
  return words;
};

export const outline = (size: number): React.CSSProperties => ({
  WebkitTextStroke: `${Math.round(size * 0.17)}px #04050a`,
  paintOrder: 'stroke fill',
  textShadow: `0 ${Math.round(size * 0.07)}px ${Math.round(size * 0.3)}px rgba(0, 0, 0, 0.75)`,
});

const clamp01 = (n: number): number => Math.max(0, Math.min(1, n));

type CaptionProps = {
  lines: string[];
  // The band of the frame the caption is centred in (inside the safe area).
  top: number;
  bottom: number;
  size?: number;
  weight?: number;
  // The frame each word lands on, counted like useCurrentFrame() counts here.
  // Without cues the words follow each other two frames apart.
  cues?: number[];
  // The frame the caption starts to leave on.
  until?: number;
  // pop: a word appears on its cue. pulse: every word is there from the first
  // frame and swells on its cue (the hook has to read on frame 0).
  // still: no motion (the cover).
  mode?: 'pop' | 'pulse' | 'still';
  // Degrees the whole block leans.
  tilt?: number;
};

export const Caption: React.FC<CaptionProps> = ({
  lines,
  top,
  bottom,
  size = 88,
  weight = 800,
  cues,
  until,
  mode = 'pop',
  tilt = 0,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const leave = until === undefined ? 0 : interpolate(frame, [until, until + 5], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const parsed = lines.map(parseLine);
  const total = parsed.reduce((n, words) => n + words.length, 0);
  const cueOf = (i: number): number => cues?.[i] ?? i * 2;

  let index = 0;
  return (
    <div
      style={{
        position: 'absolute',
        left: SAFE.left,
        width: SAFE_WIDTH,
        top,
        height: bottom - top,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        opacity: 1 - leave,
        transform: `translateY(${-34 * leave}px) rotate(${tilt}deg) scale(${1 - 0.06 * leave})`,
        filter: leave > 0 ? `blur(${leave * 8}px)` : undefined,
        fontFamily: FONT_DISPLAY,
        fontWeight: weight,
        fontSize: size,
        lineHeight: 1.12,
        letterSpacing: '-0.01em',
        color: COLORS.text,
        textAlign: 'center',
        ...outline(size),
      }}
    >
      {parsed.map((words, l) => (
        <div key={l} style={{whiteSpace: 'nowrap'}}>
          {words.map((word, w) => {
            const i = index++;
            const cue = cueOf(i);
            const next = i + 1 < total ? cueOf(i + 1) : cue + 14;
            const t = frame - cue;
            // While a word is the one being said it stands a little taller.
            const spoken = clamp01(t / 3) * (1 - clamp01((frame - next) / 4));
            let opacity = 1;
            let transform = 'none';
            let color: string = word.accent ? COLORS.accent : COLORS.text;
            if (mode === 'pop') {
              const pop = spring({frame: t, fps, config: {damping: 10, stiffness: 240, mass: 0.55}});
              const lean = (random(`lean-${word.text}-${i}`) - 0.5) * 16;
              opacity = clamp01(t / 2);
              transform = `translateY(${(1 - pop) * 46}px) rotate(${(1 - pop) * lean}deg) scale(${
                (0.55 + 0.45 * pop) * (1 + 0.07 * spoken)
              })`;
              if (word.accent) {
                // An accent word lands white-hot and cools to the accent colour.
                color = interpolateColors(t, [0, 9], ['#fff3d6', COLORS.accent]);
              }
            } else if (mode === 'pulse') {
              const swell = interpolate(t, [0, 3, 10], [0, 1, 0], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              });
              transform = `scale(${1 + 0.13 * swell}) translateY(${-8 * swell}px)`;
            }
            return (
              <span
                key={w}
                style={{
                  display: 'inline-block',
                  marginRight: w === words.length - 1 ? 0 : '0.26em',
                  color,
                  opacity,
                  transform,
                }}
              >
                {word.text}
              </span>
            );
          })}
        </div>
      ))}
    </div>
  );
};
