// The site's palette (frontend-react/src/index.css :root) and the frame every
// short shares.

export const WIDTH = 1080;
export const HEIGHT = 1920;
export const FPS = 30;

export const COLORS = {
  bg: '#07070b',
  surface: '#0d0d13',
  surface2: '#13131a',
  surface3: '#1c1c26',
  line: 'rgba(255, 255, 255, 0.10)',
  text: '#f0f0f5',
  muted: '#a1a1aa',
  faint: '#52525b',
  accent: '#f97316',
  accent2: '#ef4444',
  ok: '#34d399',
  night: '#0a0d1c',
} as const;

export const FONT_DISPLAY = 'Outfit';
export const FONT_MONO = 'JetBrains Mono';

// Shorts, Reels and TikTok draw their own UI over the bottom 20% and the right
// 12% of the frame, and a header over the top. No text goes there.
export const SAFE = {
  left: 64,
  top: 200,
  right: Math.floor(WIDTH * 0.88), // 950
  bottom: Math.floor(HEIGHT * 0.8), // 1536
} as const;

export const SAFE_WIDTH = SAFE.right - SAFE.left;
export const SAFE_HEIGHT = SAFE.bottom - SAFE.top;
// Cards and captions are centred on the safe area, not on the frame.
export const SAFE_CENTER_X = (SAFE.left + SAFE.right) / 2;
