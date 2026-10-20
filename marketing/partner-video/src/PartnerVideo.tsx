import React from "react";
import { AbsoluteFill, Audio, interpolate, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { C, timeline } from "./data";
import type { Scene } from "./data";
import { FONT } from "./fonts";
import { Background } from "./components/Background";
import { Hook } from "./scenes/Hook";
import { LogoScene } from "./scenes/LogoScene";
import { Benefits } from "./scenes/Benefits";
import { CodeScene } from "./scenes/CodeScene";
import { Cta } from "./scenes/Cta";

const SCENES: Record<Scene["scene"], React.FC<{ scene: Scene }>> = {
  hook: Hook,
  logo: LogoScene,
  benefits: Benefits,
  code: CodeScene,
  cta: Cta,
};

// where the glow sits in each scene (fractions of the frame)
const GLOW: Record<Scene["scene"], [number, number]> = {
  hook: [0.5, 0.42],
  logo: [0.5, 0.35],
  benefits: [0.15, 0.55],
  code: [0.85, 0.35],
  cta: [0.5, 0.5],
};

/** Each scene fades/scales in over a few frames and out over its last few,
 *  except the hook (on screen from frame 0) and the last scene (holds). */
const SceneShell: React.FC<{ scene: Scene; first: boolean; last: boolean; children: React.ReactNode }> = ({
  scene,
  first,
  last,
  children,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = first ? 1 : spring({ frame, fps, config: { damping: 22, stiffness: 320 } });
  const exit = last
    ? 1
    : interpolate(frame, [scene.durationFrames - 5, scene.durationFrames], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const out = 1 - exit;
  return (
    <AbsoluteFill
      style={{
        opacity: Math.min(enter, exit),
        transform: `scale(${(first ? 1 : interpolate(enter, [0, 1], [1.06, 1])) * (1 - out * 0.05)})`,
        filter: out > 0 ? `blur(${out * 10}px)` : undefined,
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

/** A track of your own (script.json music.file) dips 8 dB while a line is
 *  spoken, with 3-frame ramps; the generated bed is ducked already. */
const musicVolume = (f: number) => {
  if (!timeline.musicDuck) return timeline.musicVolume;
  const near = Math.min(
    ...timeline.scenes.map((s) => {
      const a = s.startFrame + s.voice.startFrame;
      const b = a + s.voice.seconds * timeline.fps;
      return f < a ? a - f : f > b ? f - b : 0;
    }),
  );
  return timeline.musicVolume * interpolate(near, [0, 3], [0.4, 1], { extrapolateRight: "clamp" });
};

export const PartnerVideo: React.FC = () => {
  const frame = useCurrentFrame();
  const scenes = timeline.scenes;
  const current = scenes.find((s) => frame >= s.startFrame && frame < s.startFrame + s.durationFrames) ?? scenes[scenes.length - 1];
  const idx = scenes.indexOf(current);
  const prev = scenes[Math.max(0, idx - 1)];
  const t = interpolate(frame - current.startFrame, [0, 18], [0, 1], { extrapolateRight: "clamp" });
  const [px, py] = GLOW[prev.scene];
  const [cx, cy] = GLOW[current.scene];
  const pulse = current.scene === "hook" ? interpolate(frame, [0, 20], [1, 0.3], { extrapolateRight: "clamp" }) : 0.3;
  return (
    <AbsoluteFill style={{ fontFamily: FONT, color: C.text, backgroundColor: C.background }}>
      <Background glowX={px + (cx - px) * t} glowY={py + (cy - py) * t} pulse={pulse} />
      {scenes.map((scene, i) => {
        const Comp = SCENES[scene.scene];
        return (
          <Sequence key={i} from={scene.startFrame} durationInFrames={scene.durationFrames} name={`${i + 1}. ${scene.scene}`}>
            <SceneShell scene={scene} first={i === 0} last={i === scenes.length - 1}>
              <Comp scene={scene} />
            </SceneShell>
            <Sequence from={scene.voice.startFrame} name="voice">
              <Audio src={staticFile(scene.voice.file)} />
            </Sequence>
          </Sequence>
        );
      })}
      {timeline.music ? <Audio src={staticFile(timeline.music)} volume={musicVolume} /> : null}
    </AbsoluteFill>
  );
};
