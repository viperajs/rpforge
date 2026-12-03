// The site's three families, from public/fonts (see scripts/sync-assets.mjs).
import { loadFont } from '@remotion/fonts';
import { staticFile } from 'remotion';

const faces: [string, string, number[]][] = [
  ['Outfit', 'outfit', [500, 600, 700, 800, 900]],
  ['Inter', 'inter', [400, 500, 600, 700]],
  ['JetBrains Mono', 'jetbrains-mono', [400, 500, 700]],
];

let started: Promise<unknown> | null = null;
export function loadFonts(): Promise<unknown> {
  started ??= Promise.all(
    faces.flatMap(([family, file, weights]) =>
      weights.map((weight) =>
        loadFont({ family, url: staticFile(`fonts/${file}-latin-${weight}-normal.woff2`), weight: String(weight) }),
      ),
    ),
  );
  return started;
}
