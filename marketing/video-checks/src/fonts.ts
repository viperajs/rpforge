import {continueRender, delayRender, staticFile} from 'remotion';

// The site's three families (Outfit / Inter / JetBrains Mono), bundled from
// @fontsource so a render never depends on the network.
const FACES: Array<[string, string, string]> = [
  ['Outfit', 'outfit-latin-500-normal.woff2', '500'],
  ['Outfit', 'outfit-latin-600-normal.woff2', '600'],
  ['Outfit', 'outfit-latin-700-normal.woff2', '700'],
  ['Outfit', 'outfit-latin-800-normal.woff2', '800'],
  ['Inter', 'inter-latin-400-normal.woff2', '400'],
  ['Inter', 'inter-latin-500-normal.woff2', '500'],
  ['Inter', 'inter-latin-600-normal.woff2', '600'],
  ['JetBrains Mono', 'jetbrains-mono-latin-400-normal.woff2', '400'],
  ['JetBrains Mono', 'jetbrains-mono-latin-500-normal.woff2', '500'],
];

let loaded = false;

export const loadFonts = () => {
  if (loaded) return;
  loaded = true;
  const handle = delayRender('Loading fonts');
  Promise.all(
    FACES.map(([family, file, weight]) => {
      const face = new FontFace(family, `url(${staticFile(`fonts/${file}`)}) format('woff2')`, {weight});
      return face.load().then((f) => document.fonts.add(f));
    }),
  )
    .then(() => continueRender(handle))
    .catch((err) => {
      console.error(err);
      continueRender(handle);
    });
};
