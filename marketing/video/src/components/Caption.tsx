// Burned-in captions: heavy white type with a dark outline, one word after
// another. Lines are given one by one (no automatic wrapping), so what a line
// holds and where it breaks is decided here and checked on the stills.
// *Stars* mark the words drawn in the accent colour.
import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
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

type CaptionProps = {
  lines: string[];
  // The band of the frame the caption is centred in (inside the safe area).
  top: number;
  bottom: number;
  size?: number;
  // Frames the caption is on screen; it fades over the last few.
  duration?: number;
  // Frames between one word and the next.
  stagger?: number;
  // Start with every word already in place (the first frame of the short).
  instant?: boolean;
  weight?: number;
};

export const Caption: React.FC<CaptionProps> = ({
  lines,
  top,
  bottom,
  size = 88,
  duration,
  stagger = 2,
  instant = false,
  weight = 800,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const exit = duration === undefined ? 1 : interpolate(frame, [duration - 5, duration - 1], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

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
        opacity: exit,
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
      {lines.map((line, l) => (
        <div key={l} style={{whiteSpace: 'nowrap'}}>
          {parseLine(line).map((word, w) => {
            const at = index++ * stagger;
            const pop = instant
              ? 1
              : spring({frame: frame - at, fps, config: {damping: 14, stiffness: 220, mass: 0.6}});
            return (
              <span
                key={w}
                style={{
                  display: 'inline-block',
                  marginRight: w === parseLine(line).length - 1 ? 0 : '0.26em',
                  color: word.accent ? COLORS.accent : COLORS.text,
                  opacity: instant ? 1 : interpolate(frame - at, [0, 3], [0, 1], {
                    extrapolateLeft: 'clamp',
                    extrapolateRight: 'clamp',
                  }),
                  transform: `translateY(${(1 - pop) * 26}px) scale(${0.86 + 0.14 * pop})`,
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
