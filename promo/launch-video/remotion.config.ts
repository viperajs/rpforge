import fs from 'node:fs';
import path from 'node:path';
import {Config} from '@remotion/cli/config';

// Lossless intermediate frames: JPEG smears the 2px card borders and the
// orange-on-near-black edges before H.264 even sees them.
Config.setVideoImageFormat('png');
Config.setCodec('h264');
Config.setCrf(15);
Config.setPixelFormat('yuv420p');
Config.setColorSpace('bt709');
Config.setOverwriteOutput(true);

// Remotion downloads its own Chrome Headless Shell unless told otherwise.
// Where that download is blocked but Playwright's browsers are installed
// (CI, cloud containers), use Playwright's headless shell instead.
const fromEnv = process.env.REMOTION_BROWSER_EXECUTABLE;
const playwright = process.env.PLAYWRIGHT_BROWSERS_PATH;
const findPlaywrightShell = (): string | null => {
  if (!playwright || !fs.existsSync(playwright)) return null;
  const dir = fs
    .readdirSync(playwright)
    .filter((d) => d.startsWith('chromium_headless_shell-'))
    .sort()
    .pop();
  const exe = dir && path.join(playwright, dir, 'chrome-linux', 'headless_shell');
  return exe && fs.existsSync(exe) ? exe : null;
};
const browser = fromEnv ?? findPlaywrightShell();
if (browser) Config.setBrowserExecutable(browser);
