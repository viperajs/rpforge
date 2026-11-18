/**
 * The ad's look: the site's palette (near-black, orange → red heat) plus a
 * cold steel-blue for the "waiting" act and two fringe colours for the glitch.
 * Headlines are Barlow Condensed Black Italic; the wordmark, UI and code keep
 * the site's own families.
 */
import { loadFont } from '@remotion/fonts';
import { staticFile, useVideoConfig } from 'remotion';
import { C, FONT } from '../brand';
import { fontsReady } from '../fonts';

export const K = {
  bg: C.bg, ink: C.text, orange: C.accent, red: C.accent2, amber: '#ffb347', ok: C.ok,
  ice: '#b9d2f2', steel: '#5d7da8', navy: '#0a1322', cold: '#050a14',
  cyan: '#27d9f5', magenta: '#ff2d6f',
  surface: C.surface2, surface2: C.surface3, muted: C.muted, subtle: C.subtle,
};
export const HEAT = 'linear-gradient(120deg, #ffc46b 0%, #f97316 42%, #ef4444 100%)';
export const FROST = 'linear-gradient(180deg, #ffffff 0%, #b9d2f2 55%, #6f93c4 100%)';
export const F = { head: "'Barlow Condensed', 'Outfit', sans-serif", brand: FONT.display, ui: FONT.sans, mono: FONT.mono };

const barlow = (file: string, weight: string, style: 'normal' | 'italic') =>
  loadFont({ family: 'Barlow Condensed', url: staticFile(`whywait/fonts/${file}`), weight, style });
/** Every family the ad sets type in; the frame waits for it (fitted text is measured). */
export const adFontsReady = Promise.all([
  fontsReady,
  barlow('BarlowCondensed-BlackItalic.woff2', '900', 'italic'),
  barlow('BarlowCondensed-BoldItalic.woff2', '700', 'italic'),
  barlow('BarlowCondensed-SemiBold.woff2', '600', 'normal'),
]);

/**
 * The frame and its safe area. 9:16 (Reels, TikTok, Shorts): type stays in
 * x 160..920, y 240..1430, clear of the right-hand icons and the bottom
 * caption bar. 16:9: a centred column clear of the progress bar. `cy` is the
 * middle of the safe area, where a shot's centre of gravity sits.
 */
export function useBox() {
  const { width: W, height: H } = useVideoConfig();
  const portrait = H > W;
  const safe = portrait ? { x: 160, y: 240, w: 760, h: 1190 } : { x: 260, y: 80, w: 1400, h: 900 };
  return { W, H, portrait, safe, cy: safe.y + safe.h / 2 };
}
