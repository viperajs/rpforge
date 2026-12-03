// The site's three families, from @fontsource (no network at render time).
import '@fontsource/outfit/400.css';
import '@fontsource/outfit/500.css';
import '@fontsource/outfit/600.css';
import '@fontsource/outfit/700.css';
import '@fontsource/outfit/800.css';
import '@fontsource/outfit/900.css';
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/700.css';
import '@fontsource/jetbrains-mono/400.css';
import '@fontsource/jetbrains-mono/500.css';
import '@fontsource/jetbrains-mono/700.css';
import { continueRender, delayRender } from 'remotion';

const faces = [
  '400 16px Outfit', '500 16px Outfit', '600 16px Outfit', '700 16px Outfit', '800 16px Outfit', '900 16px Outfit',
  '400 16px Inter', '500 16px Inter', '600 16px Inter', '700 16px Inter',
  '400 16px "JetBrains Mono"', '500 16px "JetBrains Mono"', '700 16px "JetBrains Mono"',
];

// Every frame waits until the faces are in, so no frame is drawn in a fallback.
const handle = delayRender('Loading fonts');
Promise.all(faces.map((f) => document.fonts.load(f)))
  .then(() => document.fonts.ready)
  .then(() => continueRender(handle))
  .catch((e) => { console.error(e); continueRender(handle); });
