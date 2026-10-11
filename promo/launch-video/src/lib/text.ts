import {useEffect, useState} from 'react';
import {continueRender, delayRender} from 'remotion';
import {fontsLoaded} from '../fonts';

let ctx: CanvasRenderingContext2D | null = null;

/** Advance width of `text` in a CSS font shorthand, e.g. "700 34px Outfit". */
export const measure = (text: string, font: string, letterSpacingEm = 0) => {
  ctx ??= document.createElement('canvas').getContext('2d');
  if (!ctx) return 0;
  ctx.font = font;
  const size = parseFloat(font.match(/(\d+(?:\.\d+)?)px/)?.[1] ?? '16');
  return ctx.measureText(text).width + letterSpacingEm * size * text.length;
};

/**
 * True once the brand fonts are in. Layout that depends on text widths waits
 * for this, and the frame is held until it is ready.
 */
export const useFontsReady = () => {
  const [ready, setReady] = useState(false);
  const [handle] = useState(() => delayRender('Measuring text with the brand fonts'));
  useEffect(() => {
    let live = true;
    fontsLoaded.then(() => {
      if (live) setReady(true);
      continueRender(handle);
    });
    return () => {
      live = false;
    };
  }, [handle]);
  return ready;
};
