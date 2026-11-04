import React from 'react';
import { Freeze, OffthreadVideo, interpolate, staticFile, useCurrentFrame, Easing } from 'remotion';
import { C } from './theme';

export type Rect = [number, number, number, number];   // x, y, w, h in the page's own 1920×1080 CSS px

/**
 * A captured clip (3840×2160, the page at 2x) seen through a crop of the page,
 * w px wide on screen. The crop can move from `crop` to `to` over `dur`
 * frames; `trim` is where in the clip to start (s), `rate` its speed, and
 * `freezeAt` (frames into this sequence) holds that frame from then on.
 */
export const Footage: React.FC<{
  clip: string; crop: Rect; to?: Rect; dur?: number; w: number; trim?: number; rate?: number; freezeAt?: number;
  radius?: number; border?: string; style?: React.CSSProperties;
}> = ({ clip, crop, to, dur = 1, w, trim = 0, rate = 1, freezeAt, radius = 18, border = C.line, style }) => {
  const frame = useCurrentFrame();
  const k = to ? interpolate(frame, [0, dur], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.inOut(Easing.cubic) }) : 0;
  const r = to ? crop.map((v, i) => v + (to[i] - v) * k) : crop;
  const s = w / r[2], h = Math.round(w * crop[3] / crop[2]);
  const video = (
    <OffthreadVideo src={staticFile(`footage/${clip}.mp4`)} trimBefore={Math.round(trim * 30)} playbackRate={rate} muted
      style={{ position: 'absolute', left: -r[0] * s, top: -r[1] * s, width: 1920 * s, height: 1080 * s, maxWidth: 'none' }} />
  );
  return (
    <div style={{ position: 'relative', width: w, height: h, overflow: 'hidden', borderRadius: radius, border: `1.5px solid ${border}`,
      boxShadow: '0 30px 80px rgba(0,0,0,0.55)', background: '#0b0d1c', ...style }}>
      {freezeAt === undefined ? video : <Freeze frame={freezeAt} active={(f) => f >= freezeAt}>{video}</Freeze>}
    </div>
  );
};
