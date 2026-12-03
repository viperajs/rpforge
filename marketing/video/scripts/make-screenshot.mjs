// Renders data/screenshot/shop.html to public/img/shop-screenshot.jpg (the
// shop panel and 8 px of the game behind it) and writes its size to
// src/data/screenshot.json, which the chapter's thumbnail caption is made from.
//   node scripts/make-screenshot.mjs
import { createRequire } from 'node:module';
import { statSync, writeFileSync } from 'node:fs';

// The pre-installed Playwright is found by require (NODE_PATH), not by import.
const { chromium } = createRequire(import.meta.url)('playwright');
const here = new URL('..', import.meta.url).pathname;
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1 });
await page.goto(`file://${here}data/screenshot/shop.html`);
const box = await page.locator('.shop').boundingBox();
const out = `${here}public/img/shop-screenshot.jpg`;
const pad = 8;
await page.screenshot({ path: out, type: 'jpeg', quality: 90, clip: { x: box.x - pad, y: box.y - pad, width: box.width + 2 * pad, height: box.height + 2 * pad } });
await browser.close();
const info = { file: 'img/shop-screenshot.jpg', width: Math.round(box.width + 2 * pad), height: Math.round(box.height + 2 * pad), bytes: statSync(out).size };
writeFileSync(`${here}src/data/screenshot.json`, JSON.stringify(info, null, 1) + '\n');
console.log(info);
