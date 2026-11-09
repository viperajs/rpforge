// Real-UI footage for the Script Checker promo.
//
// Drives the live page with Playwright at deviceScaleFactor 3 and writes PNGs
// plus a meta.json of element rectangles (in screenshot pixels) that the
// compositions zoom onto. Nothing here is a mockup: every pixel comes from
// the page, and the result shots come from the real backend's checks.
//
//   BASE_URL=http://127.0.0.1:5500 node scripts/screenshots.mjs
//
// The production site is used when BASE_URL names it; otherwise run the
// backend (port 8000) and `npm run dev` in frontend-react first.

import { chromium } from 'playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync, existsSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const outDir = join(root, 'public', 'shots');
const BASE = (process.env.BASE_URL || 'http://127.0.0.1:5500').replace(/\/$/, '');
const PAGE = `${BASE}/fivem-script-checker`;
const SCALE = 3;

// The broken resource the video pastes in. Three mistakes, one per rule the
// script names: game 'gtav', io.open in a client script, a text field with no
// SetNuiFocus. Short enough to read on a phone.
export const DEMO_FILES = [
  {
    name: 'fxmanifest.lua',
    content: [
      "fx_version 'cerulean'",
      "game 'gtav'",
      '',
      "client_script 'client/main.lua'",
      "ui_page 'html/index.html'",
      "files { 'html/index.html' }",
      '',
    ].join('\n'),
  },
  {
    name: 'client/main.lua',
    content: [
      "local settings = io.open('settings.json', 'r')",
      '',
      "RegisterCommand('shop', function()",
      "    SendNUIMessage({ action = 'open' })",
      'end)',
      '',
    ].join('\n'),
  },
  {
    name: 'html/index.html',
    content: [
      '<div id="shop">',
      '  <input id="search" type="text" placeholder="Search items">',
      '</div>',
      '',
    ].join('\n'),
  },
];

const VIEWPORTS = {
  mobile: { width: 430, height: 932 },
  desktop: { width: 1440, height: 900 },
};

function cleanZip() {
  // The repo's clean NUI fixture (0 errors in test_script_checker) zipped as a
  // resource folder, the way a user would zip it.
  const fixture = resolve(root, '..', '..', 'backend', 'tests', 'fixtures', 'ui', 'corner-shop');
  const zipPath = join(outDir, 'corner-shop.zip');
  if (existsSync(zipPath)) rmSync(zipPath);
  execFileSync('zip', ['-qr', zipPath, 'corner-shop'], { cwd: dirname(fixture) });
  return zipPath;
}

const px = (box) => box && {
  x: Math.round(box.x * SCALE), y: Math.round(box.y * SCALE),
  w: Math.round(box.width * SCALE), h: Math.round(box.height * SCALE),
};

async function box(locator) {
  const b = await locator.boundingBox();
  return px(b);
}

/** Where a word sits inside a textarea, measured with the textarea's own font. */
async function wordInTextarea(page, textarea, lineIndex, before, word) {
  const b = await textarea.evaluate((el, { lineIndex, before, word }) => {
    const cs = getComputedStyle(el);
    const canvas = document.createElement('canvas').getContext('2d');
    canvas.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const r = el.getBoundingClientRect();
    const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.5;
    const x = r.left + parseFloat(cs.paddingLeft) + parseFloat(cs.borderLeftWidth) + canvas.measureText(before).width;
    const y = r.top + parseFloat(cs.paddingTop) + parseFloat(cs.borderTopWidth) + lineIndex * lh - el.scrollTop;
    return { x, y, width: canvas.measureText(word).width, height: lh };
  }, { lineIndex, before, word });
  return px(b);
}

async function shoot(page, name, opts = {}) {
  const file = join(outDir, `${name}.png`);
  await page.screenshot({ path: file, ...opts });
  return `shots/${name}.png`;
}

async function captureViewport(browser, kind) {
  const vp = VIEWPORTS[kind];
  const context = await browser.newContext({
    viewport: vp,
    deviceScaleFactor: SCALE,
    colorScheme: 'dark',
    reducedMotion: 'reduce',
    isMobile: kind === 'mobile',
    hasTouch: kind === 'mobile',
  });
  const page = await context.newPage();
  const meta = { viewport: { w: vp.width * SCALE, h: vp.height * SCALE }, scale: SCALE, shots: {} };

  await page.goto(PAGE, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(400);

  // 1. Empty page.
  meta.shots.empty = { file: await shoot(page, `${kind}-empty`) };
  meta.shots.empty.title = await box(page.locator('h1'));
  meta.shots.empty.check = await box(page.getByRole('button', { name: /check it/i }));

  // 2. The broken resource pasted in.
  const rows = DEMO_FILES;
  await page.getByRole('button', { name: /add a file/i }).click();
  for (let i = 0; i < rows.length; i++) {
    await page.getByLabel(`File ${i + 1} path`).fill(rows[i].name);
    await page.getByLabel(`File ${i + 1} contents`).fill(rows[i].content);
  }
  const toolSection = page.locator('section[aria-labelledby="checker-tool"]');
  await toolSection.evaluate((el) => el.scrollIntoView({ block: 'start' }));
  await page.evaluate(() => window.scrollBy(0, -72));
  await page.waitForTimeout(250);
  const manifestBox = page.getByLabel('File 1 contents');
  meta.shots.pasted = { file: await shoot(page, `${kind}-pasted`) };
  meta.shots.pasted.manifest = await box(manifestBox);
  meta.shots.pasted.gtav = await wordInTextarea(page, manifestBox, 1, "game '", 'gtav');
  meta.shots.pasted.gameLine = await wordInTextarea(page, manifestBox, 1, '', "game 'gtav'");
  meta.shots.pasted.ioLine = await wordInTextarea(page, page.getByLabel('File 2 contents'), 0, '', "local settings = io.open('settings.json', 'r')");
  meta.shots.pasted.ioOpen = await wordInTextarea(page, page.getByLabel('File 2 contents'), 0, 'local settings = ', 'io.open');
  meta.shots.pasted.inputLine = await wordInTextarea(page, page.getByLabel('File 3 contents'), 1, '', '  <input id="search" type="text" placeholder="Search items">');
  meta.shots.pasted.inputTag = await wordInTextarea(page, page.getByLabel('File 3 contents'), 1, '  ', '<input');
  meta.shots.pasted.textareaFont = await manifestBox.evaluate((el) => { const cs = getComputedStyle(el); return { family: cs.fontFamily, size: parseFloat(cs.fontSize), weight: cs.fontWeight, lineHeight: parseFloat(cs.lineHeight), color: cs.color, background: cs.backgroundColor }; });
  meta.shots.pasted.check = await box(page.getByRole('button', { name: /check it/i }));

  // The lower two files (the io.open line and the text field) in view, for
  // the second and third mistake beats; a phone's viewport does not hold all three.
  const htmlBox = page.getByLabel('File 3 contents');
  await htmlBox.evaluate((el) => el.scrollIntoView({ block: 'end' }));
  await page.evaluate(() => window.scrollBy(0, 24));
  await page.waitForTimeout(250);
  meta.shots.pastedTail = { file: await shoot(page, `${kind}-pasted-tail`) };
  meta.shots.pastedTail.ioLine = await wordInTextarea(page, page.getByLabel('File 2 contents'), 0, '', "local settings = io.open('settings.json', 'r')");
  meta.shots.pastedTail.ioOpen = await wordInTextarea(page, page.getByLabel('File 2 contents'), 0, 'local settings = ', 'io.open');
  meta.shots.pastedTail.inputLine = await wordInTextarea(page, htmlBox, 1, '', '  <input id="search" type="text" placeholder="Search items">');
  meta.shots.pastedTail.inputTag = await wordInTextarea(page, htmlBox, 1, '  ', '<input');

  // The Check button alone, for the click beat.
  const checkBtn = page.getByRole('button', { name: /check it/i });
  await checkBtn.evaluate((el) => el.scrollIntoView({ block: 'center' }));
  await page.waitForTimeout(200);
  meta.shots.checkButton = { file: await shoot(page, `${kind}-check-button`), check: await box(checkBtn) };

  // 3. The result with the three errors.
  await checkBtn.click();
  const result = page.locator('section[aria-labelledby="checker-result"]');
  await result.waitFor();
  await page.waitForTimeout(900); // the page's smooth scroll to the result
  await result.evaluate((el) => el.scrollIntoView({ block: 'start' }));
  await page.evaluate(() => window.scrollBy(0, -72));
  await page.waitForTimeout(300);
  meta.shots.results = { file: await shoot(page, `${kind}-results`) };
  meta.shots.results.summary = await box(result.locator('.status-pill').first());
  meta.shots.results.framework = await box(result.locator('.chip').first());
  meta.shots.results.storedNote = await box(page.getByText('Nothing you paste or upload is stored.'));
  const findings = result.locator('li');
  meta.shots.results.findings = [];
  for (let i = 0; i < await findings.count(); i++) {
    const li = findings.nth(i);
    const rule = (await li.locator('.mono').nth(1).textContent())?.trim();
    const where = (await li.locator('.mono').nth(0).textContent())?.trim();
    meta.shots.results.findings.push({ rule, where, box: await box(li), ruleBox: await box(li.locator('.mono').nth(1)), whereBox: await box(li.locator('.mono').nth(0)) });
  }
  const resultCard = result.locator('.card').first();
  const cardBox = await box(resultCard);
  meta.shots.resultsCard = { file: await shoot(page, `${kind}-results-card`, { clip: await resultCard.boundingBox().then((b) => ({ x: b.x, y: Math.max(0, b.y), width: b.width, height: Math.min(b.height, vp.height - Math.max(0, b.y)) })) }), card: cardBox };
  // Full result card as its own image (may be taller than the viewport).
  meta.shots.resultsFull = { file: `shots/${kind}-results-full.png` };
  await resultCard.screenshot({ path: join(outDir, `${kind}-results-full.png`) });
  {
    const cb = await resultCard.boundingBox();
    const rel = (b) => b && { x: Math.round((b.x) - cb.x * SCALE), y: Math.round(b.y - cb.y * SCALE), w: b.w, h: b.h };
    meta.shots.resultsFull.findings = meta.shots.results.findings.map((f) => ({ ...f, box: rel(f.box), ruleBox: rel(f.ruleBox), whereBox: rel(f.whereBox) }));
    meta.shots.resultsFull.summary = rel(meta.shots.results.summary);
    meta.shots.resultsFull.size = { w: Math.round(cb.width * SCALE), h: Math.round(cb.height * SCALE) };
  }

  // 4. A clean zip: "No issues found by these checks."
  await page.getByRole('button', { name: /upload a zip/i }).click();
  await page.locator('#checker-zip').setInputFiles(cleanZip());
  await page.getByRole('button', { name: /check it/i }).click();
  await page.getByText('No issues found by these checks.').waitFor();
  await page.waitForTimeout(900);
  await result.evaluate((el) => el.scrollIntoView({ block: 'start' }));
  await page.evaluate(() => window.scrollBy(0, -72));
  await page.waitForTimeout(300);
  meta.shots.clean = { file: await shoot(page, `${kind}-clean`) };
  meta.shots.clean.summary = await box(result.locator('.status-pill').first());
  meta.shots.clean.framework = await box(result.locator('.chip').first());
  {
    const cleanCard = result.locator('.card').first();
    await cleanCard.screenshot({ path: join(outDir, `${kind}-clean-card.png`) });
    const cb = await cleanCard.boundingBox();
    const s = await result.locator('.status-pill').first().boundingBox();
    meta.shots.cleanCard = {
      file: `shots/${kind}-clean-card.png`,
      size: { w: Math.round(cb.width * SCALE), h: Math.round(cb.height * SCALE) },
      summary: px({ x: s.x - cb.x, y: s.y - cb.y, width: s.width, height: s.height }),
    };
  }

  // 5. The navbar with "Script Checker · Free".
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(300);
  const nav = page.locator('nav').first();
  if (kind === 'desktop') {
    await nav.screenshot({ path: join(outDir, `${kind}-navbar.png`) });
    const nb = await nav.boundingBox();
    const tab = page.locator('nav a', { hasText: 'Script Checker' }).first();
    const tb = await tab.boundingBox();
    meta.shots.navbar = {
      file: `shots/${kind}-navbar.png`,
      size: { w: Math.round(nb.width * SCALE), h: Math.round(nb.height * SCALE) },
      tab: px({ x: tb.x - nb.x, y: tb.y - nb.y, width: tb.width, height: tb.height }),
    };
  } else {
    await page.getByRole('button', { name: /open menu/i }).click();
    await page.waitForTimeout(350);
    meta.shots.navbar = { file: await shoot(page, `${kind}-navbar`) };
    meta.shots.navbar.tab = await box(page.locator('#mobile-nav a', { hasText: 'Script Checker' }).first());
  }

  await context.close();
  return meta;
}

async function main() {
  mkdirSync(outDir, { recursive: true });
  const launch = { headless: true };
  if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH;
  const browser = await chromium.launch(launch);
  const meta = { base: BASE, takenAt: new Date().toISOString() };
  for (const kind of Object.keys(VIEWPORTS)) {
    console.log(`capturing ${kind}…`);
    meta[kind] = await captureViewport(browser, kind);
  }
  await browser.close();
  writeFileSync(join(outDir, 'meta.json'), JSON.stringify(meta, null, 2));
  console.log(`wrote ${join(outDir, 'meta.json')}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
