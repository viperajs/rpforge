import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { C } from "../data";
import type { Word } from "../data";
import { useLayout } from "../layout";

type Chunk = { words: Word[]; from: number; to: number };

/** Clause by clause, never more than maxWords at once, so each chunk fits on
 *  two lines on a phone. */
export const chunkWords = (words: Word[], maxWords: number): Chunk[] => {
  const clauses: Word[][] = [];
  for (const w of words) {
    if (!clauses[w.clause]) clauses[w.clause] = [];
    clauses[w.clause].push(w);
  }
  const groups: Word[][] = [];
  for (const cl of clauses.filter(Boolean)) {
    const parts = Math.ceil(cl.length / maxWords);
    const per = Math.ceil(cl.length / parts);
    for (let i = 0; i < cl.length; i += per) groups.push(cl.slice(i, i + per));
  }
  return groups.map((g, i) => ({
    words: g,
    from: g[0].startFrame - 4,
    to: i + 1 < groups.length ? groups[i + 1][0].startFrame - 4 : g[g.length - 1].endFrame + 24,
  }));
};

/** The caption bar for scenes whose visuals are not the spoken words. */
export const Captions: React.FC<{ words: Word[] }> = ({ words }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { vertical } = useLayout();
  const fontSize = vertical ? 64 : 54;
  const chunks = chunkWords(words, vertical ? 4 : 7);
  const chunk = chunks.find((c) => frame >= c.from && frame < c.to);
  if (!chunk) return null;
  const enter = spring({ frame: frame - chunk.from, fps, config: { damping: 16, stiffness: 260 } });
  const exit = interpolate(frame, [chunk.to - 4, chunk.to], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        top: vertical ? 1330 : undefined,
        bottom: vertical ? undefined : 70,
        display: "flex",
        justifyContent: "center",
        opacity: Math.min(enter, exit),
        transform: `translateY(${(1 - enter) * 24}px) scale(${0.94 + 0.06 * enter})`,
      }}
    >
      <div
        style={{
          maxWidth: vertical ? 900 : 1500,
          padding: vertical ? "18px 34px" : "14px 34px",
          borderRadius: 22,
          background: "rgba(7,7,11,0.72)",
          border: "2px solid rgba(255,255,255,0.08)",
          fontSize,
          fontWeight: 800,
          lineHeight: 1.18,
          letterSpacing: "-0.02em",
          textAlign: "center",
        }}
      >
        {chunk.words.map((w, i) => {
          const active = frame >= w.startFrame - 1 && frame < w.endFrame + 2;
          const spoken = frame >= w.startFrame - 1;
          return (
            <span
              key={i}
              style={{
                color: active || w.accent ? C.accent : C.text,
                opacity: spoken ? 1 : 0.45,
                display: "inline-block",
                transform: `scale(${active ? 1.03 : 1})`,
                marginRight: i < chunk.words.length - 1 ? fontSize * 0.3 : 0,
              }}
            >
              {w.text}
            </span>
          );
        })}
      </div>
    </div>
  );
};
