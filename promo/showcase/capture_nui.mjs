#!/usr/bin/env node
/**
 * Captures the generated rpf_mdt NUI being driven for real.
 *
 * The HTML/CSS/JS are loaded from generated/rpf_mdt/html/ exactly as they sit
 * on disk. Two things are supplied around them, both standing where FiveM's
 * CEF host stands and neither touching the resource:
 *   - GetParentResourceName(), which CEF defines as a global;
 *   - a route for https://rpf_mdt/<endpoint>, which CEF hands to the client
 *     Lua and we hand to nui_backend.py -> the generated server.lua.
 * The page background is painted with the RP Forge ground because there is no
 * game behind it here; nothing else about the rendering is changed.
 *
 *   node promo/showcase/capture_nui.mjs [outfile]
 */
import { chromium } from 'playwright-core';
import ffmpegPath from 'ffmpeg-static';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { pathToFileURL } from 'node:url';
import fs from 'node:fs/promises';

const OUT = process.argv[2] || '/home/user/rpforge/promo/showcase/nui-capture.mp4';
const HTML = '/home/user/rpforge/generated/rpf_mdt/html/index.html';
const BACKEND = 'http://127.0.0.1:8799/';
const FPS = 30;

const browser = await chromium.launch({
  executablePath: '/opt/pw-browsers/chromium',
  args: ['--hide-scrollbars', '--font-render-hinting=none', '--force-device-scale-factor=1'],
});
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });

await page.addInitScript(() => { window.GetParentResourceName = () => 'rpf_mdt'; });
await page.route('https://rpf_mdt/*', async (route, req) => {
  const endpoint = new URL(req.url()).pathname.replace(/^\//, '');
  const r = await fetch(BACKEND + endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: req.postData() || '{}',
  });
  await route.fulfill({ status: r.status, contentType: 'application/json', body: await r.text() });
});

await page.goto(pathToFileURL(HTML).href, { waitUntil: 'load' });
await page.addStyleTag({ content: 'html,body{background:#07070b;margin:0;}' });

const ff = spawn(ffmpegPath, [
  '-y', '-f', 'image2pipe', '-framerate', String(FPS), '-i', 'pipe:0',
  '-c:v', 'libx264', '-preset', 'slow', '-crf', '20', '-pix_fmt', 'yuv420p',
  '-movflags', '+faststart', OUT,
], { stdio: ['pipe', 'ignore', 'inherit'] });
const done = once(ff, 'close');

let frames = 0;
/* Beat timings are recorded as the capture is made and written alongside it, so
   the video's captions are derived from the footage instead of hand-timed
   against it — which is how they drifted the first time. */
const marks = [];
const mark = name => marks.push({ name, frame: frames, t: +(frames / FPS).toFixed(3) });
/** Grab n frames at ~FPS, letting the page's own CSS animations advance. */
async function cap(n) {
  for (let i = 0; i < n; i++) {
    const png = await page.screenshot({ type: 'png' });
    if (!ff.stdin.write(png)) await once(ff.stdin, 'drain');
    frames++;
  }
}
/** Type into a field the way a person does, capturing as it goes. */
async function type(sel, text) {
  await page.click(sel);
  for (const ch of text) {
    await page.type(sel, ch, { delay: 0 });
    await cap(2);
  }
}

// ── choreography ────────────────────────────────────────────────────────────
await cap(12);
await page.evaluate(() => window.postMessage({ action: 'open' }, '*'));
await cap(24);                                    // the overlay's own fade-in

// 1 · citizen search
mark('citizens');
await type('#citizenQuery', 'Mendoza');
await cap(10);
await page.click('#citizenSearch');
await cap(60);                                    // real query + card stagger

// 2 · plate lookup, deliberately untidy input
mark('vehicles');
await page.click('.tab[data-tab="vehicles"]');
await cap(18);
await type('#vehicleQuery', '  47ktz881  ');
await cap(10);
await page.click('#vehicleSearch');
await cap(66);

// 3 · warrants: list, then actually serve one
mark('warrants');
await page.click('.tab[data-tab="warrants"]');
await cap(60);
const serve = page.locator('#warrantList .serve').first();
await serve.click();
await cap(70);                                    // real UPDATE, then the list reloads

// 4 · file a report and watch it come back from the database
mark('reports');
await page.click('.tab[data-tab="reports"]');
await cap(30);
await type('#reportTitle', 'Stolen vehicle recovered - 47KTZ881');
await type('#reportInvolved', 'Marcus Mendoza');
await type('#reportCharges', 'GTA, possession');
await type('#reportDesc', 'Sultan RS recovered on Popular St. Towed to impound.');
await cap(12);
await page.click('#reportSubmit');
await cap(80);

ff.stdin.end();
const [code] = await done;
await browser.close();
if (code !== 0) throw new Error('ffmpeg exited ' + code);

await fs.writeFile(OUT.replace(/\.mp4$/, '-marks.json'),
  JSON.stringify({ fps: FPS, frames, duration: +(frames / FPS).toFixed(3), marks }, null, 2));
console.log(`captured ${frames} frames (${(frames / FPS).toFixed(1)}s) -> ${OUT}`);
for (const m of marks) console.log(`  ${m.name.padEnd(9)} @ ${m.t}s`);
