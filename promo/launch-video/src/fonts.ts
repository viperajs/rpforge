import {loadFont} from '@remotion/fonts';
import inter from '@fontsource-variable/inter/files/inter-latin-wght-normal.woff2';
import mono from '@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2';
import outfit from '@fontsource-variable/outfit/files/outfit-latin-wght-normal.woff2';

// Variable fonts, bundled from npm — no network at render time. loadFont
// holds every frame until its face is ready.
export const fontsLoaded = Promise.all([
  loadFont({family: 'Outfit', url: outfit, weight: '100 900'}),
  loadFont({family: 'Inter', url: inter, weight: '100 900'}),
  loadFont({family: 'JetBrains Mono', url: mono, weight: '100 800'}),
]);
