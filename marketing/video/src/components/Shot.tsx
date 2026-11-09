import React from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import type { Rect } from '../layout';
import { C } from '../theme';

type Props = {
  file: string;
  imgW: number;
  imgH: number;
  /** The card, in composition pixels. */
  box: Rect;
  /** A rectangle in image pixels to push-zoom onto, and how far (0..1). */
  focus?: Rect | null;
  zoom?: number;
  /** The focus rect takes 1/focusPad of the card's width. */
  focusPad?: number;
  /** Degrees. Capped at 6. */
  tilt?: { x: number; y: number };
  /** Slow upward drift of the image, pixels at progress 1. */
  drift?: number;
  progress?: number;
  /** Scale-in, 0..1. */
  appear?: number;
  /** Overlays in image pixel space (they zoom with the picture). */
  children?: React.ReactNode;
  radius?: number;
  dim?: number;
};

const clampTilt = (d: number) => Math.max(-6, Math.min(6, d));

/** A real screenshot on a tilted card with a soft shadow: fits the card by
 * width, shows the top, and can push-zoom onto a measured rectangle. */
export const Shot: React.FC<Props> = ({
  file, imgW, imgH, box, focus = null, zoom = 0, focusPad = 1.35, tilt = { x: 2, y: -4 },
  drift = 0, progress = 0, appear = 1, children, radius = 30, dim = 0,
}) => {
  const base = box.w / imgW;
  let s = base;
  let tx = 0;
  let ty = -drift * progress;
  if (focus && zoom > 0) {
    const byW = box.w / (focusPad * focus.w * base);
    const byH = (box.h * 0.8) / (focus.h * base);
    const zf = Math.max(1, Math.min(byW, byH, 7));
    const cx = (focus.x + focus.w / 2) * base;
    const cy = (focus.y + focus.h / 2) * base;
    const zs = base * zf;
    let ztx = box.w / 2 - (cx * zf);
    let zty = box.h / 2 - (cy * zf);
    // Never show the void past the picture's edge.
    ztx = Math.min(0, Math.max(box.w - imgW * zs, ztx));
    zty = Math.min(0, Math.max(box.h - imgH * zs, zty));
    s = interpolate(zoom, [0, 1], [base, zs]);
    tx = interpolate(zoom, [0, 1], [0, ztx]);
    ty = interpolate(zoom, [0, 1], [ty, zty]);
  }
  const rx = clampTilt(tilt.x);
  const ry = clampTilt(tilt.y);
  const sheen = interpolate(progress, [0, 1], [-30, 130]);

  return (
    <div style={{ position: 'absolute', left: box.x, top: box.y, width: box.w, height: box.h, perspective: 2000, perspectiveOrigin: '50% 40%' }}>
      <div style={{
        position: 'absolute', inset: 0, borderRadius: radius, overflow: 'hidden', background: C.surface,
        transform: `rotateX(${rx}deg) rotateY(${ry}deg) scale(${0.86 + 0.14 * appear})`,
        opacity: appear,
        transformStyle: 'preserve-3d',
        boxShadow: '0 60px 140px rgba(0,0,0,0.7), 0 0 0 1px rgba(255,255,255,0.08), 0 0 80px rgba(249,115,22,0.08)',
      }}>
        <div style={{ position: 'absolute', left: 0, top: 0, width: imgW, height: imgH, transform: `translate(${tx}px, ${ty}px) scale(${s})`, transformOrigin: '0 0' }}>
          <Img src={staticFile(file)} style={{ display: 'block', width: imgW, height: imgH }} />
          {children}
        </div>
        {dim > 0 && <div style={{ position: 'absolute', inset: 0, background: `rgba(7,7,11,${dim})` }} />}
        {/* A soft specular pass across the glass. */}
        <div style={{
          position: 'absolute', inset: 0, pointerEvents: 'none',
          background: `linear-gradient(115deg, transparent ${sheen - 25}%, rgba(255,255,255,0.05) ${sheen}%, transparent ${sheen + 25}%)`,
        }} />
      </div>
    </div>
  );
};

/** Spring helpers shared by the scenes. */
export function useAppear(startFrame = 0, durationInFrames = 8) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - startFrame, fps, durationInFrames, config: { damping: 18, stiffness: 170, mass: 0.8 } });
}

export function usePush(startFrame: number, durationInFrames = 16) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - startFrame, fps, durationInFrames, config: { damping: 22, stiffness: 120, mass: 1 } });
}

export const grow = (r: Rect, px: number, py = px): Rect => ({ x: r.x - px, y: r.y - py, w: r.w + 2 * px, h: r.h + 2 * py });
export const union = (a: Rect, b: Rect): Rect => {
  const x = Math.min(a.x, b.x); const y = Math.min(a.y, b.y);
  return { x, y, w: Math.max(a.x + a.w, b.x + b.w) - x, h: Math.max(a.y + a.h, b.y + b.h) - y };
};
