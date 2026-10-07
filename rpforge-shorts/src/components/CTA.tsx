import React, {useMemo} from 'react';
import {Img, staticFile, useCurrentFrame} from 'remotion';
import {BRAND_NAME, CTA_COPY, CTA_URL} from '../config';
import {mix, springAt} from '../lib/anim';
import {fitLines} from '../lib/text';
import {COLORS, FONTS, SAFE_WIDTH, SPRINGS} from '../theme';
import {Eyebrow} from './Eyebrow';
import {SafeArea} from './Layout';

/** The last screen of both versions: logo, URL and the version's promo code. */
export const CTA: React.FC<{code: string}> = ({code}) => {
  const frame = useCurrentFrame();

  const logo = springAt(frame, 0, SPRINGS.snappy);
  const eyebrow = springAt(frame, 5, SPRINGS.smooth);
  const url = springAt(frame, 7, SPRINGS.snappy);
  const underline = springAt(frame, 14, SPRINGS.smooth);
  const label = springAt(frame, 18, SPRINGS.smooth);
  const chip = springAt(frame, 20, SPRINGS.slam);
  const glow = 0.5 + 0.5 * Math.sin(Math.max(0, frame - 30) / 7);

  const urlSize = useMemo(
    () => fitLines({text: CTA_URL, width: SAFE_WIDTH, maxSize: 172, fontFamily: FONTS.display, fontWeight: 800, letterSpacing: '-0.04em'}),
    [],
  );
  const codeSize = useMemo(
    () => fitLines({text: code, width: SAFE_WIDTH - 130, maxSize: 84, fontFamily: FONTS.mono, fontWeight: 700, letterSpacing: '0.04em'}),
    [code],
  );

  return (
    <SafeArea justify="center" gap={0}>
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 26,
          opacity: logo,
          transform: `scale(${mix(logo, 0.85, 1)})`,
        }}
      >
        <Img src={staticFile('brand/mark.png')} style={{height: 92}} />
        <div
          style={{
            fontFamily: FONTS.display,
            fontWeight: 800,
            fontSize: 72,
            letterSpacing: '-0.03em',
            color: COLORS.heading,
          }}
        >
          {BRAND_NAME}
        </div>
      </div>

      <div style={{height: 150}} />

      <Eyebrow size={32} style={{opacity: eyebrow, transform: `translateY(${(1 - eyebrow) * 16}px)`}}>
        {CTA_COPY.eyebrow}
      </Eyebrow>

      <div
        style={{
          display: 'inline-flex',
          flexDirection: 'column',
          alignItems: 'stretch',
          marginTop: 18,
          opacity: Math.min(1, url * 1.4),
          transform: `translateY(${(1 - url) * 60}px)`,
        }}
      >
        <div
          style={{
            fontFamily: FONTS.display,
            fontWeight: 800,
            fontSize: urlSize,
            lineHeight: 1.08,
            letterSpacing: '-0.04em',
            color: COLORS.heading,
            whiteSpace: 'pre',
          }}
        >
          {CTA_URL}
        </div>
        <div
          style={{
            height: 10,
            borderRadius: 5,
            background: COLORS.accent,
            transform: `scaleX(${underline})`,
            transformOrigin: '0% 50%',
          }}
        />
      </div>

      <div style={{height: 130}} />

      <div
        style={{
          fontFamily: FONTS.mono,
          fontSize: 32,
          fontWeight: 600,
          letterSpacing: '0.14em',
          textTransform: 'uppercase',
          color: COLORS.body,
          opacity: label,
          marginBottom: 26,
        }}
      >
        {CTA_COPY.codeLabel}
      </div>
      <div
        style={{
          fontFamily: FONTS.mono,
          fontWeight: 700,
          fontSize: codeSize,
          letterSpacing: '0.04em',
          color: COLORS.accent,
          padding: `${codeSize * 0.32}px ${codeSize * 0.62}px`,
          borderRadius: 28,
          border: `5px dashed ${COLORS.accent}`,
          background: COLORS.accentSoft,
          whiteSpace: 'pre',
          opacity: Math.min(1, chip * 2.5),
          transform: `scale(${mix(chip, 1.45, 1)}) rotate(${mix(chip, -6, 0)}deg)`,
          boxShadow: `0 0 ${50 + 30 * glow}px rgba(249,115,22,${0.18 + 0.12 * glow})`,
        }}
      >
        {code}
      </div>
    </SafeArea>
  );
};
