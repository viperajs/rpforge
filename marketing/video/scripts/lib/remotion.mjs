// One bundle and one browser for every script that renders. The browser is
// CHROME_HEADLESS_SHELL when it is set, else the headless shell a Playwright
// image already has; with neither, Remotion fetches its own on the first run.
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { bundle } from '@remotion/bundler';
import { selectComposition } from '@remotion/renderer';
import { ROOT, paths } from './env.mjs';

export const COMPOSITION = 'UnawareShort15';

const CANDIDATES = [
  process.env.CHROME_HEADLESS_SHELL,
  '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell',
];
export const browserExecutable = CANDIDATES.find((p) => p && existsSync(p)) ?? null;
export const chromiumOptions = { gl: 'swangle', enableMultiProcessOnLinux: true };

export async function open(inputProps = {}) {
  const serveUrl = await bundle({
    entryPoint: join(ROOT, 'src', 'index.ts'),
    publicDir: paths.public,
    outDir: join(paths.work, 'bundle'),
  });
  const composition = await selectComposition({ serveUrl, id: COMPOSITION, inputProps, browserExecutable, chromiumOptions });
  return { serveUrl, composition };
}
