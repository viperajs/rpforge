import React, {useMemo} from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {fitText} from '@remotion/layout-utils';
import {StreamedCode} from '../components/Code';
import {Eyebrow} from '../components/Eyebrow';
import {Headline, useHeadlineSize} from '../components/Headline';
import {Cursor, Icon} from '../components/Icon';
import {SafeArea} from '../components/Layout';
import {SAMPLE_SERVER_LUA, SCRIPT_TIERS, VERSION_A} from '../config';
import {mix, progress, springAt} from '../lib/anim';
import {creditsText} from '../lib/text';
import {COLORS, FONTS, SAFE_WIDTH, SPRINGS} from '../theme';

// Layout inside the safe area (px from its top-left corner).
const CAPTION_TOP = 70;
const COMPOSER_TOP = 380;
const CARD_PAD = 34;
const COMPOSER_H = 528;
const BUTTON_W = 380;
const BUTTON_H = 78;
const BUTTON_TOP = 414; // inside the composer
const BUTTON_CENTER = {x: SAFE_WIDTH - CARD_PAD - 2 - BUTTON_W / 2, y: COMPOSER_TOP + BUTTON_TOP + BUTTON_H / 2};
const TAG_TOP = COMPOSER_TOP + COMPOSER_H + 34;
const BUBBLE_TOP = 336;
const FILES_TOP = 520;
const FILES_H = 700;

const standard = SCRIPT_TIERS[0];

/** 10–20 s: describe a script → the price shows before the click → files. */
export const FixA: React.FC = () => {
  const frame = useCurrentFrame();
  const fix = VERSION_A.fix;

  // Timeline. Typing speeds up for a longer prompt so it always ends by ~3 s.
  const typeStart = 14;
  const cps = Math.max(1.1, fix.prompt.length / 76);
  const typeEnd = typeStart + Math.ceil(fix.prompt.length / cps);
  const priceAt = typeEnd + 6;
  const cursorIn = priceAt + 22;
  const click = priceAt + 58;
  const collapse = click + 6;
  const resultAt = click + 8;
  const bubbleAt = click + 13;
  const statusAt = click + 20;
  const cardAt = click + 46;
  const codeAt = cardAt + 14;

  const steps = [0, priceAt, resultAt];
  const captionSize = useHeadlineSize({text: fix.steps.join('\n'), maxSize: 112});

  const typed = Math.max(0, Math.floor((frame - typeStart) * cps));
  const collapsed = springAt(frame, collapse, SPRINGS.quick);

  return (
    <AbsoluteFill>
      <SafeArea justify="flex-start">
        <div style={{position: 'relative', width: SAFE_WIDTH, height: '100%'}}>
          <div style={{position: 'absolute', top: 0, width: '100%', display: 'flex', justifyContent: 'center', opacity: springAt(frame, 0, SPRINGS.quick)}}>
            <Eyebrow size={32}>{fix.eyebrow}</Eyebrow>
          </div>

          {fix.steps.map((text, i) => {
            const start = steps[i];
            const end = steps[i + 1];
            if (frame < start - 1 || (end !== undefined && frame > end + 10)) return null;
            // The old caption is gone before the new one rises in.
            const out = end === undefined ? 0 : progress(frame, end, end + 5);
            return (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  top: CAPTION_TOP,
                  width: '100%',
                  opacity: 1 - out,
                  transform: `translateY(${-36 * out}px)`,
                }}
              >
                <Headline text={text} maxSize={112} size={captionSize} delay={start + (i === 0 ? 2 : 4)} stagger={3} />
              </div>
            );
          })}

          {frame < collapse + 14 && (
            <div
              style={{
                position: 'absolute',
                top: 0,
                left: 0,
                width: '100%',
                height: '100%',
                opacity: 1 - collapsed,
                transform: `translateY(${-70 * collapsed}px) scale(${1 - 0.03 * collapsed})`,
              }}
            >
              <Composer frame={frame} typed={typed} typing={frame >= typeStart && frame <= typeEnd + 4} click={click} />
              <PriceTag frame={frame} at={priceAt} />
              <PointerAndClick frame={frame} from={cursorIn} click={click} />
            </div>
          )}

          {frame >= bubbleAt && <UserBubble frame={frame} at={bubbleAt} text={fix.prompt} />}
          {frame >= statusAt && frame < cardAt + 6 && <Status frame={frame} at={statusAt} until={cardAt} />}
          {frame >= cardAt && <FilesCard frame={frame} at={cardAt} codeAt={codeAt} />}
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};

const Composer: React.FC<{frame: number; typed: number; typing: boolean; click: number}> = ({frame, typed, typing, click}) => {
  const fix = VERSION_A.fix;
  const enter = springAt(frame, 2, SPRINGS.smooth);
  const text = fix.prompt.slice(0, typed);
  const caretOn = typing || Math.floor(frame / 9) % 2 === 0;
  const sendLabel = `${fix.sendLabel} · ${creditsText(standard.credits)}`;
  const labelSize = useMemo(
    () => Math.min(34, fitText({text: sendLabel, withinWidth: BUTTON_W - 60, fontFamily: FONTS.display, fontWeight: 700}).fontSize),
    [sendLabel],
  );
  const press = frame >= click && frame < click + 10 ? interpolate(frame, [click, click + 3, click + 10], [1, 0.94, 1]) : 1;
  const enabled = text.length >= 3;

  return (
    <div
      style={{
        position: 'absolute',
        top: COMPOSER_TOP,
        left: 0,
        width: SAFE_WIDTH,
        height: COMPOSER_H,
        padding: CARD_PAD,
        borderRadius: 38,
        background: COLORS.card,
        border: `2px solid ${typing ? COLORS.accentLine : COLORS.border}`,
        boxShadow: '0 40px 90px -40px rgba(0,0,0,0.9)',
        opacity: enter,
        transform: `translateY(${(1 - enter) * 80}px)`,
      }}
    >
      {/* Framework chips */}
      <div style={{display: 'flex', alignItems: 'center', gap: 14, height: 58}}>
        <span style={{fontFamily: FONTS.mono, fontSize: 22, fontWeight: 600, letterSpacing: '0.1em', color: COLORS.faint, marginRight: 8}}>
          FRAMEWORK
        </span>
        {fix.frameworks.map((fw, i) => (
          <div
            key={fw}
            style={{
              height: 58,
              padding: '0 26px',
              display: 'flex',
              alignItems: 'center',
              borderRadius: 99,
              fontFamily: FONTS.body,
              fontSize: 29,
              fontWeight: 500,
              color: i === 0 ? COLORS.heading : COLORS.body,
              background: i === 0 ? COLORS.accentSoft : COLORS.cardRaised,
              border: `2px solid ${i === 0 ? COLORS.accent : COLORS.border}`,
            }}
          >
            {fw}
          </div>
        ))}
      </div>

      {/* Model + price per message, as in the real composer */}
      <div
        style={{
          display: 'inline-flex',
          gap: 4,
          padding: 4,
          marginTop: 20,
          borderRadius: 18,
          background: COLORS.cardRaised,
          border: `2px solid ${COLORS.border}`,
        }}
      >
        {SCRIPT_TIERS.map((tier, i) => (
          <div
            key={tier.name}
            style={{
              height: 58,
              padding: '0 20px',
              display: 'flex',
              alignItems: 'center',
              gap: 10,
              borderRadius: 14,
              fontFamily: FONTS.body,
              fontSize: 28,
              fontWeight: 500,
              color: i === 0 ? COLORS.heading : COLORS.body,
              background: i === 0 ? '#26262c' : 'transparent',
              border: `2px solid ${i === 0 ? COLORS.accentLine : 'transparent'}`,
            }}
          >
            {tier.name}
            <span style={{display: 'flex', alignItems: 'center', gap: 4, fontFamily: FONTS.mono, fontSize: 24, color: i === 0 ? COLORS.accentLight : COLORS.subtle}}>
              <Icon name="credits" size={24} />
              {tier.credits}
            </span>
          </div>
        ))}
      </div>

      <div style={{height: 2, background: COLORS.border, margin: '22px 0 18px'}} />

      {/* The prompt, typed */}
      <div
        style={{
          height: 166,
          fontFamily: FONTS.body,
          fontSize: 40,
          lineHeight: 1.38,
          color: text ? '#f4f4f5' : COLORS.faint,
        }}
      >
        {text || fix.placeholder}
        <span
          style={{
            display: 'inline-block',
            width: 4,
            height: 46,
            marginLeft: 3,
            verticalAlign: '-8px',
            background: COLORS.accent,
            opacity: caretOn && frame < click ? 1 : 0,
          }}
        />
      </div>

      {/* Bottom bar: free planning switch + the send button with its price */}
      <div style={{position: 'absolute', left: CARD_PAD, right: CARD_PAD, top: BUTTON_TOP, height: BUTTON_H, display: 'flex', alignItems: 'center', justifyContent: 'space-between'}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 16}}>
          <div style={{width: 72, height: 42, borderRadius: 99, background: '#26262c', border: `2px solid ${COLORS.borderStrong}`, position: 'relative'}}>
            <div style={{position: 'absolute', left: 5, top: 4, width: 30, height: 30, borderRadius: 99, background: COLORS.body}} />
          </div>
          <span style={{fontFamily: FONTS.body, fontSize: 28, fontWeight: 500, color: COLORS.heading}}>
            Plan <span style={{color: COLORS.subtle}}>· free</span>
          </span>
        </div>
        <div
          style={{
            width: BUTTON_W,
            height: BUTTON_H,
            borderRadius: 20,
            background: COLORS.accent,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontFamily: FONTS.display,
            fontWeight: 700,
            fontSize: labelSize,
            color: '#ffffff',
            whiteSpace: 'pre',
            opacity: enabled ? 1 : 0.45,
            transform: `scale(${press})`,
            boxShadow: frame >= click ? '0 0 0 6px rgba(249,115,22,0.25)' : 'none',
          }}
        >
          {sendLabel}
        </div>
      </div>
    </div>
  );
};

/** The orange "1 credit" tag that pops in under the send button. */
const PriceTag: React.FC<{frame: number; at: number}> = ({frame, at}) => {
  if (frame < at) return null;
  const t = springAt(frame, at, SPRINGS.slam);
  const ring = progress(frame, at, at + 22);
  const float = Math.sin((frame - at) / 9) * 4;
  return (
    <>
      {/* A ring that pulses out from the send button */}
      <div
        style={{
          position: 'absolute',
          left: BUTTON_CENTER.x - BUTTON_W / 2,
          top: BUTTON_CENTER.y - BUTTON_H / 2,
          width: BUTTON_W,
          height: BUTTON_H,
          borderRadius: 20,
          border: `4px solid ${COLORS.accent}`,
          opacity: 1 - ring,
          transform: `scale(${1 + ring * 0.35})`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: BUTTON_CENTER.x,
          top: TAG_TOP + float,
          transform: `translateX(-50%) scale(${mix(t, 0.2, 1)})`,
          transformOrigin: '50% 0%',
          opacity: Math.min(1, t * 3),
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
        }}
      >
        <div style={{width: 30, height: 30, background: COLORS.accent, transform: 'rotate(45deg)', marginBottom: -18, borderRadius: 4}} />
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 16,
            padding: '18px 38px',
            borderRadius: 99,
            background: COLORS.accent,
            color: '#ffffff',
            fontFamily: FONTS.display,
            fontWeight: 800,
            fontSize: 58,
            letterSpacing: '-0.02em',
            whiteSpace: 'pre',
            boxShadow: '0 24px 60px -18px rgba(249,115,22,0.75)',
          }}
        >
          <Icon name="credits" size={56} color="#ffffff" strokeWidth={2.2} />
          {creditsText(standard.credits)}
        </div>
      </div>
    </>
  );
};

/** The pointer glides to the button and clicks; a ripple marks the click. */
const PointerAndClick: React.FC<{frame: number; from: number; click: number}> = ({frame, from, click}) => {
  if (frame < from) return null;
  const move = springAt(frame, from, SPRINGS.smooth);
  const start = {x: SAFE_WIDTH + 40, y: COMPOSER_TOP + COMPOSER_H + 150};
  // Clicks the left of the button so its price stays readable.
  const target = {x: BUTTON_CENTER.x - BUTTON_W * 0.3, y: BUTTON_CENTER.y + 6};
  const x = mix(move, start.x, target.x);
  const y = mix(move, start.y, target.y);
  const press = frame >= click ? interpolate(frame, [click, click + 3, click + 9], [1, 0.82, 1], {extrapolateRight: 'clamp'}) : 1;
  const ripple = progress(frame, click, click + 16);
  return (
    <>
      {frame >= click && (
        <div
          style={{
            position: 'absolute',
            left: target.x - 90,
            top: target.y - 90,
            width: 180,
            height: 180,
            borderRadius: 999,
            border: '5px solid rgba(255,255,255,0.85)',
            opacity: 1 - ripple,
            transform: `scale(${0.2 + ripple})`,
          }}
        />
      )}
      <div style={{position: 'absolute', left: x, top: y, transform: `scale(${press})`, transformOrigin: '0% 0%', filter: 'drop-shadow(0 8px 16px rgba(0,0,0,0.6))'}}>
        <Cursor size={64} />
      </div>
    </>
  );
};

/** The sent prompt, as a chat bubble. */
const UserBubble: React.FC<{frame: number; at: number; text: string}> = ({frame, at, text}) => {
  const t = springAt(frame, at, SPRINGS.snappy);
  return (
    <div style={{position: 'absolute', top: BUBBLE_TOP, right: 0, display: 'flex', justifyContent: 'flex-end', width: '100%'}}>
      <div
        style={{
          maxWidth: 760,
          padding: '24px 32px',
          borderRadius: '32px 32px 10px 32px',
          background: '#222228',
          color: '#e5e7eb',
          fontFamily: FONTS.body,
          fontSize: 34,
          lineHeight: 1.4,
          opacity: Math.min(1, t * 1.3),
          transform: `translateY(${(1 - t) * 90}px) scale(${mix(t, 0.96, 1)})`,
          transformOrigin: '100% 100%',
        }}
      >
        {text}
      </div>
    </div>
  );
};

const Status: React.FC<{frame: number; at: number; until: number}> = ({frame, at, until}) => {
  const a = progress(frame, at, at + 6) * (1 - progress(frame, until, until + 6));
  const pulse = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(frame / 3.2));
  return (
    <div style={{position: 'absolute', top: FILES_TOP + 10, left: 8, display: 'flex', alignItems: 'center', gap: 18, opacity: a}}>
      <div style={{width: 18, height: 18, borderRadius: 99, background: COLORS.accent, opacity: pulse}} />
      <span style={{fontFamily: FONTS.body, fontSize: 34, fontWeight: 500, color: COLORS.body}}>{VERSION_A.fix.building}</span>
    </div>
  );
};

/** The result: title, files, highlighted code streaming in. */
const FilesCard: React.FC<{frame: number; at: number; codeAt: number}> = ({frame, at, codeAt}) => {
  const fix = VERSION_A.fix;
  const t = springAt(frame, at, SPRINGS.snappy);
  const linesShown = Math.max(0, (frame - codeAt) / 4.2);
  return (
    <div
      style={{
        position: 'absolute',
        top: FILES_TOP,
        left: 0,
        width: SAFE_WIDTH,
        height: FILES_H,
        borderRadius: 34,
        overflow: 'hidden',
        background: COLORS.card,
        border: `2px solid ${COLORS.borderStrong}`,
        boxShadow: '0 40px 100px -40px rgba(0,0,0,0.95), 0 30px 80px -50px rgba(249,115,22,0.45)',
        opacity: Math.min(1, t * 1.3),
        transform: `translateY(${(1 - t) * 90}px)`,
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '26px 32px', borderBottom: `2px solid ${COLORS.border}`}}>
        <div>
          <div style={{display: 'flex', alignItems: 'center', gap: 16}}>
            <span style={{fontFamily: FONTS.display, fontWeight: 700, fontSize: 44, color: COLORS.heading, letterSpacing: '-0.02em'}}>{fix.resultTitle}</span>
            <span
              style={{
                fontFamily: FONTS.mono,
                fontSize: 21,
                fontWeight: 700,
                letterSpacing: '0.06em',
                padding: '6px 14px',
                borderRadius: 99,
                color: '#34d399',
                background: 'rgba(16,185,129,0.13)',
                border: '2px solid rgba(16,185,129,0.3)',
              }}
            >
              {fix.frameworks[0].toUpperCase()}
            </span>
          </div>
          <div style={{marginTop: 8, fontFamily: FONTS.mono, fontSize: 23, color: COLORS.subtle}}>
            {fix.files.length} files · {fix.resourceFolder}
          </div>
        </div>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            height: 62,
            padding: '0 22px',
            borderRadius: 16,
            background: COLORS.accent,
            color: '#ffffff',
            fontFamily: FONTS.display,
            fontWeight: 600,
            fontSize: 26,
          }}
        >
          <Icon name="download" size={28} color="#ffffff" strokeWidth={2.2} />
          .zip
        </div>
      </div>

      <div style={{display: 'flex', gap: 6, padding: '12px 18px 0', borderBottom: `2px solid ${COLORS.border}`}}>
        {fix.files.map((f, i) => {
          const a = springAt(frame, at + 6 + i * 4, SPRINGS.quick);
          const active = f === fix.openFile;
          return (
            <div
              key={f}
              style={{
                padding: '12px 18px',
                borderRadius: '14px 14px 0 0',
                fontFamily: FONTS.mono,
                fontSize: 24,
                fontWeight: active ? 700 : 500,
                color: active ? COLORS.accentLight : COLORS.subtle,
                background: active ? '#0f0f12' : 'transparent',
                border: `2px solid ${active ? COLORS.border : 'transparent'}`,
                borderBottom: 'none',
                marginBottom: -2,
                whiteSpace: 'pre',
                opacity: a,
                transform: `translateY(${(1 - a) * 14}px)`,
              }}
            >
              {f}
            </div>
          );
        })}
      </div>

      <div style={{flex: 1, background: '#0f0f12', padding: '20px 22px', overflow: 'hidden'}}>
        <StreamedCode code={SAMPLE_SERVER_LUA} shown={linesShown} fontSize={24} lineHeight={1.62} />
      </div>
    </div>
  );
};
