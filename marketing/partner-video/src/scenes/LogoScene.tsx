import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { C } from "../data";
import type { Scene } from "../data";
import { useLayout } from "../layout";
import { Logo } from "../components/Logo";
import { WordText } from "../components/WordText";

/** "RPForge is looking for partners." — the logo lands, then the line, with an
 *  underline drawing under the accent word once it is said. */
export const LogoScene: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { vertical } = useLayout();
  const land = spring({ frame, fps, config: { damping: 12, stiffness: 140 } });
  const accent = scene.words.find((w) => w.accent) ?? scene.words[scene.words.length - 1];
  const draw = spring({ frame: frame - accent.startFrame - 4, fps, config: { damping: 20, stiffness: 120 } });
  const glow = interpolate(Math.sin(frame / 9), [-1, 1], [0.35, 0.6]);
  return (
    <AbsoluteFill
      style={{
        justifyContent: "center",
        alignItems: "center",
        flexDirection: "column",
        gap: vertical ? 90 : 60,
        paddingBottom: vertical ? 260 : 0,
      }}
    >
      <div
        style={{
          transform: `scale(${interpolate(land, [0, 1], [0.6, 1])}) rotate(${(1 - land) * -8}deg)`,
          opacity: Math.min(1, land * 1.5),
          filter: `drop-shadow(0 0 ${vertical ? 70 : 50}px ${C.accent}${Math.round(glow * 255).toString(16).padStart(2, "0")})`,
        }}
      >
        <Logo height={vertical ? 260 : 190} wordmarkSize={vertical ? 120 : 92} />
      </div>
      <div style={{ position: "relative" }}>
        <WordText words={scene.words} fontSize={vertical ? 96 : 92} dim={0.18} maxWidth={vertical ? 920 : 1700} hideBefore />
        <div
          style={{
            height: vertical ? 12 : 10,
            borderRadius: 8,
            background: `linear-gradient(90deg, ${C.accentLight}, ${C.accent})`,
            width: `${draw * (vertical ? 46 : 26)}%`,
            margin: `${vertical ? 26 : 22}px auto 0`,
            boxShadow: `0 0 30px ${C.accent}88`,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
