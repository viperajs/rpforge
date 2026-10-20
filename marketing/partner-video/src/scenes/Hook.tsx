import React from "react";
import { AbsoluteFill, interpolate, OffthreadVideo, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { brand, C, timeline } from "../data";
import type { Scene } from "../data";
import { useLayout } from "../layout";
import { WordText } from "../components/WordText";

/** The first ~3 s. The price is on screen from frame 0 (it is also the
 *  thumbnail) and slams in; the question lights up as it is spoken, and the
 *  price hits again when the voice says it.
 *
 *  Clause 1 of the line ("Running a FiveM server?") is the question; in the
 *  rest, the accent word is the price and the other words its label. */
export const Hook: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { vertical } = useLayout();

  const question = scene.words.filter((w) => w.clause === 0);
  const rest = scene.words.filter((w) => w.clause > 0);
  const priceWord = rest.find((w) => w.accent);
  const label = rest.filter((w) => !w.accent);
  const price = (priceWord?.text ?? "").replace(/[.,!?;:]+$/, "");
  const said = priceWord ? priceWord.startFrame : scene.durationFrames;

  const slam = spring({ frame, fps, config: { damping: 9, stiffness: 260, mass: 0.6 } });
  const hit = spring({ frame: frame - said, fps, config: { damping: 7, stiffness: 300, mass: 0.5 } });
  const hitPop = frame >= said ? Math.sin(Math.min(1, hit) * Math.PI) * 0.14 : 0;
  const push = interpolate(frame, [0, scene.durationFrames], [1, 1.06]);
  const flash = Math.max(
    interpolate(frame, [0, 8], [0.5, 0], { extrapolateRight: "clamp" }),
    interpolate(frame - said, [0, 10], [0.45, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
  );
  const ring = interpolate(frame - said, [0, 16], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const shine = interpolate(frame - said, [0, 14], [-60, 160], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const labelOn = label.length ? spring({ frame: frame - label[0].startFrame + 2, fps, config: { damping: 16 } }) : 1;

  const priceSize = vertical ? 300 : 290;
  return (
    <AbsoluteFill>
      {timeline.gameplay ? (
        <AbsoluteFill style={{ opacity: brand.gameplayOpacity }}>
          <OffthreadVideo
            src={staticFile(timeline.gameplay)}
            muted
            style={{ width: "100%", height: "100%", objectFit: "cover", filter: "saturate(0.6) contrast(1.1)" }}
          />
          <AbsoluteFill style={{ background: `linear-gradient(180deg, ${C.background}00 30%, ${C.background} 100%)` }} />
        </AbsoluteFill>
      ) : null}
      <AbsoluteFill style={{ background: `radial-gradient(circle at 50% ${vertical ? 46 : 55}%, ${C.accent} 0%, transparent 55%)`, opacity: flash }} />

      {/* rays behind the price, turning slowly */}
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", paddingTop: vertical ? 40 : 120 }}>
        <div
          style={{
            width: vertical ? 1300 : 1200,
            height: vertical ? 1300 : 1200,
            borderRadius: "50%",
            background: `repeating-conic-gradient(from ${frame * 0.6}deg, ${C.accent}1f 0deg 6deg, transparent 6deg 20deg)`,
            maskImage: "radial-gradient(circle, black 15%, transparent 62%)",
            WebkitMaskImage: "radial-gradient(circle, black 15%, transparent 62%)",
            opacity: slam,
          }}
        />
      </AbsoluteFill>

      <AbsoluteFill
        style={{
          flexDirection: "column",
          justifyContent: "center",
          alignItems: "center",
          gap: vertical ? 34 : 14,
          paddingBottom: vertical ? 200 : 0,
          transform: `scale(${push})`,
        }}
      >
        <WordText words={question} fontSize={vertical ? 100 : 84} dim={0.55} maxWidth={vertical ? 940 : 1700} lineHeight={1.02} />
        <div style={{ height: vertical ? 30 : 6 }} />
        {label.length ? (
          <div
            style={{
              fontSize: vertical ? 54 : 46,
              fontWeight: 800,
              letterSpacing: "0.2em",
              textTransform: "uppercase",
              color: C.text,
              opacity: 0.55 + 0.45 * labelOn,
            }}
          >
            {label.map((w) => w.text).join(" ")}
          </div>
        ) : null}
        <div style={{ position: "relative" }}>
          <div
            style={{
              position: "absolute",
              left: "50%",
              top: "50%",
              width: priceSize * 2.2,
              height: priceSize * 2.2,
              borderRadius: "50%",
              border: `${8 * (1 - ring)}px solid ${C.accent}`,
              transform: `translate(-50%, -50%) scale(${0.5 + ring})`,
              opacity: frame >= said ? 1 - ring : 0,
            }}
          />
          <div
            style={{
              fontSize: priceSize,
              fontWeight: 900,
              lineHeight: 0.95,
              letterSpacing: "-0.05em",
              padding: "0 0.06em",
              backgroundImage: `linear-gradient(105deg, transparent ${shine - 20}%, rgba(255,255,255,0.85) ${shine}%, transparent ${shine + 20}%), linear-gradient(180deg, ${C.accentLight}, ${C.accent})`,
              WebkitBackgroundClip: "text",
              backgroundClip: "text",
              color: "transparent",
              filter: `drop-shadow(0 0 ${40 + 60 * hitPop * 5}px ${C.accent}88)`,
              transform: `scale(${interpolate(slam, [0, 1], [0.62, 1]) * (1 + hitPop)}) rotate(${(1 - slam) * -4}deg)`,
            }}
          >
            {price}
          </div>
        </div>
        {scene.priceLabel ? (
          <div style={{ fontSize: vertical ? 58 : 50, fontWeight: 800, color: C.text, letterSpacing: "-0.02em", opacity: labelOn }}>
            {scene.priceLabel}
          </div>
        ) : null}
      </AbsoluteFill>

      {scene.footnote ? (
        <div
          style={{
            position: "absolute",
            left: 60,
            right: 60,
            top: vertical ? 1470 : undefined,
            bottom: vertical ? undefined : 36,
            textAlign: "center",
            fontSize: vertical ? 26 : 22,
            fontWeight: 600,
            color: C.muted,
            opacity: 0.85,
          }}
        >
          {scene.footnote}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
