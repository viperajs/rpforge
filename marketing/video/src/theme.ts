// The site's own tokens, copied from frontend-react (tailwind.config.ts and the
// :root block of src/index.css). Change them there first.
export const C = {
  bg: '#07070b',
  surface: '#0d0d13',
  surface2: '#13131a',
  surface3: '#1c1c26',
  line: 'rgba(255,255,255,0.07)',
  lineStrong: 'rgba(255,255,255,0.12)',
  text: '#f0f0f5',
  muted: '#a1a1aa',
  subtle: '#71717a',
  faint: '#52525b',
  accent: '#f97316',
  accentHover: '#ea580c',
  accentSoft: 'rgba(249,115,22,0.1)',
  accentLine: 'rgba(249,115,22,0.45)',
  accent2: '#ef4444',
  ok: '#34d399',
  warn: '#fbbf24',
  info: '#60a5fa',
  esx: '#60a5fa',
  qbcore: '#34d399',
  qbox: '#fbbf24',
  standalone: '#a78bfa',
  codeBg: '#111827',
  codeHead: '#0f172a',
  composer: '#101017',
} as const;

export const GRADIENT = 'linear-gradient(135deg, #f97316 0%, #ef4444 100%)';
export const SHADOW_FRAME =
  '0 0 0 1px rgba(255,255,255,0.03), 0 48px 120px -52px rgba(249,115,22,0.5), 0 30px 70px -30px rgba(0,0,0,0.9)';

export const F = {
  display: "'Outfit', system-ui, sans-serif",
  sans: "'Inter', system-ui, sans-serif",
  mono: "'JetBrains Mono', ui-monospace, monospace",
} as const;

// The frame, and what TikTok / Reels draw over it.
export const W = 1080;
export const H = 1920;
export const FPS = 30;
export const FRAMES = 450;
export const SAFE_TOP = 220;
export const SAFE_BOTTOM = H - 380;

/** One CSS pixel of the site is this many video pixels: the UI is rebuilt at
 * the site's own sizes and scaled as a whole. */
export const K = 2.4;
export const CARD_X = 60;
export const CARD_W = W - CARD_X * 2;
export const CARD_Y = 470;
