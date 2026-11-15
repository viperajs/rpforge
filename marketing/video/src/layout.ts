import { useVideoConfig } from 'remotion';

/**
 * Where things go in each format. The art is drawn on a 1080×1080 stage
 * (origin at its centre) that each format places and scales; text keeps to
 * the platforms' safe areas.
 *
 * 9:16 (Reels, TikTok, Shorts): nothing above y=230 or below y=1440, and the
 * right 230 px stay clear of the action icons — so text is centred in
 * x 230..850 (620 px wide).
 * 16:9 (YouTube): text centred, clear of the bottom progress bar.
 */
export function useLayout() {
  const { width: W, height: H } = useVideoConfig();
  const portrait = H > W;
  return portrait
    ? { W, H, portrait, stage: { cx: 540, cy: 780, s: 1 }, chipY: 250, caption: { y: 1250, h: 190, w: 620 },
        brand: { markY: 470, wordY: 640, urlY: 772, cardY: 860 } }
    : { W, H, portrait, stage: { cx: 960, cy: 455, s: 0.74 }, chipY: 56, caption: { y: 850, h: 150, w: 1300 },
        brand: { markY: 150, wordY: 290, urlY: 404, cardY: 470 } };
}
export type Layout = ReturnType<typeof useLayout>;
