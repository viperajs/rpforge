import '@fontsource/montserrat/700.css';
import '@fontsource/montserrat/800.css';
import '@fontsource/montserrat/900.css';
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/700.css';
import '@fontsource/jetbrains-mono/400.css';
import '@fontsource/jetbrains-mono/600.css';
import { continueRender, delayRender } from 'remotion';

export const C = {
  bg: '#05060b',
  panel: 'rgba(13, 16, 30, 0.92)',
  line: 'rgba(255, 255, 255, 0.09)',
  text: '#f2f4ff',
  muted: '#8b93b6',
  // Theirs
  red: '#ff3b4e',
  redSoft: 'rgba(255, 59, 78, 0.14)',
  // Ours: the heist UI's own stage cyan and accent blue
  cyan: '#19c8ff',
  cyanSoft: 'rgba(25, 200, 255, 0.14)',
  blue: '#2e4bff',
  lime: '#a3ff12',
};

export const F = {
  display: "'Montserrat', 'Inter', sans-serif",
  ui: "'Inter', sans-serif",
  mono: "'JetBrains Mono', monospace",
};

// Nothing renders until every face is loaded, so no frame falls back to another font.
const faces = ['700 64px Montserrat', '800 64px Montserrat', '900 64px Montserrat', '400 32px Inter', '500 32px Inter',
  '600 32px Inter', '700 32px Inter', '400 24px "JetBrains Mono"', '600 24px "JetBrains Mono"'];
const waiting = delayRender('fonts');
Promise.all(faces.map((f) => document.fonts.load(f))).then(() => continueRender(waiting));
