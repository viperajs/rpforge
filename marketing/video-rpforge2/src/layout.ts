import {useVideoConfig} from 'remotion';

/** The box every scene keeps its text inside. Reels reserves the top 250px and
 *  bottom 350px for the platform's own UI; we add a little breathing room on
 *  top of that. */
export const useLayout = () => {
  const {width, height} = useVideoConfig();
  const vertical = height > width;
  const top = vertical ? 290 : 72;
  const bottom = vertical ? 390 : 72;
  const side = vertical ? 60 : 64;
  return {
    vertical,
    width,
    height,
    top,
    bottom,
    side,
    innerW: width - side * 2,
    innerH: height - top - bottom,
  };
};
