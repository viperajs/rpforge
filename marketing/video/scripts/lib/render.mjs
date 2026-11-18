/**
 * Renders a short: both videos, its review stills, or single check frames.
 * The browser: REMOTION_BROWSER if set, else a Playwright headless shell under
 * /opt/pw-browsers when there is one, else the one Remotion downloads itself.
 */
import fs from 'node:fs';
import path from 'node:path';
import { bundle } from '@remotion/bundler';
import { renderMedia, renderStill, selectComposition } from '@remotion/renderer';
import { HERE } from './key.mjs';

function browser() {
  if (process.env.REMOTION_BROWSER) return process.env.REMOTION_BROWSER;
  const root = '/opt/pw-browsers';
  if (!fs.existsSync(root)) return null;
  for (const d of fs.readdirSync(root).filter(n => n.startsWith('chromium_headless_shell')).sort().reverse()) {
    const p = path.join(root, d, 'chrome-headless-shell-linux64', 'chrome-headless-shell');
    if (fs.existsSync(p)) return p;
  }
  return null;
}

/**
 * mode: 'all' (stills, then videos) | 'stills' | 'video' | 'at' (rest = seconds, optionally --wide).
 * videos: [[composition id, file in out/], ...] — the first is the vertical one the stills come from.
 * stills: () => [[name, seconds], ...]; stillsDir: where the stills and check frames go.
 */
export async function renderShort({ entry, videos, stills, stillsDir, mode = 'all', rest = [] }) {
  const browserExecutable = browser();
  const serveUrl = await bundle({ entryPoint: path.join(HERE, entry) });
  fs.mkdirSync(stillsDir, { recursive: true });
  const comp = {};
  const get = async id => (comp[id] ||= await selectComposition({ serveUrl, id, browserExecutable }));
  const still = async (t, file, c) => {
    await renderStill({ composition: c, serveUrl, output: file, frame: Math.min(c.durationInFrames - 1, Math.round(t * c.fps)), browserExecutable });
    console.log(`${path.relative(HERE, file)}  (${t.toFixed(2)} s)`);
  };
  if (mode === 'at') {
    const wide = rest.includes('--wide'), c = await get(videos[wide ? 1 : 0][0]);
    for (const s of rest.filter(x => x !== '--wide')) await still(+s, path.join(stillsDir, `check-${wide ? 'wide-' : ''}${s}.png`), c);
    return;
  }
  if (mode === 'all' || mode === 'stills') {
    const c = await get(videos[0][0]);
    for (const [name, t] of stills()) await still(t, path.join(stillsDir, `${name}.png`), c);
  }
  if (mode === 'all' || mode === 'video') {
    for (const [id, file] of videos) {
      const composition = await get(id);
      let last = -1;
      await renderMedia({
        composition, serveUrl, codec: 'h264', crf: 18, audioCodec: 'aac', audioBitrate: '192k',
        outputLocation: path.join(HERE, 'out', file), browserExecutable,
        onProgress: ({ progress }) => { const p = Math.floor(progress * 10); if (p !== last) { last = p; process.stdout.write(`${file} ${p * 10}%\n`); } },
      });
    }
  }
}
