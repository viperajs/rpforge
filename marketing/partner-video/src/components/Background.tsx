import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { C } from "../data";
import { useLayout } from "../layout";

/** Dark ground, a slowly drifting orange glow and a faint moving grid. One
 *  continuous layer under every scene, so cuts never flash to black. */
export const Background: React.FC<{ glowX: number; glowY: number; pulse: number }> = ({
  glowX,
  glowY,
  pulse,
}) => {
  const frame = useCurrentFrame();
  const { width, height } = useLayout();
  const size = Math.max(width, height) * 0.75;
  const drift = Math.sin(frame / 70) * 40;
  const cell = 90;
  const offset = (frame * 0.6) % cell;
  return (
    <AbsoluteFill style={{ backgroundColor: C.background, overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)",
          backgroundSize: `${cell}px ${cell}px`,
          backgroundPosition: `0px ${offset}px`,
          maskImage: "radial-gradient(ellipse at center, black 30%, transparent 75%)",
          WebkitMaskImage: "radial-gradient(ellipse at center, black 30%, transparent 75%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: glowX * width - size / 2 + drift,
          top: glowY * height - size / 2 - drift * 0.6,
          width: size,
          height: size,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${C.accent}${Math.round(
            interpolate(pulse, [0, 1], [0x2a, 0x55]),
          )
            .toString(16)
            .padStart(2, "0")} 0%, transparent 65%)`,
        }}
      />
      <AbsoluteFill
        style={{ background: "radial-gradient(ellipse at center, transparent 55%, rgba(0,0,0,0.55) 100%)" }}
      />
    </AbsoluteFill>
  );
};
