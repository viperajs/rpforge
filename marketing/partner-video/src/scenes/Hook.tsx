import React from "react";
import { AbsoluteFill, interpolate, OffthreadVideo, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { brand, C, timeline } from "../data";
import type { Scene } from "../data";
import { useLayout } from "../layout";
import { WordText } from "../components/WordText";

/** 0–2 s. Text is on screen from frame 0 (it is also the thumbnail), zooming in
 *  hard with a spring, over an orange flash and the optional gameplay clip. */
export const Hook: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { vertical } = useLayout();
  const zoom = spring({ frame, fps, config: { damping: 11, stiffness: 170, mass: 0.7 } });
  const scale = interpolate(zoom, [0, 1], [0.72, 1]) * interpolate(frame, [0, scene.durationFrames], [1, 1.08]);
  const flash = interpolate(frame, [0, 10], [0.4, 0], { extrapolateRight: "clamp" });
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
      <AbsoluteFill style={{ background: `radial-gradient(circle at 50% 45%, ${C.accent} 0%, transparent 55%)`, opacity: flash }} />
      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: "center",
          paddingBottom: vertical ? 240 : 0,
          transform: `scale(${scale})`,
        }}
      >
        <WordText words={scene.words} fontSize={vertical ? 168 : 160} dim={0.62} maxWidth={vertical ? 940 : 1640} lineHeight={1.0} />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
