// Fonts come from npm (@fontsource, SIL Open Font License), so a render needs
// no network. loadFont() holds the render until each face is ready.
import {loadFont} from '@remotion/fonts';
import outfit500 from '@fontsource/outfit/files/outfit-latin-500-normal.woff2';
import outfit700 from '@fontsource/outfit/files/outfit-latin-700-normal.woff2';
import outfit800 from '@fontsource/outfit/files/outfit-latin-800-normal.woff2';
import outfit900 from '@fontsource/outfit/files/outfit-latin-900-normal.woff2';
import mono500 from '@fontsource/jetbrains-mono/files/jetbrains-mono-latin-500-normal.woff2';
import mono700 from '@fontsource/jetbrains-mono/files/jetbrains-mono-latin-700-normal.woff2';
import {FONT_DISPLAY, FONT_MONO} from './theme';

const faces: Array<[family: string, url: string, weight: string]> = [
  [FONT_DISPLAY, outfit500, '500'],
  [FONT_DISPLAY, outfit700, '700'],
  [FONT_DISPLAY, outfit800, '800'],
  [FONT_DISPLAY, outfit900, '900'],
  [FONT_MONO, mono500, '500'],
  [FONT_MONO, mono700, '700'],
];

let started = false;

export const loadFonts = (): void => {
  if (started || typeof document === 'undefined') return;
  started = true;
  for (const [family, url, weight] of faces) {
    void loadFont({family, url, weight, format: 'woff2'});
  }
};
