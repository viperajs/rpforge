// The two cuts' sizes and the room the platforms leave clear.
export const FPS = 30;

export const SIZES = {
  portrait: { width: 1080, height: 1920 },
  landscape: { width: 1920, height: 1080 },
} as const;

/** 9:16: the top 220 px and the bottom 380 px stay clear of anything that matters. */
export const SAFE = {
  portrait: { top: 220, bottom: 380, side: 60 },
  landscape: { top: 60, bottom: 60, side: 90 },
} as const;

/** Longest caption line, in characters. */
export const CAPTION_CHARS = { portrait: 18, landscape: 30 } as const;
