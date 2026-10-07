import React from 'react';
import {interpolate, interpolateColors, useCurrentFrame} from 'remotion';
import {Eyebrow} from '../components/Eyebrow';
import {Headline, useHeadlineSize} from '../components/Headline';
import {SafeArea} from '../components/Layout';
import {FREE_WORD, VERSION_B} from '../config';
import {mix, progress, springAt} from '../lib/anim';
import {COLORS, FONTS, SAFE_WIDTH, SPRINGS} from '../theme';
import {Odometer, SpinningDigit} from './Odometer';

const ROW_WIDTH = SAFE_WIDTH - 40;
const ROW_H = 158;
const VALUE_W = 280;
const DIGIT_SIZE = 108;
/** Frames between rows. */
const CADENCE = 46;
/** Extra beat before a FREE row, and how long its counter spins first. */
const FREE_PAUSE = 14;
const FREE_SPIN = 18;
const ODOMETER = {damping: 20, stiffness: 120, mass: 0.9};

/** 2–15 s: what a credit buys, one row at a time; FREE lands hardest. */
export const CreditListB: React.FC = () => {
  const frame = useCurrentFrame();
  const {list} = VERSION_B;

  let t = 8;
  const at = list.rows.map((row) => {
    if (row.credits === 0) t += FREE_PAUSE;
    const start = t;
    t += CADENCE;
    return start;
  });
  const freeIdx = list.rows.findIndex((r) => r.credits === 0);
  const stampAt = freeIdx >= 0 ? at[freeIdx] + FREE_SPIN : -1;
  const captionAt = (freeIdx >= 0 ? stampAt : at[at.length - 1]) + 48;

  const labelSize = useHeadlineSize({
    text: list.rows.map((r) => r.label).join('\n'),
    maxSize: 58,
    width: ROW_WIDTH - VALUE_W - 90,
    weight: 700,
    letterSpacing: '-0.02em',
  });

  // On the FREE hit the other rows step back and the list takes a small punch.
  const dim = stampAt >= 0 ? progress(frame, stampAt, stampAt + 10) : 0;
  const punch = stampAt >= 0 ? 1 + 0.03 * Math.sin(Math.PI * progress(frame, stampAt, stampAt + 9)) : 1;

  return (
    <SafeArea justify="center">
      <Eyebrow size={32} style={{opacity: springAt(frame, 0, SPRINGS.quick)}}>
        {list.eyebrow}
      </Eyebrow>
      <div style={{height: 38}} />
      <div style={{display: 'flex', flexDirection: 'column', gap: 18, width: ROW_WIDTH, transform: `scale(${punch})`}}>
        {list.rows.map((row, i) => (
          <Row
            key={i}
            frame={frame}
            label={row.label}
            credits={row.credits}
            at={at[i]}
            stampAt={i === freeIdx ? stampAt : at[i] + FREE_SPIN}
            labelSize={labelSize}
            dim={row.credits === 0 ? 0 : dim}
          />
        ))}
      </div>
      <div style={{height: 46}} />
      <Headline text={list.caption} maxSize={58} weight={700} letterSpacing="-0.02em" lineHeight={1.15} delay={captionAt} stagger={4} />
    </SafeArea>
  );
};

const Row: React.FC<{
  frame: number;
  label: string;
  credits: number;
  at: number;
  stampAt: number;
  labelSize: number;
  dim: number;
}> = ({frame, label, credits, at, stampAt, labelSize, dim}) => {
  const enter = springAt(frame, at, SPRINGS.snappy);
  const free = credits === 0;
  const hit = free ? springAt(frame, stampAt, SPRINGS.slam) : 0;
  const h = Math.max(0, Math.min(1, hit));

  return (
    <div
      style={{
        position: 'relative',
        height: ROW_H,
        padding: '0 40px',
        borderRadius: 30,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        background: free ? `linear-gradient(180deg, rgba(249,115,22,${0.16 * h}), ${COLORS.card} 75%)` : COLORS.card,
        border: `${2 + 2 * h}px solid ${interpolateColors(h, [0, 1], [COLORS.border, COLORS.accent])}`,
        boxShadow: free ? `0 30px 100px -30px rgba(249,115,22,${0.7 * h})` : 'none',
        opacity: Math.min(1, Math.max(0, enter) * 1.6) * (1 - 0.55 * dim),
        transform: `translateY(${(1 - enter) * 50}px) scale(${mix(enter, 0.86, 1) * (1 + 0.035 * hit)})`,
      }}
    >
      <div
        style={{
          fontFamily: FONTS.display,
          fontWeight: 700,
          fontSize: labelSize,
          letterSpacing: '-0.02em',
          color: COLORS.heading,
          whiteSpace: 'pre',
        }}
      >
        {label}
      </div>
      <div style={{position: 'relative', width: VALUE_W, height: ROW_H, display: 'flex', alignItems: 'center', justifyContent: 'flex-end'}}>
        {free ? <FreeValue frame={frame} at={at} stampAt={stampAt} hit={hit} /> : <CreditValue frame={frame} at={at} credits={credits} />}
      </div>
    </div>
  );
};

const Unit: React.FC<{credits: number}> = ({credits}) => (
  <span
    style={{
      fontFamily: FONTS.mono,
      fontSize: 30,
      fontWeight: 600,
      color: COLORS.body,
      marginLeft: 16,
      marginTop: 30,
    }}
  >
    {credits === 1 ? 'credit' : 'credits'}
  </span>
);

const CreditValue: React.FC<{frame: number; at: number; credits: number}> = ({frame, at, credits}) => (
  <div style={{display: 'flex', alignItems: 'center'}}>
    <Odometer value={credits} t={springAt(frame, at + 2, ODOMETER)} size={DIGIT_SIZE} color={COLORS.accent} />
    <Unit credits={credits} />
  </div>
);

/** The counter spins as if to land on a number, then the FREE stamp hits. */
const FreeValue: React.FC<{frame: number; at: number; stampAt: number; hit: number}> = ({frame, at, stampAt, hit}) => {
  const spinOut = progress(frame, stampAt, stampAt + 4);
  const ring = progress(frame, stampAt, stampAt + 18);
  return (
    <>
      <div style={{display: 'flex', alignItems: 'center', opacity: 1 - spinOut}}>
        <SpinningDigit pos={Math.max(0, frame - at) * 0.85} size={DIGIT_SIZE} color={COLORS.accent} />
      </div>
      {frame >= stampAt && (
        <>
          <div
            style={{
              position: 'absolute',
              right: VALUE_W / 2 - 110,
              top: ROW_H / 2 - 110,
              width: 220,
              height: 220,
              borderRadius: 999,
              border: `6px solid ${COLORS.accent}`,
              opacity: interpolate(ring, [0, 1], [0.9, 0]),
              transform: `scale(${mix(ring, 0.3, 2.6)})`,
            }}
          />
          <div
            style={{
              position: 'absolute',
              right: 0,
              top: '50%',
              padding: '4px 30px 8px',
              borderRadius: 20,
              background: COLORS.accent,
              color: COLORS.bg,
              fontFamily: FONTS.display,
              fontWeight: 900,
              fontSize: 100,
              lineHeight: 1.05,
              letterSpacing: '0.01em',
              whiteSpace: 'pre',
              boxShadow: '0 20px 60px -10px rgba(249,115,22,0.7)',
              opacity: Math.min(1, hit * 4),
              transform: `translateY(-50%) scale(${mix(hit, 3.4, 1)}) rotate(${mix(hit, -18, -4)}deg)`,
              transformOrigin: '60% 50%',
            }}
          >
            {FREE_WORD}
          </div>
        </>
      )}
    </>
  );
};
