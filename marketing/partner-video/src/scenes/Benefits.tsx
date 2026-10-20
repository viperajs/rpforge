import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { C } from "../data";
import type { Scene } from "../data";
import { useLayout } from "../layout";
import { Icon } from "../components/Icons";
import { Captions } from "../components/Captions";

/** Three cards, each popping in on the word that names it. */
export const Benefits: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { vertical } = useLayout();
  const cards = scene.cards ?? [];
  const head = spring({ frame, fps, config: { damping: 16 } });
  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          top: vertical ? 250 : 110,
          left: 0,
          right: 0,
          textAlign: "center",
          fontSize: vertical ? 46 : 40,
          fontWeight: 800,
          letterSpacing: "0.22em",
          color: C.accent,
          opacity: head,
          transform: `translateY(${(1 - head) * 20}px)`,
        }}
      >
        PARTNER PERKS
      </div>
      <div
        style={{
          position: "absolute",
          top: vertical ? 370 : 220,
          left: 0,
          right: 0,
          display: "flex",
          flexDirection: vertical ? "column" : "row",
          alignItems: "center",
          justifyContent: "center",
          gap: vertical ? 34 : 44,
        }}
      >
        {cards.map((card, i) => {
          const s = spring({ frame: frame - card.startFrame + 8, fps, config: { damping: 13, stiffness: 160, mass: 0.8 } });
          const active = frame >= card.startFrame - 5 && (i + 1 >= cards.length || frame < cards[i + 1].startFrame - 5);
          const lit = spring({ frame: frame - card.startFrame + 5, fps, config: { damping: 30 } });
          const fade = active ? 1 : frame < card.startFrame - 5 ? 0 : 0.55;
          return (
            <div
              key={i}
              style={{
                width: vertical ? 900 : 520,
                height: vertical ? 250 : 400,
                borderRadius: 32,
                padding: vertical ? "0 48px" : "48px 44px",
                display: "flex",
                flexDirection: vertical ? "row" : "column",
                alignItems: vertical ? "center" : "flex-start",
                justifyContent: vertical ? "flex-start" : "center",
                gap: vertical ? 40 : 30,
                background: `linear-gradient(145deg, ${C.surface}, ${C.background})`,
                border: `3px solid ${active ? C.accent : "rgba(255,255,255,0.09)"}`,
                boxShadow: active ? `0 0 ${60 * lit}px ${C.accent}55, inset 0 0 40px ${C.accent}14` : "0 20px 50px rgba(0,0,0,0.5)",
                opacity: Math.min(1, s * 1.3) * interpolate(fade, [0, 1], [0.55, 1]),
                transform: `translate${vertical ? "X" : "Y"}(${(1 - s) * (vertical ? -160 : 140)}px) scale(${interpolate(s, [0, 1], [0.8, 1])})`,
              }}
            >
              <div
                style={{
                  flexShrink: 0,
                  width: vertical ? 140 : 120,
                  height: vertical ? 140 : 120,
                  borderRadius: 28,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  background: active ? C.accent : `${C.accent}22`,
                }}
              >
                <Icon name={card.icon} size={vertical ? 76 : 66} color={active ? C.background : C.accent} />
              </div>
              <div>
                <div style={{ fontSize: vertical ? 68 : 60, fontWeight: 900, letterSpacing: "-0.03em", lineHeight: 1.05 }}>
                  {card.title}
                </div>
                <div style={{ fontSize: vertical ? 38 : 34, fontWeight: 600, color: C.muted, marginTop: 10 }}>{card.sub}</div>
              </div>
            </div>
          );
        })}
      </div>
      <Captions words={scene.words} />
    </AbsoluteFill>
  );
};
