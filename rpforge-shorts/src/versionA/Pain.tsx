import React from 'react';
import {AbsoluteFill, Sequence, interpolate, interpolateColors, useCurrentFrame} from 'remotion';
import {Eyebrow} from '../components/Eyebrow';
import {Headline, useHeadlineSize} from '../components/Headline';
import {Icon} from '../components/Icon';
import {SafeArea, Scene} from '../components/Layout';
import {VERSION_A} from '../config';
import {mix, progress, springAt} from '../lib/anim';
import {plain} from '../lib/text';
import {COLORS, FONTS, SAFE_WIDTH, SPRINGS} from '../theme';

/** Frames per pain beat, then the recap that crosses all of them out. */
export const PAIN_BEAT = 52;

type Item = (typeof VERSION_A.pain.items)[number];

/** 3–10 s: quick cuts through the pains, then all three get struck out. */
export const PainA: React.FC<{duration: number}> = ({duration}) => {
  const items = VERSION_A.pain.items;
  const recapFrom = PAIN_BEAT * items.length;
  return (
    <AbsoluteFill>
      {items.map((item, i) => (
        <Sequence key={i} from={i * PAIN_BEAT} durationInFrames={PAIN_BEAT} layout="none">
          <PainBeat item={item} index={i} count={items.length} />
        </Sequence>
      ))}
      <Sequence from={recapFrom} durationInFrames={duration - recapFrom} layout="none">
        <Scene duration={duration - recapFrom} exit={9}>
          <Recap />
        </Scene>
      </Sequence>
    </AbsoluteFill>
  );
};

const PainBeat: React.FC<{item: Item; index: number; count: number}> = ({item, index, count}) => {
  const frame = useCurrentFrame();
  const label = springAt(frame, 0, SPRINGS.quick);
  const visual = springAt(frame, 7, SPRINGS.snappy);
  return (
    <AbsoluteFill>
      <SafeArea justify="center">
        <div style={{display: 'flex', alignItems: 'center', gap: 28, opacity: label}}>
          <Eyebrow size={32}>{VERSION_A.pain.eyebrow}</Eyebrow>
          <span style={{fontFamily: FONTS.mono, fontSize: 32, fontWeight: 600, color: COLORS.faint}}>
            {String(index + 1).padStart(2, '0')}/{String(count).padStart(2, '0')}
          </span>
        </div>
        <div style={{height: 44}} />
        <Headline text={item.text} maxSize={196} delay={0} stagger={3} lineHeight={0.98} />
        <div style={{height: 76}} />
        <div
          style={{
            height: 330,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            opacity: Math.min(1, visual * 1.3),
            transform: `translateY(${(1 - visual) * 50}px) scale(${mix(visual, 0.94, 1)})`,
          }}
        >
          {item.visual === 'clock' && <Clock />}
          {item.visual === 'error' && <ConsoleError lines={item.detail} />}
          {item.visual === 'renewals' && <Renewals rows={item.detail} />}
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

/** Hours flying by: the minute hand does a lap every half second. */
const Clock: React.FC = () => {
  const frame = useCurrentFrame();
  const minute = frame * 24;
  const hour = 300 + minute / 12;
  const R = 150;
  const hand = (angle: number, length: number, width: number, color: string) => (
    <line
      x1={0}
      y1={0}
      x2={length * Math.sin((angle * Math.PI) / 180)}
      y2={-length * Math.cos((angle * Math.PI) / 180)}
      stroke={color}
      strokeWidth={width}
      strokeLinecap="round"
    />
  );
  return (
    <svg width={2 * R + 20} height={2 * R + 20} viewBox={`${-R - 10} ${-R - 10} ${2 * R + 20} ${2 * R + 20}`}>
      <circle r={R} fill={COLORS.card} stroke={COLORS.border} strokeWidth={8} />
      {Array.from({length: 12}, (_, i) => {
        const a = (i * 30 * Math.PI) / 180;
        const inner = i % 3 === 0 ? R - 40 : R - 28;
        return (
          <line
            key={i}
            x1={inner * Math.sin(a)}
            y1={-inner * Math.cos(a)}
            x2={(R - 16) * Math.sin(a)}
            y2={-(R - 16) * Math.cos(a)}
            stroke={i % 3 === 0 ? COLORS.body : COLORS.borderStrong}
            strokeWidth={i % 3 === 0 ? 7 : 5}
            strokeLinecap="round"
          />
        );
      })}
      {hand(hour, 68, 13, COLORS.heading)}
      {hand(minute, 108, 8, COLORS.accent)}
      <circle r={13} fill={COLORS.accent} />
    </svg>
  );
};

/** A FiveM server console error, line by line. */
const ConsoleError: React.FC<{lines: string[]}> = ({lines}) => {
  const frame = useCurrentFrame();
  const colors = [COLORS.error, COLORS.body, COLORS.heading, COLORS.body];
  return (
    <div
      style={{
        width: SAFE_WIDTH,
        padding: '30px 38px',
        borderRadius: 30,
        background: COLORS.card,
        border: '2px solid rgba(248,113,113,0.38)',
        boxShadow: '0 30px 80px -40px rgba(239,68,68,0.55)',
        fontFamily: FONTS.mono,
        fontSize: 34,
        lineHeight: 1.5,
      }}
    >
      <div style={{display: 'flex', alignItems: 'center', gap: 14, marginBottom: 14, color: COLORS.error}}>
        <Icon name="warning" size={36} color={COLORS.error} strokeWidth={2.2} />
        <span style={{fontSize: 26, fontWeight: 700, letterSpacing: '0.12em'}}>SERVER CONSOLE</span>
      </div>
      {lines.map((l, i) => {
        const a = progress(frame, 9 + i * 4, 12 + i * 4);
        return (
          <div key={i} style={{color: colors[i % colors.length], opacity: a, whiteSpace: 'pre', fontWeight: i === 0 ? 700 : 500}}>
            {l}
          </div>
        );
      })}
    </div>
  );
};

/** A billing history that keeps renewing. */
const Renewals: React.FC<{rows: string[]}> = ({rows}) => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{
        width: SAFE_WIDTH,
        padding: '18px 38px',
        borderRadius: 30,
        background: COLORS.card,
        border: `2px solid ${COLORS.border}`,
      }}
    >
      {rows.map((row, i) => {
        const t = springAt(frame, 9 + i * 6, SPRINGS.snappy);
        const [head, ...rest] = row.split('·');
        const spin = interpolate(t, [0, 1], [-200, 0]);
        return (
          <div
            key={i}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 26,
              padding: '22px 0',
              borderTop: i === 0 ? 'none' : `2px solid ${COLORS.border}`,
              opacity: Math.min(1, t * 1.4),
              transform: `translateX(${(1 - t) * 40}px)`,
            }}
          >
            <Icon name="history" size={44} color={COLORS.accent} strokeWidth={2.1} style={{transform: `rotate(${spin}deg)`}} />
            <span style={{fontFamily: FONTS.mono, fontSize: 34, fontWeight: 700, color: COLORS.heading, width: 90}}>
              {head.trim()}
            </span>
            <span style={{fontFamily: FONTS.body, fontSize: 36, fontWeight: 500, color: COLORS.body}}>
              {rest.join('·').trim()}
            </span>
          </div>
        );
      })}
    </div>
  );
};

/** The three pains on one screen, crossed out one by one. */
const Recap: React.FC = () => {
  const frame = useCurrentFrame();
  const texts = VERSION_A.pain.items.map((it) => plain(it.text).replace(/\n/g, ' '));
  const size = useHeadlineSize({text: texts.join('\n'), maxSize: 104});
  return (
    <SafeArea justify="center" gap={40}>
      {texts.map((t, i) => {
        const enter = springAt(frame, i * 3, SPRINGS.snappy);
        const strike = springAt(frame, 13 + i * 7, SPRINGS.quick);
        return (
          <div
            key={i}
            style={{
              position: 'relative',
              opacity: Math.min(1, enter * 1.4),
              transform: `translateY(${(1 - enter) * 40}px)`,
            }}
          >
            <div
              style={{
                fontFamily: FONTS.display,
                fontWeight: 800,
                fontSize: size,
                lineHeight: 1.1,
                letterSpacing: '-0.035em',
                whiteSpace: 'pre',
                color: interpolateColors(strike, [0, 1], [COLORS.heading, COLORS.faint]),
              }}
            >
              {t}
            </div>
            <div
              style={{
                position: 'absolute',
                left: -16,
                right: -16,
                top: '54%',
                height: Math.max(8, size * 0.09),
                marginTop: -Math.max(4, size * 0.045),
                borderRadius: 99,
                background: COLORS.accent,
                transform: `scaleX(${strike})`,
                transformOrigin: '0% 50%',
              }}
            />
          </div>
        );
      })}
    </SafeArea>
  );
};
