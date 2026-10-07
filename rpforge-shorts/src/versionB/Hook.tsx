import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Headline} from '../components/Headline';
import {SafeArea} from '../components/Layout';
import {VERSION_B} from '../config';
import {progress, springAt} from '../lib/anim';
import {COLORS, FONTS, SPRINGS} from '../theme';

/** When the price lands. */
const PRICE_AT = 24;

/** 0–2 s: "1 credit = 1 script." then the price per credit slams in. */
export const HookB: React.FC = () => {
  const frame = useCurrentFrame();
  const {hook} = VERSION_B;

  // The lines above dip a little when the price lands.
  const recoil = Math.sin(Math.PI * progress(frame, PRICE_AT + 2, PRICE_AT + 10)) * 16;
  const flash = interpolate(frame, [PRICE_AT, PRICE_AT + 3, PRICE_AT + 18], [0, 0.5, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const note = springAt(frame, PRICE_AT + 12, SPRINGS.smooth);

  return (
    <AbsoluteFill>
      <AbsoluteFill
        style={{background: `radial-gradient(circle 760px at 50% 60%, rgba(249,115,22,${flash}), transparent 72%)`}}
      />
      <SafeArea justify="center">
        <div style={{transform: `translateY(${recoil}px)`}}>
          {/* Starts mid-slam so frame 0 (the poster some feeds show) already reads. */}
          <Headline text={hook.headline} maxSize={204} motion="slam" delay={-3} stagger={7} lineHeight={1.0} />
        </div>
        <div style={{height: 34}} />
        <Headline
          text={`*${hook.price}*`}
          maxSize={350}
          motion="slam"
          slamFrom={2.5}
          delay={PRICE_AT}
          lineHeight={1.0}
          letterSpacing="-0.05em"
        />
        <div
          style={{
            marginTop: 26,
            fontFamily: FONTS.mono,
            fontSize: 34,
            fontWeight: 600,
            letterSpacing: '0.06em',
            color: COLORS.body,
            opacity: note,
            transform: `translateY(${(1 - note) * 14}px)`,
          }}
        >
          {hook.note}
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};
