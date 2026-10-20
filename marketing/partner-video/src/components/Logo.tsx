import React from "react";
import { Img, staticFile } from "remotion";
import { brand, C } from "../data";
import { WORDMARK_FONT } from "../fonts";

/** The logo file from assets/ plus, when brand.showWordmark is on, the
 *  wordmark set in Outfit with its second half in the accent colour. */
export const Logo: React.FC<{ height: number; direction?: "row" | "column"; wordmarkSize?: number }> = ({
  height,
  direction = "column",
  wordmarkSize,
}) => {
  const word = brand.wordmark;
  const split = word.toLowerCase().startsWith("rp") ? 2 : Math.ceil(word.length / 2);
  return (
    <div
      style={{
        display: "flex",
        flexDirection: direction,
        alignItems: "center",
        gap: height * (direction === "row" ? 0.22 : 0.12),
      }}
    >
      <Img src={staticFile(brand.logo)} style={{ height, width: "auto", objectFit: "contain" }} />
      {brand.showWordmark ? (
        <div
          style={{
            fontFamily: WORDMARK_FONT,
            fontWeight: 800,
            fontSize: wordmarkSize ?? height * 0.5,
            letterSpacing: "-0.02em",
            lineHeight: 1,
            color: C.text,
          }}
        >
          {word.slice(0, split)}
          <span style={{ color: C.accent }}>{word.slice(split)}</span>
        </div>
      ) : null}
    </div>
  );
};
