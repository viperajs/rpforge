export type Format = '9x16' | '16x9';
export type Rect = { x: number; y: number; w: number; h: number };

export const LAYOUT = {
  '9x16': {
    width: 1080,
    height: 1920,
    metaKey: 'mobile' as const,
    // The UI card. Everything of substance sits between the 9:16 unsafe
    // zones (top 220 px, bottom 420 px).
    shot: { x: 90, y: 250, w: 900, h: 1010 },
    caption: { cy: 1392, size: 72, maxWidth: 960 },
    safe: { top: 220, bottom: 1500 },
    chipsY: 1190,
    code: { x: 60, y: 300, w: 960, font: 25.5 },
  },
  '16x9': {
    width: 1920,
    height: 1080,
    metaKey: 'desktop' as const,
    shot: { x: 260, y: 60, w: 1400, h: 720 },
    caption: { cy: 905, size: 58, maxWidth: 1500 },
    safe: { top: 0, bottom: 1080 },
    chipsY: 740,
    code: { x: 310, y: 90, w: 1300, font: 29 },
  },
};

export type Layout = (typeof LAYOUT)[Format];
