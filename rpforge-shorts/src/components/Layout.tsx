import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {exitProgress} from '../lib/anim';
import {COLORS, FONTS, SAFE, SAFE_HEIGHT, SAFE_WIDTH, VIDEO} from '../theme';

/** A flex column filling exactly the safe area. */
export const SafeArea: React.FC<{
  children: React.ReactNode;
  justify?: React.CSSProperties['justifyContent'];
  align?: React.CSSProperties['alignItems'];
  gap?: number;
  style?: React.CSSProperties;
}> = ({children, justify = 'center', align = 'center', gap = 0, style}) => (
  <div
    style={{
      position: 'absolute',
      left: SAFE.left,
      top: SAFE.top,
      width: SAFE_WIDTH,
      height: SAFE_HEIGHT,
      display: 'flex',
      flexDirection: 'column',
      justifyContent: justify,
      alignItems: align,
      gap,
      ...style,
    }}
  >
    {children}
  </div>
);

/** One scene's content; fades and lifts away over its last `exit` frames. */
export const Scene: React.FC<{duration: number; exit?: number; children: React.ReactNode}> = ({
  duration,
  exit = 8,
  children,
}) => {
  const frame = useCurrentFrame();
  const t = exit > 0 ? exitProgress(frame, duration, exit) : 0;
  return (
    <AbsoluteFill style={{opacity: 1 - t, transform: `translateY(${-30 * t}px)`}}>{children}</AbsoluteFill>
  );
};

/** Debug overlay: shades where platform UI sits. Toggle with the
 *  `showSafeZones` prop (Studio props panel or --props). */
export const SafeZoneOverlay: React.FC = () => {
  const band = (top: number, height: number, label: string) => (
    <div
      style={{
        position: 'absolute',
        left: 0,
        top,
        width: VIDEO.width,
        height,
        background: 'repeating-linear-gradient(45deg, rgba(239,68,68,0.28) 0 18px, rgba(239,68,68,0.14) 18px 36px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        fontFamily: FONTS.mono,
        fontSize: 28,
        fontWeight: 700,
        color: '#fecaca',
        letterSpacing: '0.08em',
      }}
    >
      {label}
    </div>
  );
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {band(0, SAFE.top, 'TOP 15% · PLATFORM UI')}
      {band(SAFE.bottom, VIDEO.height - SAFE.bottom, 'BOTTOM 20% · CAPTION + BUTTONS')}
      {[SAFE.left, SAFE.right].map((x) => (
        <div
          key={x}
          style={{
            position: 'absolute',
            left: x - 1,
            top: SAFE.top,
            height: SAFE_HEIGHT,
            borderLeft: `2px dashed ${COLORS.error}`,
            opacity: 0.7,
          }}
        />
      ))}
    </AbsoluteFill>
  );
};
