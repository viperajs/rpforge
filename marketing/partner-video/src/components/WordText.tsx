import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { C } from "../data";
import type { Word } from "../data";

/** Words that light up as they are spoken: dim before, a short pop on their
 *  start frame, full white after. Accent (*starred*) words turn orange. This is
 *  the burned-in caption wherever the headline is the spoken line. */
export const WordText: React.FC<{
  words: Word[];
  fontSize: number;
  dim?: number;
  weight?: number;
  lineHeight?: number;
  align?: "center" | "left";
  maxWidth?: number;
  hideBefore?: boolean;
}> = ({ words, fontSize, dim = 0.28, weight = 900, lineHeight = 1.05, align = "center", maxWidth, hideBefore }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <div
      style={{
        fontSize,
        fontWeight: weight,
        lineHeight,
        letterSpacing: "-0.03em",
        textAlign: align,
        maxWidth,
        display: "flex",
        flexWrap: "wrap",
        justifyContent: align === "center" ? "center" : "flex-start",
        columnGap: fontSize * 0.26,
      }}
    >
      {words.map((w, i) => {
        const on = spring({ frame: frame - w.startFrame + 2, fps, config: { damping: 14, stiffness: 220, mass: 0.6 } });
        const spoken = frame >= w.startFrame - 2;
        const opacity = spoken ? dim + (1 - dim) * Math.min(1, on * 1.4) : hideBefore ? 0 : dim;
        const lift = spoken ? (1 - on) * fontSize * 0.18 : hideBefore ? fontSize * 0.18 : 0;
        const pop = spoken ? 1 + 0.07 * Math.sin(Math.min(1, on) * Math.PI) : 1;
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              opacity,
              transform: `translateY(${lift}px) scale(${pop})`,
              color: w.accent ? C.accent : C.text,
              textShadow: w.accent && spoken ? `0 0 ${fontSize * 0.45}px ${C.accent}66` : "none",
            }}
          >
            {w.text}
          </span>
        );
      })}
    </div>
  );
};
