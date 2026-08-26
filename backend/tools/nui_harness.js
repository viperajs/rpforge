/* Drives a generated resource's NUI in Chromium — the same engine FiveM's NUI
   runs on — so the interface can be exercised and recorded without the game.
   Stubs the FiveM-side globals the page expects and captures the NUI callbacks
   the page posts back, which is how we learn whether it actually works.

   usage: node nui_harness.js <resourceDir> [--video <dir>] */
const { chromium } = require('playwright');
const path = require('path');

const RESOURCE = 'rpf_test';

async function launch(videoDir) {
  const browser = await chromium.launch({
    executablePath: '/opt/pw-browsers/chromium-1194/chrome-linux/chrome',
  });
  const ctx = await browser.newContext({
    viewport: { width: 1600, height: 900 },
    ...(videoDir ? { recordVideo: { dir: videoDir, size: { width: 1600, height: 900 } } } : {}),
  });
  return { browser, ctx };
}

/** Everything FiveM injects into an NUI page that a plain browser lacks. */
async function stubFiveM(page, callbacks) {
  await page.addInitScript(res => {
    window.GetParentResourceName = () => res;
    window.__nuiCalls = [];
    const realFetch = window.fetch;
    window.fetch = (url, opts) => {
      if (typeof url === 'string' && url.includes(`/${res}/`) === false && url.startsWith('https://')) {
        // NUI callbacks are https://<resource>/<cb>
      }
      if (typeof url === 'string' && url.startsWith('https://')) {
        let body = null;
        try { body = JSON.parse(opts && opts.body); } catch (e) { body = opts && opts.body; }
        window.__nuiCalls.push({ cb: url.split('/').pop(), body });
        return Promise.resolve(new Response('{}', { status: 200 }));
      }
      return realFetch(url, opts);
    };
  }, RESOURCE);
  page.on('pageerror', e => callbacks.errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') callbacks.errors.push(m.text()); });
}

module.exports = { launch, stubFiveM, RESOURCE };

if (require.main === module) {
  (async () => {
    const dir = process.argv[2];
    const vi = process.argv.indexOf('--video');
    const videoDir = vi > -1 ? process.argv[vi + 1] : null;
    const { browser, ctx } = await launch(videoDir);
    const page = await ctx.newPage();
    const state = { errors: [] };
    await stubFiveM(page, state);
    await page.goto('file://' + path.resolve(dir, 'html/index.html'));
    await page.waitForTimeout(800);
    console.log(JSON.stringify({ loaded: true, errors: state.errors }, null, 2));
    await ctx.close(); await browser.close();
  })();
}
