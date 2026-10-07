// How the videos look. What they say is in config.ts.

export const VIDEO = {width: 1080, height: 1920, fps: 30};

/** Brand palette, from the pricing page. */
export const COLORS = {
  bg: '#0b0b0d',
  card: '#141417',
  cardRaised: '#1b1b20',
  border: '#2a2a2e',
  borderStrong: '#3a3a40',
  accent: '#f97316',
  accentLight: '#fdba74',
  accentSoft: 'rgba(249, 115, 22, 0.12)',
  accentLine: 'rgba(249, 115, 22, 0.5)',
  heading: '#ffffff',
  body: '#a1a1aa',
  subtle: '#71717a',
  faint: '#52525b',
  error: '#f87171',
};

export const FONTS = {
  display: "'Outfit', sans-serif",
  body: "'Inter', sans-serif",
  mono: "'JetBrains Mono', monospace",
};

/**
 * Where important content may go. Platform UI covers the top 15% and the
 * bottom 20% of a vertical video (and the right-hand action rail sits close
 * to the edge), so everything that must be read stays inside this box.
 */
export const SAFE = {
  top: Math.round(VIDEO.height * 0.15), // 288
  bottom: Math.round(VIDEO.height * 0.8), // 1536
  left: 96,
  right: VIDEO.width - 96, // 984
};
export const SAFE_WIDTH = SAFE.right - SAFE.left;
export const SAFE_HEIGHT = SAFE.bottom - SAFE.top;

/** Spring presets (Remotion spring() configs), measured at 30 fps. */
export const SPRINGS = {
  /** No overshoot, settles in ~23 frames. */
  smooth: {damping: 200},
  /** No overshoot, settles in ~10 frames. */
  quick: {damping: 200, stiffness: 300, mass: 0.5},
  /** ~1.5% overshoot, ~14 frames. */
  snappy: {damping: 18, stiffness: 180, mass: 0.7},
  /** ~17% overshoot, ~19 frames: for things that land hard. */
  slam: {damping: 14, stiffness: 260, mass: 0.8},
};
