import React from 'react';
import {C, FONT} from '../brand';
import {COPY} from '../config';
import {L} from '../layout';
import {EASE, SPRING, progress, ramp, springAt} from '../lib/motion';
import {T} from '../beats';
import {Eyebrow} from '../components/Eyebrow';
import {RiseText} from '../components/RiseText';
import {Token} from '../components/Token';

const H = L.hook;

/** Beat 1: "1 credit = 1 script." — on screen and moving from frame 0. */
export const Hook: React.FC<{frame: number}> = ({frame}) => {
  const big: React.CSSProperties = {
    position: 'absolute',
    left: L.left - 10,
    fontFamily: FONT.display,
    fontWeight: 800,
    fontSize: H.size,
    lineHeight: 1,
    letterSpacing: '-0.045em',
    color: C.white,
  };

  // The equals sign: two bars that zip in from opposite sides and lock.
  const top = ramp(frame, T.hookEq, T.hookEq + 12, EASE.out);
  const bottom = ramp(frame, T.hookEq + 3, T.hookEq + 15, EASE.out);

  // The full stop is a credit token, stamped in last.
  const tail = COPY.hook.tail.replace(/\.$/, '');
  // Approach: shrinks from 1.9× while accelerating, lands at T.hookToken,
  // then a short squash that recovers in a few frames.
  const approach = ramp(frame, T.hookToken - 5, T.hookToken, EASE.in);
  const sinceLand = frame - T.hookToken;
  const squash = sinceLand >= 0 ? 0.18 * Math.exp(-sinceLand / 2.4) : 0;
  const tokenScale = 1.9 - 0.9 * approach;

  return (
    <>
      <Eyebrow
        size={30}
        dot={springAt(frame, T.hookEyebrow + 6, SPRING.land)}
        style={{
          position: 'absolute',
          left: L.left,
          top: H.eyebrowY,
          opacity: progress(frame, T.hookEyebrow, T.hookEyebrow + 8),
          transform: `translateX(${(1 - ramp(frame, T.hookEyebrow, T.hookEyebrow + 16)) * -24}px)`,
        }}
      >
        {COPY.brand.eyebrow}
      </Eyebrow>

      <RiseText
        text={COPY.hook.lead}
        frame={frame}
        start={T.hookLead}
        stagger={1.3}
        duration={15}
        style={{...big, top: H.leadY}}
      />

      <div style={{position: 'absolute', left: L.left + 2, top: H.eqY}}>
        <div
          style={{
            width: H.eqBar.w,
            height: H.eqBar.h,
            borderRadius: H.eqBar.h / 2.6,
            background: C.accent,
            transform: `scaleX(${top})`,
            transformOrigin: '0% 50%',
          }}
        />
        <div
          style={{
            width: H.eqBar.w,
            height: H.eqBar.h,
            marginTop: H.eqBar.gap,
            borderRadius: H.eqBar.h / 2.6,
            background: C.accent,
            transform: `scaleX(${bottom})`,
            transformOrigin: '100% 50%',
          }}
        />
      </div>

      <div style={{...big, top: H.tailY, display: 'flex', alignItems: 'flex-end'}}>
        <RiseText text={tail} frame={frame} start={T.hookTail} stagger={1.3} duration={15} />
        <div style={{width: H.size * 0.2, height: H.size * 0.76, position: 'relative', marginLeft: H.size * 0.035}}>
          <Token
            size={H.size * 0.2}
            style={{
              position: 'absolute',
              bottom: H.size * 0.035,
              opacity: progress(frame, T.hookToken - 5, T.hookToken - 3),
              transform: `scale(${tokenScale}) scale(${1 + squash}, ${1 - squash})`,
              transformOrigin: '50% 100%',
            }}
          />
        </div>
      </div>
    </>
  );
};
