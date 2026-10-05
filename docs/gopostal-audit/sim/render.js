// Renders the NUI page in Chromium for a list of states (NUI messages + clicks) and saves PNGs.
// Usage: node render.js <resource html dir> <out dir> <states.json>
// Env: DPR (default 2), CHROMIUM_PATH (optional), FONT_DIR (optional: manrope.woff2,
// barlow600.woff2, barlow700.woff2 injected when Google Fonts is unreachable, e.g. behind a proxy).
const fs = require('fs'), path = require('path');
let pw;
try { pw = require('playwright'); } catch (e) {
  pw = require(path.join(require('child_process').execSync('npm root -g').toString().trim(), 'playwright'));
}
const { chromium } = pw;
const [htmlDir, outDir, statesFile] = process.argv.slice(2);
const fontDir = process.env.FONT_DIR;
const b64 = f => fs.readFileSync(path.join(fontDir, f)).toString('base64');
const fontCss = fontDir ? `
@font-face{font-family:Manrope;font-weight:200 800;src:url(data:font/woff2;base64,${b64('manrope.woff2')}) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-weight:600;src:url(data:font/woff2;base64,${b64('barlow600.woff2')}) format('woff2')}
@font-face{font-family:'Barlow Condensed';font-weight:700;src:url(data:font/woff2;base64,${b64('barlow700.woff2')}) format('woff2')}` : '';
const backdrop = 'body.preview{background:linear-gradient(180deg,#7fa3c4 0%,#b9c7cf 45%,#6b6a5f 46%,#4a4a44 100%)}';
(async () => {
  const states = JSON.parse(fs.readFileSync(statesFile, 'utf8'));
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
  const p = await b.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: Number(process.env.DPR || 2) });
  const errors = [];
  p.on('pageerror', e => errors.push(String(e)));
  p.on('console', m => { if (m.type() === 'error' && !/fonts.googleapis/.test(m.text())) errors.push(m.text()); });
  await p.goto('file://' + path.resolve(htmlDir, 'index.html'));
  await p.addStyleTag({ content: fontCss + backdrop });
  await p.evaluate(() => Promise.all([document.fonts.load('700 20px Manrope'), document.fonts.load('700 20px "Barlow Condensed"'), document.fonts.load('600 20px "Barlow Condensed"')])).catch(() => {});
  for (const [name, s] of Object.entries(states)) {
    await p.evaluate(() => { window.postMessage({ action: 'trackerHide' }, '*'); window.postMessage({ action: 'tabletHide' }, '*'); window.postMessage({ action: 'promptHide' }, '*'); });
    await p.waitForTimeout(300);
    for (const msg of s.messages) {
      await p.evaluate(m => window.postMessage(m, '*'), msg);
      await p.waitForTimeout(s.wait || 350);
    }
    for (const sel of (s.clicks || [])) {
      await p.click(sel);
      await p.waitForTimeout(250);
    }
    await p.waitForTimeout(1200);
    if (s.full) {
      await p.screenshot({ path: path.join(outDir, name + '.png'), scale: 'css' });
    } else {
      const box = await p.locator(s.clip || '#tracker').boundingBox();
      const m = 28;
      await p.screenshot({ path: path.join(outDir, name + '.png'), clip: { x: box.x - m, y: box.y - m, width: box.width + 2 * m, height: box.height + 2 * m } });
    }
  }
  console.log(errors.length ? 'PAGE ERRORS:\n' + errors.join('\n') : 'no page errors');
  await b.close();
})();
