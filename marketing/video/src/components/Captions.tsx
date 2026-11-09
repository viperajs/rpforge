import React from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { chunkWords, wordTimes } from '../timeline.mjs';
import { LAYOUT, type Format } from '../layout';
import { C, F } from '../theme';

/** Burned-in kinetic captions: the script line in 2–4 word chunks, the word
 * being spoken in the accent colour. Word timing is estimated from character
 * length within the line's audio. */
export const Captions: React.FC<{ text: string; seconds: number; format: Format }> = ({ text, seconds, format }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const L = LAYOUT[format];
  const t = frame / fps;
  const words = wordTimes(text, seconds);
  const chunks = chunkWords(words);
  let idx = chunks.findIndex((c) => t < c.to);
  if (idx === -1) idx = chunks.length - 1;
  const chunk = chunks[idx];
  const chunkStart = Math.round(chunk.from * fps);
  const enter = spring({ frame: frame - chunkStart, fps, config: { damping: 16, stiffness: 190, mass: 0.7 }, durationInFrames: 8 });
  const scale = interpolate(enter, [0, 1], [0.9, 1]);
  const opacity = interpolate(enter, [0, 1], [0, 1]);

  return (
    <div style={{
      position: 'absolute', left: 0, right: 0, top: L.caption.cy - L.caption.size * 1.3,
      display: 'flex', justifyContent: 'center', pointerEvents: 'none',
    }}>
      <div style={{
        maxWidth: L.caption.maxWidth, display: 'flex', flexWrap: 'wrap', justifyContent: 'center',
        columnGap: L.caption.size * 0.3, rowGap: L.caption.size * 0.08,
        transform: `scale(${scale})`, opacity, transformOrigin: '50% 50%',
        fontFamily: F.display, fontWeight: 800, fontSize: L.caption.size, lineHeight: 1.12, letterSpacing: '-0.012em',
        textAlign: 'center', padding: '0 60px',
      }}>
        {chunk.words.map((w, i) => {
          const active = t >= w.from && t < w.to;
          const done = t >= w.to;
          return (
            <span key={i} style={{
              color: active ? C.accent : done ? C.text : 'rgba(240,240,245,0.62)',
              textShadow: active ? '0 0 28px rgba(249,115,22,0.6), 0 2px 18px rgba(0,0,0,0.6)' : '0 2px 18px rgba(0,0,0,0.6)',
              transition: 'none',
            }}>
              {w.word}
            </span>
          );
        })}
      </div>
    </div>
  );
};
