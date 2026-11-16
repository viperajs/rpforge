import { loadFont } from '@remotion/fonts';
import { staticFile } from 'remotion';

// The site's three families (variable fonts, latin subset), served from public/fonts.
export const fontsReady = Promise.all([
  loadFont({ family: 'Outfit', url: staticFile('fonts/Outfit.woff2'), weight: '100 900' }),
  loadFont({ family: 'Inter', url: staticFile('fonts/Inter.woff2'), weight: '100 900' }),
  loadFont({ family: 'JetBrains Mono', url: staticFile('fonts/JetBrainsMono.woff2'), weight: '100 900' }),
]);
