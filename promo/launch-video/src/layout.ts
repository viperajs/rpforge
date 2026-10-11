/**
 * Plane-local layout, in frame pixels: every scene is designed as if it were
 * the whole 1080x1920 frame with the camera at rest on it. The camera framing
 * in timeline.ts reads these numbers, so a layout change keeps the shot.
 */
import {RAIL, SAFE} from './brand';

export const L = {
  left: 96,
  right: SAFE.right,

  hook: {
    eyebrowY: 528,
    size: 246, // Outfit 800 — "1 script." ends left of the button rail
    leadY: 600, // top of the "1 credit" line box
    eqY: 896, // top of the equals sign
    eqBar: {w: 202, h: 32, gap: 36},
    tailY: 1024, // top of the "1 script." line box
  },

  ui: {
    eyebrowY: 512,
    card: {x: 72, y: 572, w: 936, h: 524, r: 40},
    chipsY: 616,
    promptY: 724,
    promptSize: 46,
    promptLine: 64,
    button: {x: 112, y: 960, w: 856, h: 96, r: 26},
    calloutY: 1146,
    file: {x: 72, y: 1232, w: 936, r: 40},
    codeSize: 23,
    codeLine: 37,
  },

  list: {
    eyebrowY: 412,
    titleY: 466,
    titleSize: 92,
    rowsY: 640,
    rowH: 150,
    labelSize: 54,
    numSize: 74,
    pip: 26,
    pipGap: 10,
    pipsRight: RAIL.left - 148,
    // The cost column ends left of the button rail, with room for the
    // camera's slow push-in during the hold.
    numRight: RAIL.left - 20,
  },

  end: {
    logoY: 400, // centre line of the lockup
    logoH: 86,
    card: {x: 96, y: 512, w: 888, h: 690, r: 44},
    sublineY: 1244,
    sublineSize: 36,
    url: {y: 1326, h: 106},
  },
} as const;
