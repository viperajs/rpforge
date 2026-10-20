import { useVideoConfig } from "remotion";

/** The one switch between the two formats. Vertical keeps everything out of
 *  the bottom ~22% and the right rail, where Shorts/TikTok/Reels draw their UI. */
export const useLayout = () => {
  const { width, height } = useVideoConfig();
  const vertical = height > width;
  return { vertical, width, height };
};
