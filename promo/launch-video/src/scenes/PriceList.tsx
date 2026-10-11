import React from 'react';
import {C, FONT} from '../brand';
import {COPY} from '../config';
import {L} from '../layout';
import {Eyebrow} from '../components/Eyebrow';
import {RiseText} from '../components/RiseText';
import {Token} from '../components/Token';
import {EASE, SPRING, clamp, progress, ramp, springAt} from '../lib/motion';
import {T} from '../beats';
import {freeAt, pipAt, rowAt} from '../cues';

const P = L.list;
const ROWS = COPY.pricing.rows;

/** Beat 3: what a credit buys — each cost drawn as that many credit tokens. */
export const PriceList: React.FC<{frame: number}> = ({frame}) => {
  const lineW = P.numRight - L.left;
  return (
    <>
      <Eyebrow
        size={30}
        style={{
          position: 'absolute',
          left: L.left,
          top: P.eyebrowY,
          opacity: progress(frame, T.listTitle, T.listTitle + 8),
          transform: `translateX(${(1 - ramp(frame, T.listTitle, T.listTitle + 16)) * -20}px)`,
        }}
      >
        {COPY.pricing.eyebrow}
      </Eyebrow>
      <RiseText
        text={COPY.pricing.title}
        frame={frame}
        start={T.listTitle + 2}
        by="word"
        stagger={3}
        duration={16}
        style={{
          position: 'absolute',
          left: L.left - 4,
          top: P.titleY,
          fontFamily: FONT.display,
          fontWeight: 700,
          fontSize: P.titleSize,
          lineHeight: 1,
          letterSpacing: '-0.03em',
          color: C.white,
        }}
      />

      {ROWS.map((row, i) => {
        const at = rowAt(i);
        const y = P.rowsY + i * P.rowH;
        const enter = ramp(frame, at, at + 16, EASE.out);
        const free = row.credits === 0;
        // Pips pop one after another; the number counts along with them.
        const shown = Array.from({length: row.credits}, (_, k) => k).filter((k) => frame >= pipAt(i, k)).length;
        const stamp = springAt(frame, freeAt(i), SPRING.stamp);
        return (
          <React.Fragment key={row.label}>
            <div
              style={{
                position: 'absolute',
                left: L.left,
                top: y,
                width: lineW,
                height: 2,
                background: C.border,
                transform: `scaleX(${ramp(frame, at - 4, at + 14, EASE.out)})`,
                transformOrigin: '0% 50%',
              }}
            />
            <div
              style={{
                position: 'absolute',
                left: L.left,
                top: y,
                height: P.rowH,
                display: 'flex',
                alignItems: 'center',
                fontFamily: FONT.display,
                fontWeight: 600,
                fontSize: P.labelSize,
                letterSpacing: '-0.015em',
                color: C.white,
                opacity: clamp(enter * 1.5),
                transform: `translateX(${(1 - enter) * 40}px)`,
              }}
            >
              {row.label}
            </div>
            <div
              style={{
                position: 'absolute',
                right: 1080 - P.pipsRight,
                top: y + P.rowH / 2 - P.pip / 2,
                display: 'flex',
                gap: P.pipGap,
              }}
            >
              {Array.from({length: row.credits}, (_, k) => (
                <Token
                  key={k}
                  size={P.pip}
                  style={{transform: `scale(${springAt(frame, pipAt(i, k), SPRING.land)})`}}
                />
              ))}
            </div>
            <div
              style={{
                position: 'absolute',
                right: 1080 - P.numRight,
                top: y,
                height: P.rowH,
                display: 'flex',
                alignItems: 'center',
                fontFamily: FONT.display,
                fontWeight: 700,
                fontSize: P.numSize,
                letterSpacing: '-0.02em',
                fontVariantNumeric: 'tabular-nums',
                color: free ? C.accent : C.white,
              }}
            >
              {free ? (
                <span style={{display: 'inline-block', transform: `scale(${1.6 - 0.6 * stamp})`, opacity: clamp(stamp * 4), transformOrigin: '100% 55%'}}>
                  {COPY.pricing.free}
                </span>
              ) : (
                <span style={{opacity: shown > 0 ? 1 : 0}}>{Math.max(1, shown)}</span>
              )}
            </div>
          </React.Fragment>
        );
      })}
      {/* closing rule */}
      <div
        style={{
          position: 'absolute',
          left: L.left,
          top: P.rowsY + ROWS.length * P.rowH,
          width: lineW,
          height: 2,
          background: C.border,
          transform: `scaleX(${ramp(frame, rowAt(ROWS.length) - 4, rowAt(ROWS.length) + 14)})`,
          transformOrigin: '0% 50%',
        }}
      />
    </>
  );
};
