import { useVideoConfig } from 'remotion';
import { CAPTION_CHARS, SAFE } from './format';

/** Where things go in the current cut. Every scene lays out from this. */
export function useLayout() {
  const { width, height, fps } = useVideoConfig();
  const portrait = height > width;
  const safe = portrait ? SAFE.portrait : SAFE.landscape;
  return {
    portrait,
    width,
    height,
    fps,
    safe,
    /** Area for the scene's main content: in 9:16 the UI sits above the
     * mascot's floor; in 16:9 it sits right of the mascot. */
    stage: portrait
      ? { x: 60, y: 270, w: 960, h: 730 }
      : { x: 600, y: 90, w: 1220, h: 790 },
    /** The mascot's size and spot when it is not doing anything else. */
    mascot: portrait ? { x: 860, scale: 1 } : { x: 330, scale: 1.15 },
    /** The captions' baseline band. */
    captionY: portrait ? 1395 : 975,
    captionSize: portrait ? 66 : 54,
    captionChars: portrait ? CAPTION_CHARS.portrait : CAPTION_CHARS.landscape,
    /** Floor line the mascot stands on. */
    floor: portrait ? 1290 : 965,
    /** UI scale: the site's CSS pixels to video pixels. */
    ui: portrait ? 1.72 : 1.55,
  };
}

export type Layout = ReturnType<typeof useLayout>;
