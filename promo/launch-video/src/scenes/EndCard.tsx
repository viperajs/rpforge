import React, {useMemo} from 'react';
import {C, FONT} from '../brand';
import {COPY} from '../config';
import {L} from '../layout';
import {Mark} from '../components/Mark';
import {RiseText} from '../components/RiseText';
import {Token} from '../components/Token';
import {ANCHOR} from '../lib/camera';
import {mixColor} from '../lib/color';
import {EASE, SPRING, clamp, lerp, progress, ramp, springAt} from '../lib/motion';
import {measure, useFontsReady} from '../lib/text';
import {T} from '../beats';
import {PACK_GRID, tokenAt} from '../cues';
import {PROMISE_SCREEN, PROMISE_ZOOM} from '../timeline';

const E = L.end;
const CARD = E.card;

/**
 * Beats 4 and 5 share one plane. The promise is set small on the end card —
 * its fine print — and the camera starts 2.7× closer, so it fills the frame
 * as a headline. Pulling back to 1× is what shrinks it into place, while
 * each word slides from the four-line headline into the single line.
 */
type Word = {text: string; token: boolean; line: number};

const wordsOf = (lines: readonly string[]): Word[] =>
  lines.flatMap((sentence, s) =>
    sentence.split(' ').map((w, i, all) => {
      const last = i === all.length - 1;
      return {text: last ? w.replace(/\.$/, '') : w, token: last && w.endsWith('.'), line: s};
    }),
  );

// Headline breaks: each sentence's first word sits alone, the rest of the
// sentence takes the next line ("No / subscription." "Credits / never expire.").
const headlineLines = (words: Word[]) => {
  let line = -1;
  return words.map((w, i) => {
    const first = i === 0 || words[i - 1].line !== w.line;
    const second = !first && (i === 1 || words[i - 2].line !== w.line);
    if (first || second) line++;
    return line;
  });
};

export const EndCard: React.FC<{frame: number}> = ({frame}) => {
  const ready = useFontsReady();
  const words = useMemo(() => wordsOf(COPY.promise), []);

  // --- Promise layout, computed from real glyph widths --------------------
  const layout = useMemo(() => {
    if (!ready) return null;
    const zoom = PROMISE_ZOOM;
    const aSize = PROMISE_SCREEN.size / zoom; // plane px that read as the headline size
    const aFont = (w: number) => `${w} ${aSize}px Outfit`;
    const bSize = E.sublineSize;
    const bFont = `500 ${bSize}px Outfit`;
    const lines = headlineLines(words);

    // Headline (A): left edge on the page margin once seen through the zoom.
    const ax0 = ANCHOR.x + (L.left - ANCHOR.x) / zoom;
    const lineTop = (line: number) =>
      PROMISE_SCREEN.planeV + (PROMISE_SCREEN.tops[line] - PROMISE_SCREEN.sy) / zoom;
    const spaceA = measure(' ', aFont(800)) * 1.1;
    const tokA = aSize * 0.2;
    const a: {x: number; y: number}[] = [];
    let cursor = ax0;
    words.forEach((w, i) => {
      if (i > 0 && lines[i] !== lines[i - 1]) cursor = ax0;
      a.push({x: cursor, y: lineTop(lines[i])});
      cursor += measure(w.text, aFont(800), -0.035) + spaceA + (w.token ? tokA * 1.2 : 0);
    });

    // Fine print (B): one centred line; each full stop between sentences
    // becomes a separator dot, the final one leaves.
    const spaceB = measure(' ', bFont);
    const sepB = bSize * 0.95;
    const widths = words.map((w) => measure(w.text, bFont));
    const gapAfter = (i: number) => (i === words.length - 1 ? 0 : words[i].token ? sepB : spaceB);
    const total = widths.reduce((sum, w, i) => sum + w + gapAfter(i), 0);
    const b: {x: number; y: number}[] = [];
    let bx = ANCHOR.x - total / 2;
    words.forEach((_, i) => {
      b.push({x: bx, y: E.sublineY});
      bx += widths[i] + gapAfter(i);
    });
    return {a, b, aSize, bSize, tokA, lines};
  }, [ready, words]);

  if (!layout) return null;

  // --- Promise words --------------------------------------------------------
  // The reflow runs in an L: every word first slides and shrinks to its
  // column in the fine print while the lines are still apart, then the lines
  // close up. Paths never cross, so no word ever passes through another.
  const mx = ramp(frame, T.pull[0] + 1, T.pull[0] + 17, EASE.move);
  const my = ramp(frame, T.pull[0] + 9, T.pull[0] + 25, EASE.move);
  const promise = words.map((w, i) => {
    const line = layout.lines[i];
    const rise = ramp(frame, T.promise1 + line * 4, T.promise1 + line * 4 + 16, EASE.out);
    const x = lerp(layout.a[i].x, layout.b[i].x, mx);
    const y = lerp(layout.a[i].y, layout.b[i].y, my);
    const size = lerp(layout.aSize, layout.bSize, mx);
    const weight = lerp(800, 500, mx);
    const isLast = i === words.length - 1;
    const revealing = rise < 1;
    return (
      <div
        key={i}
        style={{
          position: 'absolute',
          left: x,
          top: y,
          height: size * 1.25,
          display: 'flex',
          alignItems: 'flex-start',
          overflow: revealing ? 'hidden' : 'visible',
          padding: '0 0.08em',
          margin: '0 -0.08em',
        }}
      >
        <span
          style={{
            display: 'inline-block',
            fontFamily: FONT.display,
            fontWeight: weight,
            fontSize: size,
            lineHeight: 1,
            letterSpacing: `${lerp(-0.035, 0, mx)}em`,
            color: mixColor(C.white, C.body, clamp((my - 0.2) / 0.6)),
            transform: `translateY(${(1 - rise) * 115}%) rotate(${(1 - rise) * 6}deg)`,
            transformOrigin: '0% 100%',
            whiteSpace: 'pre',
          }}
        >
          {w.text}
        </span>
        {w.token && (
          <Token
            size={lerp(layout.tokA, isLast ? 0 : layout.bSize * 0.24, mx)}
            style={{
              alignSelf: 'flex-start',
              marginTop: lerp(layout.aSize * 0.735, layout.bSize * 0.52, mx),
              marginLeft: lerp(layout.aSize * 0.04, isLast ? 0 : layout.bSize * 0.32, mx),
              opacity: (isLast ? 1 - ramp(frame, T.pull[0] + 10, T.pull[0] + 22) : 1) * clamp(rise * 3),
              transform: `scale(${springAt(frame, T.promise1 + line * 4 + 10, SPRING.stamp)})`,
            }}
          />
        )}
      </div>
    );
  });

  // --- End card ---------------------------------------------------------------
  const cardIn = ramp(frame, T.cardIn, T.cardIn + 22, EASE.out);
  const perimeter = 2 * (CARD.w + CARD.h) - (8 - 2 * Math.PI) * CARD.r;
  const priceAt = T.cardIn + 6;
  const grid = {...PACK_GRID, size: 40, gap: 14, x: CARD.x + 56, y: CARD.y + 372};
  const filled = Array.from({length: COPY.pack.credits}, (_, k) => k).filter((k) => frame >= tokenAt(k)).length;
  const logoAt = T.logoIn;
  const part = (delay: number) => ramp(frame, logoAt + delay, logoAt + delay + 16, EASE.out);
  const url = springAt(frame, T.urlIn, SPRING.land);

  return (
    <>
      {/* Logo lockup */}
      <div
        style={{
          position: 'absolute',
          left: 0,
          width: 1080,
          top: E.logoY - E.logoH / 2,
          height: E.logoH,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 28,
        }}
      >
        <Mark
          id="end-mark"
          height={E.logoH}
          anvil={{x: (1 - part(0)) * -260, opacity: clamp(part(0) * 2)}}
          bracket={{y: (1 - part(3)) * -220, opacity: clamp(part(3) * 2)}}
          chevron={{x: (1 - part(6)) * 200, opacity: clamp(part(6) * 2)}}
        />
        <div
          style={{
            display: 'flex',
            fontFamily: FONT.display,
            fontWeight: 700,
            fontSize: E.logoH * 1.02,
            letterSpacing: '-0.03em',
            lineHeight: 1,
          }}
        >
          <RiseText text={COPY.brand.wordmarkLead} frame={frame} start={logoAt + 6} stagger={1.5} style={{color: C.white}} />
          <span style={{width: E.logoH * 0.26}} />
          <RiseText text={COPY.brand.wordmarkTail} frame={frame} start={logoAt + 9} stagger={1.5} style={{color: C.accent}} />
        </div>
      </div>

      {/* Builder pack card: border draws round, fill comes up under it */}
      <div
        style={{
          position: 'absolute',
          left: CARD.x,
          top: CARD.y,
          width: CARD.w,
          height: CARD.h,
          borderRadius: CARD.r,
          background: `linear-gradient(180deg, rgba(249,115,22,0.10) 0%, ${C.card} 52%)`,
          opacity: cardIn,
          transform: `translateY(${(1 - cardIn) * 40}px)`,
        }}
      />
      <svg
        width={CARD.w + 4}
        height={CARD.h + 4}
        style={{position: 'absolute', left: CARD.x - 2, top: CARD.y - 2 + (1 - cardIn) * 40, overflow: 'visible'}}
      >
        <rect
          x={2}
          y={2}
          width={CARD.w}
          height={CARD.h}
          rx={CARD.r}
          fill="none"
          stroke={C.accentLine}
          strokeWidth={2.5}
          strokeDasharray={perimeter}
          strokeDashoffset={perimeter * (1 - ramp(frame, T.cardIn - 4, T.cardIn + 26, EASE.move))}
        />
      </svg>

      <RiseText
        text={COPY.pack.name}
        frame={frame}
        start={T.cardIn + 4}
        stagger={1.2}
        style={{
          position: 'absolute',
          left: CARD.x + 56,
          top: CARD.y + 52,
          fontFamily: FONT.display,
          fontWeight: 700,
          fontSize: 54,
          lineHeight: 1,
          letterSpacing: '-0.02em',
          color: C.accent,
        }}
      />
      <RiseText
        text={COPY.pack.price}
        frame={frame}
        start={priceAt}
        stagger={1.6}
        duration={16}
        style={{
          position: 'absolute',
          left: CARD.x + 58,
          top: CARD.y + 128,
          fontFamily: FONT.display,
          fontWeight: 800,
          fontSize: 196,
          lineHeight: 1,
          letterSpacing: '-0.045em',
          color: C.white,
          fontVariantNumeric: 'tabular-nums',
        }}
      />

      {/* 50 credits, one token each */}
      <div
        style={{
          position: 'absolute',
          left: grid.x,
          top: grid.y,
          display: 'grid',
          gridTemplateColumns: `repeat(${grid.cols}, ${grid.size}px)`,
          gap: grid.gap,
        }}
      >
        {Array.from({length: COPY.pack.credits}, (_, k) => {
          // Later, one slow ripple runs through the credits along the same diagonal.
          const d = Math.floor(k / grid.cols) + (k % grid.cols);
          const ripple = Math.sin(Math.PI * progress(frame, T.tokenWave + d * 1.4, T.tokenWave + d * 1.4 + 12));
          return (
            <Token
              key={k}
              size={grid.size}
              style={{transform: `scale(${springAt(frame, tokenAt(k), SPRING.land) * (1 + 0.1 * ripple)})`}}
            />
          );
        })}
      </div>
      <div
        style={{
          position: 'absolute',
          left: grid.x + grid.cols * grid.size + (grid.cols - 1) * grid.gap + 48,
          top: grid.y + 4,
          fontFamily: FONT.display,
          lineHeight: 1,
          opacity: progress(frame, T.tokensIn, T.tokensIn + 4),
        }}
      >
        <div style={{fontWeight: 800, fontSize: 132, letterSpacing: '-0.04em', color: C.white, fontVariantNumeric: 'tabular-nums'}}>
          {filled}
        </div>
        <div style={{fontWeight: 600, fontSize: 46, color: C.body, marginTop: 14, letterSpacing: '-0.01em'}}>
          {COPY.pack.unit}
        </div>
      </div>

      {promise}

      {/* URL */}
      <div
        style={{
          position: 'absolute',
          left: 0,
          width: 1080,
          top: E.url.y,
          display: 'flex',
          justifyContent: 'center',
          opacity: clamp(url * 2),
          transform: `translateY(${(1 - url) * 50}px)`,
        }}
      >
        <div
          style={{
            height: E.url.h,
            padding: '0 52px 0 58px',
            borderRadius: 28,
            background: C.accent,
            display: 'flex',
            alignItems: 'center',
            gap: 22,
            fontFamily: FONT.display,
            fontWeight: 700,
            fontSize: 58,
            letterSpacing: '-0.02em',
            color: C.white,
          }}
        >
          {COPY.url}
          <svg width={44} height={44} viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round"
            style={{transform: `translateX(${Math.max(0, Math.sin(Math.PI * progress(frame, T.urlIn + 30, T.urlIn + 44))) * 8}px)`}}>
            <path d="M5 12h14M13 6l6 6-6 6" />
          </svg>
        </div>
      </div>
    </>
  );
};

