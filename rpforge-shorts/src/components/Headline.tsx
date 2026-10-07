import React, {useMemo} from 'react';
import {useCurrentFrame} from 'remotion';
import {mix, springAt} from '../lib/anim';
import {fitLines, lines, parseAccents} from '../lib/text';
import {COLORS, FONTS, SAFE_WIDTH, SPRINGS} from '../theme';

export type HeadlineMotion = 'rise' | 'slam' | 'none';

type FitOptions = {
  text: string;
  maxSize: number;
  width?: number;
  weight?: number;
  letterSpacing?: string;
  fontFamily?: string;
};

const DEFAULTS = {
  width: SAFE_WIDTH,
  weight: 800,
  letterSpacing: '-0.035em',
  fontFamily: FONTS.display,
};

/** The size a headline gets; pass several blocks' text joined with "\n" to
 *  give them one shared size. */
export const useHeadlineSize = ({text, maxSize, ...rest}: FitOptions) => {
  const o = {...DEFAULTS, ...rest};
  return useMemo(
    () => fitLines({text, width: o.width, maxSize, fontFamily: o.fontFamily, fontWeight: o.weight, letterSpacing: o.letterSpacing}),
    [text, maxSize, o.width, o.fontFamily, o.weight, o.letterSpacing],
  );
};

/**
 * Multi-line headline from config markup ("\n" = new line, *x* = orange).
 * Every line shares one font size: the largest that fits `width`, capped at
 * `maxSize` (or exactly `size` when given). Lines enter one after another.
 */
export const Headline: React.FC<
  FitOptions & {
    size?: number;
    lineHeight?: number;
    align?: 'left' | 'center';
    color?: string;
    accentColor?: string;
    delay?: number;
    stagger?: number;
    motion?: HeadlineMotion;
    /** Starting scale of a slam. */
    slamFrom?: number;
    /** Drawn right after the last line's text (e.g. a caret). */
    suffix?: React.ReactNode;
    style?: React.CSSProperties;
  }
> = ({
  text,
  maxSize,
  size: fixedSize,
  width = DEFAULTS.width,
  weight = DEFAULTS.weight,
  letterSpacing = DEFAULTS.letterSpacing,
  fontFamily = DEFAULTS.fontFamily,
  lineHeight = 1.02,
  align = 'center',
  color = COLORS.heading,
  accentColor = COLORS.accent,
  delay = 0,
  stagger = 4,
  motion = 'rise',
  slamFrom = 1.5,
  suffix,
  style,
}) => {
  const frame = useCurrentFrame();
  const fitted = useHeadlineSize({text, maxSize, width, weight, letterSpacing, fontFamily});
  const size = fixedSize ?? fitted;
  const all = lines(text);

  return (
    <div style={{width, textAlign: align, ...style}}>
      {all.map((line, i) => {
        const t =
          motion === 'none'
            ? 1
            : springAt(frame, delay + i * stagger, motion === 'slam' ? SPRINGS.slam : SPRINGS.snappy);
        const opacity = motion === 'none' ? 1 : Math.min(1, Math.max(0, t) * (motion === 'slam' ? 2.5 : 1.4));
        const transform =
          motion === 'slam'
            ? `scale(${mix(t, slamFrom, 1)})`
            : motion === 'rise'
              ? `translateY(${(1 - t) * size * 0.42}px)`
              : undefined;
        return (
          <div
            key={i}
            style={{
              fontFamily,
              fontWeight: weight,
              fontSize: size,
              lineHeight,
              letterSpacing,
              color,
              whiteSpace: 'pre',
              opacity,
              transform,
              transformOrigin: align === 'center' ? '50% 55%' : '0% 55%',
            }}
          >
            {parseAccents(line).map((seg, j) => (
              <span key={j} style={seg.accent ? {color: accentColor} : undefined}>
                {seg.text}
              </span>
            ))}
            {i === all.length - 1 && suffix}
          </div>
        );
      })}
    </div>
  );
};
