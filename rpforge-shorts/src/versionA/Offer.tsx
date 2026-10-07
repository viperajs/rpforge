import React from 'react';
import {interpolateColors, useCurrentFrame} from 'remotion';
import {BonusBadge} from '../components/Bonus';
import {Eyebrow} from '../components/Eyebrow';
import {Headline} from '../components/Headline';
import {SafeArea} from '../components/Layout';
import {CURRENCY, HIGHLIGHT_PACK, LAUNCH_BONUS, ONE_TIME_LABEL, PACKS, VERSION_A} from '../config';
import {mix, springAt} from '../lib/anim';
import {creditsText, euros} from '../lib/text';
import {COLORS, FONTS, SAFE_WIDTH, SPRINGS} from '../theme';

// Narrower than the safe area so the highlighted row, scaled up, stays inside.
const ROW_WIDTH = SAFE_WIDTH - 40;

/** 20–27 s: the three packs, Builder set apart, plus the launch bonus. */
export const OfferA: React.FC = () => {
  const frame = useCurrentFrame();
  const {offer} = VERSION_A;
  const sub = springAt(frame, 8, SPRINGS.smooth);
  const highlightAt = 40;
  const bonus = springAt(frame, 56, SPRINGS.slam);

  return (
    <SafeArea justify="center">
      <Eyebrow size={32} style={{opacity: springAt(frame, 0, SPRINGS.quick)}}>
        {offer.eyebrow}
      </Eyebrow>
      <div style={{height: 26}} />
      <Headline text={offer.headline} maxSize={118} delay={2} />
      <div
        style={{
          marginTop: 22,
          fontFamily: FONTS.body,
          fontSize: 40,
          fontWeight: 500,
          color: COLORS.body,
          opacity: sub,
          transform: `translateY(${(1 - sub) * 20}px)`,
          whiteSpace: 'pre',
        }}
      >
        {offer.sub}
      </div>

      <div style={{height: 56}} />
      <div style={{display: 'flex', flexDirection: 'column', gap: 24, width: ROW_WIDTH}}>
        {PACKS.map((pack, i) => (
          <PackRow
            key={pack.key}
            name={pack.name}
            price={euros(pack.price, CURRENCY)}
            credits={creditsText(pack.credits)}
            enter={springAt(frame, 14 + i * 6, SPRINGS.snappy)}
            highlight={pack.key === HIGHLIGHT_PACK ? springAt(frame, highlightAt, SPRINGS.snappy) : 0}
            breathe={0.5 + 0.5 * Math.sin(Math.max(0, frame - highlightAt) / 10)}
          />
        ))}
      </div>

      <div style={{height: 44}} />
      <BonusBadge
        text={LAUNCH_BONUS}
        variant="soft"
        size={38}
        style={{
          width: ROW_WIDTH,
          opacity: Math.min(1, bonus * 2),
          transform: `scale(${mix(bonus, 0.8, 1)})`,
        }}
      />
    </SafeArea>
  );
};

const PackRow: React.FC<{
  name: string;
  price: string;
  credits: string;
  enter: number;
  /** 0 → 1 as the row becomes the highlighted pack. */
  highlight: number;
  breathe: number;
}> = ({name, price, credits, enter, highlight, breathe}) => {
  const h = Math.max(0, Math.min(1, highlight));
  return (
    <div
      style={{
        position: 'relative',
        height: 192,
        padding: '0 46px',
        borderRadius: 32,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        background: `linear-gradient(180deg, rgba(249,115,22,${0.13 * h}), ${COLORS.card} 70%)`,
        border: `${2 + h}px solid ${interpolateColors(h, [0, 1], [COLORS.border, COLORS.accent])}`,
        boxShadow: `0 30px 90px -30px rgba(249,115,22,${(0.4 + 0.25 * breathe) * h})`,
        opacity: Math.min(1, enter * 1.4),
        transform: `translateY(${(1 - enter) * 90}px) scale(${1 + 0.045 * highlight})`,
      }}
    >
      <div>
        <div
          style={{
            fontFamily: FONTS.display,
            fontWeight: 700,
            fontSize: 52,
            letterSpacing: '-0.02em',
            color: interpolateColors(h, [0, 1], [COLORS.heading, COLORS.accent]),
          }}
        >
          {name}
        </div>
        <div style={{marginTop: 4, fontFamily: FONTS.body, fontSize: 36, fontWeight: 500, color: COLORS.body}}>{credits}</div>
      </div>
      <div style={{textAlign: 'right'}}>
        <div
          style={{
            fontFamily: FONTS.display,
            fontWeight: 800,
            fontSize: 92,
            lineHeight: 1,
            letterSpacing: '-0.035em',
            color: COLORS.heading,
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          {price}
        </div>
        <div style={{marginTop: 8, fontFamily: FONTS.mono, fontSize: 24, fontWeight: 500, color: COLORS.subtle}}>{ONE_TIME_LABEL}</div>
      </div>
    </div>
  );
};
