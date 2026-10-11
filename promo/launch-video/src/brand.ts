/**
 * Brand tokens, matched to the pricing page. Sizes are in video pixels
 * (1080 wide), so the web's 1px hairline is 2px here — at phone size a 1px
 * line in a 1080p frame disappears.
 */
export const C = {
  bg: '#0b0b0d',
  card: '#141417',
  cardRaised: '#18181c',
  border: '#2a2a2e',
  borderStrong: '#3a3a40',
  accent: '#f97316',
  accentPressed: '#ea580c',
  accentSoft: 'rgba(249, 115, 22, 0.10)',
  accentLine: 'rgba(249, 115, 22, 0.55)',
  peach: '#fdba74',
  white: '#ffffff',
  body: '#a1a1aa',
  subtle: '#71717a',
  faint: '#52525b',
} as const;

export const FONT = {
  display: "'Outfit', system-ui, sans-serif",
  body: "'Inter', system-ui, sans-serif",
  mono: "'JetBrains Mono', ui-monospace, monospace",
} as const;

// The logo's own horizontal ramp, sampled from promo/logo/mark.png.
export const MARK_GRADIENT = ['#e54b1a', '#f99419'] as const;

export const VIDEO = {
  width: 1080,
  height: 1920,
  fps: 30,
  durationInFrames: 450,
} as const;

/**
 * Platform-safe area: Shorts/TikTok/Reels cover the top 15% (header) and the
 * bottom 20% (caption, buttons). Key text stays between these lines, and
 * clear of the right-hand button rail.
 */
export const SAFE = {
  top: Math.round(VIDEO.height * 0.15), // 288
  bottom: Math.round(VIDEO.height * 0.8), // 1536
  left: 84,
  right: VIDEO.width - 108, // 972
} as const;
export const SAFE_CENTER_Y = (SAFE.top + SAFE.bottom) / 2; // 912

/**
 * The like / comment / share rail on TikTok, Reels and Shorts sits on the
 * right edge of the lower-middle frame. Key text below RAIL.top ends left of
 * RAIL.left.
 */
export const RAIL = {left: 904, top: 860} as const;
