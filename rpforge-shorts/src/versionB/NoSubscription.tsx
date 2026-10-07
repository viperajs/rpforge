import React from 'react';
import {useCurrentFrame} from 'remotion';
import {Eyebrow} from '../components/Eyebrow';
import {Headline, useHeadlineSize} from '../components/Headline';
import {SafeArea} from '../components/Layout';
import {VERSION_B} from '../config';
import {progress, springAt} from '../lib/anim';
import {COLORS, FONTS, SPRINGS} from '../theme';

const SPECS_AT = 64;

/** 15–22 s: "No subscription." / "Credits never expire." on two big lines. */
export const NoSubscriptionB: React.FC<{duration: number}> = ({duration}) => {
  const frame = useCurrentFrame();
  const ns = VERSION_B.noSubscription;
  const size = useHeadlineSize({text: ns.lines.join('\n'), maxSize: 176});
  // A slow push-in keeps the long hold alive.
  const push = 1 + 0.04 * progress(frame, 0, duration);

  return (
    <SafeArea justify="center">
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', transform: `scale(${push})`}}>
        <Eyebrow size={32} style={{opacity: springAt(frame, 0, SPRINGS.quick)}}>
          {ns.eyebrow}
        </Eyebrow>
        {ns.lines.map((text, i) => (
          <Headline
            key={i}
            text={text}
            maxSize={176}
            size={size}
            motion="slam"
            slamFrom={1.3}
            delay={2 + i * 22}
            stagger={5}
            lineHeight={1.0}
            style={{marginTop: i === 0 ? 40 : 54}}
          />
        ))}
        <div
          style={{
            marginTop: 70,
            width: 760,
            padding: '20px 40px',
            borderRadius: 28,
            background: COLORS.card,
            border: `2px solid ${COLORS.border}`,
            opacity: springAt(frame, SPECS_AT - 4, SPRINGS.smooth),
          }}
        >
          {ns.specs.map(([key, value], i) => {
            const rowAt = SPECS_AT + i * 10;
            const shown = Math.max(0, Math.floor((frame - rowAt) * 2.2));
            const line = springAt(frame, rowAt, SPRINGS.quick);
            return (
              <div
                key={key}
                style={{
                  display: 'flex',
                  alignItems: 'baseline',
                  gap: 18,
                  height: 66,
                  paddingTop: 12,
                  fontFamily: FONTS.mono,
                  fontSize: 34,
                  opacity: line,
                }}
              >
                <span style={{color: COLORS.subtle, whiteSpace: 'pre'}}>{key.slice(0, shown)}</span>
                <span style={{flex: 1, borderBottom: `3px dotted ${COLORS.borderStrong}`, transform: 'translateY(-8px)', opacity: shown >= key.length ? 1 : 0}} />
                <span style={{color: COLORS.accent, fontWeight: 700, whiteSpace: 'pre'}}>
                  {value.slice(0, Math.max(0, shown - key.length))}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </SafeArea>
  );
};
