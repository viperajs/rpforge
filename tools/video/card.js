#!/usr/bin/env node
/**
 * Рендерира титулна карта на RP Forge като PNG през Chromium.
 *
 * ЗАЩО НЕ ffmpeg drawtext: ffmpeg-static е компилиран без libfreetype, така че
 * drawtext го няма. HTML/CSS през Chromium дава и по-добра типография —
 * кернинг, тегла, градиенти — отколкото drawtext би дал изобщо.
 *
 * Употреба: node card.js out.png wide|tall "Заглавие" ["Подзаглавие"] ["НАДЗАГЛАВИЕ"]
 */
const { chromium } = require('playwright');
const fs = require('fs');

// Ползваме предварително инсталирания Chromium на средата. Версията на npm
// пакета очаква друг билд и иначе би се опитала да тегли — а в тази среда
// `playwright install` е забранен.
const CHROME = ['/opt/pw-browsers/chromium-1194/chrome-linux/chrome',
                '/opt/pw-browsers/chromium/chrome-linux/chrome']
               .find(p => fs.existsSync(p));

const [out, ratio, title, sub = '', kicker = ''] = process.argv.slice(2);
if (!out || !ratio || !title) {
  console.error('употреба: card.js <out.png> <wide|tall> <заглавие> [подзаглавие] [надзаглавие]');
  process.exit(1);
}
const tall = ratio === 'tall';
const W = tall ? 1080 : 1920, H = tall ? 1920 : 1080;
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

const html = `<!doctype html><meta charset="utf-8"><style>
*{margin:0;padding:0;box-sizing:border-box}
body{width:${W}px;height:${H}px;display:flex;align-items:center;justify-content:center;
  background:radial-gradient(120% 90% at 50% 0%,#18203055 0%,#0B0E14 60%),#0B0E14;
  font-family:"Liberation Sans",Arial,sans-serif;color:#fff;overflow:hidden}
.wrap{text-align:center;padding:0 ${tall?90:220}px;max-width:100%}
.kicker{font-size:${tall?30:34}px;letter-spacing:.24em;color:#5EE6A8;font-weight:700;
  text-transform:uppercase;margin-bottom:${tall?34:30}px}
h1{font-size:${tall?78:104}px;line-height:1.08;font-weight:700;letter-spacing:-.02em;
  text-wrap:balance}
.sub{font-size:${tall?40:48}px;line-height:1.35;color:#9AA4B2;margin-top:${tall?30:28}px;
  font-weight:400;text-wrap:balance}
.rule{width:${tall?120:160}px;height:4px;background:#5EE6A8;border-radius:2px;
  margin:${tall?54:48}px auto 0}
.glow{position:fixed;inset:auto 0 -40% 0;height:70%;
  background:radial-gradient(50% 100% at 50% 100%,#5EE6A81f 0%,transparent 70%)}
</style><div class="glow"></div><div class="wrap">
${kicker ? `<div class="kicker">${esc(kicker)}</div>` : ''}
<h1>${esc(title)}</h1>
${sub ? `<div class="sub">${esc(sub)}</div>` : ''}
<div class="rule"></div></div>`;

(async () => {
  const browser = await chromium.launch(CHROME ? { executablePath: CHROME } : {});
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: 'load' });
  await page.screenshot({ path: out });
  await browser.close();
  console.log(`карта: ${out} (${W}x${H})`);
})();
