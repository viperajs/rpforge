import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { brand, C } from "../data";
import type { Scene } from "../data";
import { MONO } from "../fonts";
import { useLayout } from "../layout";
import { Icon } from "../components/Icons";
import { Logo } from "../components/Logo";
import { WordText } from "../components/WordText";

/** "Want in? Open a ticket in our Discord." — the first clause as a small
 *  eyebrow, the rest as the headline, then the invite link and the logo. */
export const Cta: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { vertical } = useLayout();
  const multi = scene.words.some((w) => w.clause > 0);
  const eyebrow = multi ? scene.words.filter((w) => w.clause === 0) : [];
  const head = multi ? scene.words.filter((w) => w.clause > 0) : scene.words;
  const last = head[head.length - 1];
  const pill = spring({ frame: frame - last.startFrame, fps, config: { damping: 12, stiffness: 150 } });
  const logo = spring({ frame: frame - last.endFrame - 4, fps, config: { damping: 14 } });
  const pulse = frame > last.endFrame + 10 ? 1 + 0.025 * Math.sin((frame - last.endFrame) / 6) : 1;
  return (
    <AbsoluteFill
      style={{
        justifyContent: "center",
        alignItems: "center",
        flexDirection: "column",
        gap: vertical ? 56 : 40,
        paddingBottom: vertical ? 280 : 0,
      }}
    >
      {eyebrow.length ? (
        <WordText words={eyebrow} fontSize={vertical ? 72 : 62} dim={0} weight={800} hideBefore />
      ) : null}
      <WordText words={head} fontSize={vertical ? 112 : 104} dim={0.16} maxWidth={vertical ? 940 : 1600} hideBefore />
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 22,
          padding: vertical ? "26px 44px" : "22px 40px",
          borderRadius: 999,
          background: C.accent,
          color: C.background,
          fontFamily: MONO,
          fontWeight: 700,
          fontSize: vertical ? 50 : 46,
          letterSpacing: "-0.02em",
          boxShadow: `0 0 ${interpolate(pulse, [1, 1.025], [40, 80])}px ${C.accent}99`,
          transform: `scale(${interpolate(pill, [0, 1], [0.6, 1]) * pulse})`,
          opacity: Math.min(1, pill * 1.5),
        }}
      >
        <Icon name="ticket" size={vertical ? 56 : 50} color={C.background} />
        {brand.discord}
      </div>
      <div
        style={{
          marginTop: vertical ? 40 : 14,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 18,
          opacity: logo,
          transform: `translateY(${(1 - logo) * 30}px)`,
        }}
      >
        <Logo height={vertical ? 110 : 84} direction="row" wordmarkSize={vertical ? 64 : 52} />
        <div style={{ fontSize: vertical ? 36 : 30, fontWeight: 600, color: C.muted, letterSpacing: "0.04em" }}>{brand.site}</div>
      </div>
    </AbsoluteFill>
  );
};
