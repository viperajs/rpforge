// Copies what the composition loads with staticFile(): the three brand fonts
// (the same families frontend-react uses, from @fontsource, SIL OFL 1.1) and the
// logo mark. Generated, so public/fonts and public/brand are not committed.
import { copyFileSync, existsSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { REPO, ROOT, paths } from './lib/env.mjs';

const fonts = {
  outfit: [500, 600, 700, 800, 900],
  inter: [400, 500, 600, 700],
  'jetbrains-mono': [400, 500, 700],
};

const fontDir = join(paths.public, 'fonts');
mkdirSync(fontDir, { recursive: true });
let n = 0;
for (const [family, weights] of Object.entries(fonts)) {
  for (const weight of weights) {
    const name = `${family}-latin-${weight}-normal.woff2`;
    const from = join(ROOT, 'node_modules', '@fontsource', family, 'files', name);
    if (!existsSync(from)) {
      console.error(`assets: ${name} is missing — run npm install in marketing/video first.`);
      process.exit(1);
    }
    copyFileSync(from, join(fontDir, name));
    n++;
  }
}

const brandDir = join(paths.public, 'brand');
mkdirSync(brandDir, { recursive: true });
const mark = join(REPO, 'promo', 'logo', 'mark.png');
if (!existsSync(mark)) {
  console.error('assets: promo/logo/mark.png is missing.');
  process.exit(1);
}
copyFileSync(mark, join(brandDir, 'mark.png'));
console.log(`assets: ${n} font files and the logo mark copied to public/`);
