import React from 'react';
import {useCurrentFrame} from 'remotion';
import {BonusBadge} from '../components/Bonus';
import {Eyebrow} from '../components/Eyebrow';
import {Headline} from '../components/Headline';
import {Icon} from '../components/Icon';
import {SafeArea} from '../components/Layout';
import {CURRENCY, HIGHLIGHT_PACK, LAUNCH_BONUS, ONE_TIME_LABEL, PACKS, VERSION_B} from '../config';
import {mix, progress, springAt} from '../lib/anim';
import {creditsText, euros} from '../lib/text';
import {COLORS, FONTS, SAFE_WIDTH, SPRINGS} from '../theme';

// Narrow enough that the slow push-in never reaches the safe-area edge.
const CARD_W = SAFE_WIDTH - 40;
const PAD = 54;

/** 22–27 s: the Builder pack zooms in, then the launch bonus lands on it. */
export const BuilderCardB: React.FC<{duration: number}> = ({duration}) => {
  const frame = useCurrentFrame();
  const pack = PACKS.find((p) => p.key === HIGHLIGHT_PACK) ?? PACKS[1];
  const zoom = springAt(frame, 0, SPRINGS.snappy);
  const push = 1 + 0.04 * progress(frame, 14, duration);
  const bonus = springAt(frame, 20, SPRINGS.slam);
  const glow = 0.5 + 0.5 * Math.sin(frame / 9);

  return (
    <SafeArea justify="center">
      <div
        style={{
          width: CARD_W,
          padding: PAD,
          borderRadius: 44,
          background: `linear-gradient(180deg, rgba(249,115,22,0.13), ${COLORS.card} 58%)`,
          border: `3px solid ${COLORS.accent}`,
          boxShadow: `0 0 0 2px rgba(249,115,22,0.18), 0 50px 140px -40px rgba(249,115,22,${0.55 + 0.15 * glow})`,
          opacity: Math.min(1, zoom * 2),
          transform: `scale(${mix(zoom, 0.45, 1) * push})`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
        }}
      >
        <Eyebrow size={36} color={COLORS.accent}>
          {pack.name}
        </Eyebrow>
        <Headline
          text={euros(pack.price, CURRENCY)}
          maxSize={250}
          width={CARD_W - 2 * PAD}
          motion="none"
          letterSpacing="-0.045em"
          lineHeight={1.0}
          style={{marginTop: 22}}
        />
        <div style={{marginTop: 10, fontFamily: FONTS.mono, fontSize: 30, fontWeight: 500, color: COLORS.subtle}}>{ONE_TIME_LABEL}</div>

        <div style={{alignSelf: 'stretch', height: 2, background: COLORS.border, margin: '38px 0 34px'}} />

        <div style={{display: 'flex', alignItems: 'center', gap: 22}}>
          <Icon name="credits" size={82} color={COLORS.accent} strokeWidth={2} />
          <span style={{fontFamily: FONTS.display, fontWeight: 800, fontSize: 100, letterSpacing: '-0.03em', color: COLORS.heading, lineHeight: 1}}>
            {creditsText(pack.credits)}
          </span>
        </div>
        <div style={{marginTop: 14, fontFamily: FONTS.body, fontSize: 44, fontWeight: 500, color: COLORS.body}}>
          {VERSION_B.builder.perCredit}
        </div>

        <BonusBadge
          text={LAUNCH_BONUS}
          variant="solid"
          size={38}
          style={{
            alignSelf: 'stretch',
            marginTop: 44,
            opacity: Math.min(1, bonus * 2.5),
            transform: `scale(${mix(bonus, 1.35, 1)})`,
          }}
        />
      </div>
    </SafeArea>
  );
};
