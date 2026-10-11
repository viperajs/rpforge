import React from 'react';
import {C, FONT} from '../brand';
import {COPY} from '../config';
import {L} from '../layout';
import {Code} from '../components/Code';
import {Cursor} from '../components/Cursor';
import {Eyebrow} from '../components/Eyebrow';
import {Token} from '../components/Token';
import {BUTTON_LIT, KEY_TIMES, LINE_DUR, LINE_START} from '../cues';
import {mixColor} from '../lib/color';
import {EASE, SPRING, clamp, progress, ramp, springAt, tween} from '../lib/motion';
import {T} from '../beats';

const U = L.ui;
const B = U.button;

const PROMPT = COPY.ui.prompt;
const typedCount = (frame: number) => KEY_TIMES.filter((t) => t <= frame).length;
const CODE = COPY.ui.code;

// The tag sits right of "Generate" in the centred group; the click lands on
// the label so the price is never under the pointer.
const TAG_W = 236;
const LABEL_W = 166; // "Generate" at 40px Outfit 600
const GROUP_X = B.x + (B.w - (LABEL_W + 22 + TAG_W)) / 2;
const TAG_CX = GROUP_X + LABEL_W + 22 + TAG_W / 2;
const CLICK = {x: GROUP_X + LABEL_W * 0.55, y: B.y + B.h * 0.5};

const Chip: React.FC<{label: string; selected: boolean; style?: React.CSSProperties}> = ({label, selected, style}) => (
  <div
    style={{
      height: 62,
      padding: '0 26px',
      borderRadius: 31,
      display: 'flex',
      alignItems: 'center',
      fontFamily: FONT.body,
      fontWeight: 500,
      fontSize: 28,
      color: selected ? C.white : C.body,
      background: selected ? C.accentSoft : C.cardRaised,
      border: `2px solid ${selected ? C.accent : C.borderStrong}`,
      ...style,
    }}
  >
    {label}
  </div>
);

/** Beat 2: the ScriptForge composer. Prompt → price tag → click → file. */
export const Composer: React.FC<{frame: number}> = ({frame}) => {
  const reveal = (at: number, dur = 12) => ({
    opacity: progress(frame, at, at + dur * 0.6),
    transform: `translateY(${(1 - ramp(frame, at, at + dur)) * 26}px)`,
  });

  // Prompt + caret.
  const typed = typedCount(frame);
  const typing = frame >= T.typeStart && frame < T.typeEnd + 2;
  const caretOn = typing || Math.floor((frame - T.typeStart) / 9) % 2 === 0;
  const clicked = frame >= T.click;
  const focus = ramp(frame, T.fly[1] - 6, T.fly[1] + 4, EASE.outSoft) * (1 - ramp(frame, T.click + 2, T.click + 14));

  const caret = (
    <span
      style={{
        display: 'inline-block',
        width: 4,
        height: U.promptSize * 1.12,
        margin: typed > 0 ? '0 0 0 3px' : '0 6px 0 0',
        verticalAlign: '-0.2em',
        background: C.accent,
        opacity: !clicked && caretOn && frame >= T.uiReveal + 16 ? 1 : 0,
      }}
    />
  );

  // Button: neutral until there is something to send, then it lights up
  // and the price lands on it.
  const lit = ramp(frame, BUTTON_LIT, BUTTON_LIT + 6, EASE.outSoft);
  const tag = springAt(frame, T.priceTag, SPRING.land);
  const press = clamp(1 - Math.abs(frame - (T.click + 1.5)) / 3.5);
  const hover = ramp(frame, T.click - 7, T.click - 2);
  // "Generating…" from the click until the file is done, then back to idle.
  const generating = ramp(frame, T.click + 2, T.click + 9) * (1 - ramp(frame, T.genEnd, T.genEnd + 8));
  const pressed = Math.max(hover, clicked ? 1 - ramp(frame, T.genEnd, T.genEnd + 8) : 0);
  const buttonColor = mixColor(mixColor('#1f1f24', C.accent, lit), C.accentPressed, pressed);

  // Cursor: in from the lower left on a soft arc, settles on the label.
  const cx = tween(frame, T.cursorIn, T.click - 3, 250, CLICK.x, EASE.glide) +
    Math.sin(Math.PI * progress(frame, T.cursorIn, T.click - 3)) * 60;
  const cy = tween(frame, T.cursorIn, T.click - 3, 1620, CLICK.y, EASE.glide);
  const cursorOpacity = progress(frame, T.cursorIn, T.cursorIn + 5) * (1 - progress(frame, T.click + 16, T.click + 24));
  const ring = progress(frame, T.click, T.click + 13);

  // Callout under the card: a leader line drops from the tag, then the label.
  const leader = ramp(frame, T.callout, T.callout + 9, EASE.outSoft);
  const calloutOut = progress(frame, T.click + 4, T.click + 12);

  // File card.
  const fileIn = springAt(frame, T.genStart - 2, SPRING.settle);
  const gen = progress(frame, T.genStart + 4, T.genEnd);
  const done = frame >= T.genEnd;
  const doneP = ramp(frame, T.genEnd - 1, T.genEnd + 7, EASE.out);
  // Characters shown per line; -1 = the line hasn't started (not even its number).
  const chars = CODE.map((line, i) =>
    frame < LINE_START[i] ? -1 : Math.floor(progress(frame, LINE_START[i], LINE_START[i] + LINE_DUR) * line.length),
  );
  const currentLine = Math.max(0, LINE_START.filter((t) => t <= frame).length - 1);
  const fileH = 104 + 6 + 30 + CODE.length * U.codeLine + 34;

  return (
    <>
      <Eyebrow size={30} style={{position: 'absolute', left: L.left, top: U.eyebrowY, ...reveal(T.uiReveal + 2)}}>
        {COPY.ui.eyebrow}
      </Eyebrow>

      {/* Composer card — its border warms to orange while it has focus, as in the app */}
      <div
        style={{
          position: 'absolute',
          left: U.card.x,
          top: U.card.y,
          width: U.card.w,
          height: U.card.h,
          borderRadius: U.card.r,
          background: C.card,
          border: `2px solid ${C.border}`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: U.card.x,
          top: U.card.y,
          width: U.card.w,
          height: U.card.h,
          borderRadius: U.card.r,
          border: `2px solid ${C.accentLine}`,
          opacity: focus,
        }}
      />

      {/* Framework row */}
      <div style={{position: 'absolute', left: B.x, top: U.chipsY, display: 'flex', alignItems: 'center', gap: 14}}>
        <span
          style={{
            fontFamily: FONT.mono,
            fontSize: 22,
            letterSpacing: '0.12em',
            color: C.subtle,
            marginRight: 10,
            ...reveal(T.uiReveal + 6),
          }}
        >
          FRAMEWORK
        </span>
        {COPY.ui.frameworks.map((fw, i) => (
          <Chip key={fw} label={fw} selected={fw === COPY.ui.selectedFramework} style={reveal(T.uiReveal + 8 + i * 3)} />
        ))}
      </div>

      {/* Prompt */}
      <div
        style={{
          position: 'absolute',
          left: B.x,
          top: U.promptY,
          width: B.w,
          fontFamily: FONT.body,
          fontSize: U.promptSize,
          lineHeight: `${U.promptLine}px`,
          fontWeight: 400,
          letterSpacing: '-0.01em',
          color: typed > 0 ? C.white : C.subtle,
          ...reveal(T.uiReveal + 12),
        }}
      >
        {typed === 0 && caret}
        {typed > 0 ? PROMPT.slice(0, typed) : COPY.ui.placeholder}
        {typed > 0 && caret}
      </div>

      {/* Generate button with the price tag */}
      <div style={{position: 'absolute', left: B.x, top: B.y, width: B.w, height: B.h, ...reveal(T.uiReveal + 14)}}>
        <div
          style={{
            position: 'absolute',
            inset: 0,
            borderRadius: B.r,
            background: buttonColor,
            boxShadow: `inset 0 0 0 2px rgba(255,255,255,${0.06 * (1 - lit)})`,
            transform: `scale(${1 - 0.025 * press})`,
            fontFamily: FONT.display,
            fontWeight: 600,
            fontSize: 40,
            color: mixColor(C.subtle, C.white, lit),
          }}
        >
          <div
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 22 * tag,
              opacity: 1 - generating,
            }}
          >
            <span>{COPY.ui.button}</span>
            <div style={{width: TAG_W * tag, height: 62, position: 'relative'}}>
              <div
                style={{
                  position: 'absolute',
                  left: 0,
                  top: 0,
                  height: 62,
                  width: TAG_W,
                  borderRadius: 18,
                  background: C.white,
                  color: C.accent,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 14,
                  fontSize: 34,
                  fontWeight: 700,
                  transform: `scale(${0.6 + 0.4 * tag})`,
                  transformOrigin: '0% 50%',
                  opacity: clamp(tag * 3),
                }}
              >
                <Token size={24} />
                {COPY.ui.price}
              </div>
            </div>
          </div>
          <div
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              opacity: generating,
            }}
          >
            {COPY.ui.generating}
            <span style={{display: 'inline-block', width: 40, textAlign: 'left'}}>
              {'.'.repeat(1 + (Math.floor(Math.max(0, frame - T.click) / 5) % 3))}
            </span>
          </div>
        </div>
      </div>

      {/* Callout: a leader line drops from the tag, then the label */}
      <div
        style={{
          position: 'absolute',
          left: TAG_CX - 1,
          top: B.y + B.h + 10,
          width: 2,
          height: (U.calloutY - (B.y + B.h) - 18) * leader,
          background: C.accentLine,
          opacity: 1 - calloutOut,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: TAG_CX - 400,
          width: 800,
          top: U.calloutY,
          display: 'flex',
          justifyContent: 'center',
          opacity: (1 - calloutOut) * progress(frame, T.callout + 5, T.callout + 11),
          transform: `translateY(${(1 - ramp(frame, T.callout + 5, T.callout + 16)) * 12}px)`,
        }}
      >
        <Eyebrow size={26} color={C.white}>
          {COPY.ui.callout}
        </Eyebrow>
      </div>

      {/* Click ring + cursor */}
      {ring > 0 && ring < 1 && (
        <div
          style={{
            position: 'absolute',
            left: CLICK.x - 70 * ring + 4,
            top: CLICK.y - 70 * ring + 4,
            width: 140 * ring,
            height: 140 * ring,
            borderRadius: '50%',
            border: `3px solid rgba(255,255,255,${0.7 * (1 - ring)})`,
          }}
        />
      )}
      <Cursor x={cx} y={cy} press={press} opacity={cursorOpacity} />

      {/* Generated file */}
      <div
        style={{
          position: 'absolute',
          left: U.file.x,
          top: U.file.y,
          width: U.file.w,
          height: fileH,
          borderRadius: U.file.r,
          background: C.card,
          border: `2px solid ${C.border}`,
          overflow: 'hidden',
          opacity: clamp(fileIn * 1.6),
          transform: `translateY(${(1 - fileIn) * 90}px)`,
        }}
      >
        <div
          style={{
            height: 104,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '0 36px',
            borderBottom: `2px solid ${C.border}`,
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 14,
              padding: '12px 20px',
              borderRadius: 14,
              background: '#1c1c21',
              fontFamily: FONT.mono,
              fontSize: 28,
              color: C.peach,
            }}
          >
            <FileGlyph />
            {COPY.ui.fileName}
          </div>
          <div style={{position: 'relative', height: 30, width: 260}}>
            <Eyebrow
              size={24}
              color={C.body}
              dot={0.75 + 0.25 * Math.cos(frame / 2.6)}
              style={{
                position: 'absolute',
                right: 0,
                top: 3,
                opacity: 1 - doneP,
                transform: `translateY(${-14 * doneP}px)`,
              }}
            >
              {COPY.ui.generating}
            </Eyebrow>
            <div
              style={{
                position: 'absolute',
                right: 0,
                top: 0,
                display: 'flex',
                alignItems: 'center',
                gap: 12,
                fontFamily: FONT.mono,
                fontSize: 24,
                letterSpacing: '0.12em',
                textTransform: 'uppercase',
                color: C.white,
                opacity: doneP,
                transform: `translateY(${14 * (1 - doneP)}px)`,
              }}
            >
              <Check />
              {COPY.ui.done}
            </div>
          </div>
        </div>
        {/* progress hairline */}
        <div style={{height: 6, background: C.border}}>
          <div style={{height: 6, width: `${gen * 100}%`, background: C.accent, opacity: done ? 1 - progress(frame, T.genEnd, T.genEnd + 10) : 1}} />
        </div>
        <div style={{padding: '30px 30px 0 4px'}}>
          <Code
            lines={CODE}
            chars={chars}
            size={U.codeSize}
            lineHeight={U.codeLine}
            caretLine={frame >= T.genStart ? currentLine : null}
            caretOn
            caretOpacity={1 - doneP}
          />
        </div>
      </div>
    </>
  );
};

const FileGlyph = () => (
  <svg width={22} height={26} viewBox="0 0 22 26" fill="none" stroke={C.body} strokeWidth={2}>
    <path d="M3 1.5h10l6.5 6.5v16.5H3z" strokeLinejoin="round" />
    <path d="M13 1.5V8h6.5" strokeLinejoin="round" />
  </svg>
);

const Check = () => (
  <svg width={30} height={30} viewBox="0 0 30 30">
    <rect width={30} height={30} rx={9} fill={C.accent} />
    <path d="M8.5 15.5l4.2 4.2 8.8-9.2" fill="none" stroke="#fff" strokeWidth={3.2} strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

