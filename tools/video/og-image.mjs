/**
 * Генерира `public/og-image.png` (1200x630) — картинката, която се показва при
 * всяко споделяне в X, Discord, Reddit и форумите.
 *
 * ЗАЩО СЪЩЕСТВУВА: предишната беше commit-нат PNG без източник, а текстът ѝ
 * беше отрязан от десния край — таглайнът свършваше с „written by A".
 * Проверено на живо на 18.09 върху https://www.rpforge.co/og-image.png.
 * Плосък PNG не може да се поправи; затова картинката вече се генерира.
 *
 * Скриптът МЕРИ дали нещо излиза извън платното и се проваля, ако излиза —
 * точно това никой не е проверил предишния път.
 *
 * Живее тук, а не във `frontend-react/scripts/`, защото Playwright и Chromium
 * са в `tools/video/node_modules` — същата причина, поради която `card.js` е тук.
 *
 * Пуска се ръчно: node tools/video/og-image.mjs
 * Нарочно НЕ е в `npm run build`: изходът е commit-нат актив, а не билд артефакт,
 * и не бива да се променя при всеки деплой.
 */
import { chromium } from 'playwright';
import { readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));      // tools/video
const REPO = dirname(dirname(HERE));
const OUT = join(REPO, 'frontend-react', 'public', 'og-image.png');
const W = 1200, H = 630;

const CHROME = ['/opt/pw-browsers/chromium-1194/chrome-linux/chrome',
                '/opt/pw-browsers/chromium/chrome-linux/chrome'];

const mark = await readFile(join(REPO, 'promo', 'logo', 'mark.png'));
const markUri = `data:image/png;base64,${mark.toString('base64')}`;

const html = `<!doctype html><meta charset="utf-8"><style>
  *{margin:0;padding:0;box-sizing:border-box}
  body{width:${W}px;height:${H}px;overflow:hidden;position:relative;
    background:radial-gradient(90% 120% at 18% 50%, #2a1408 0%, #140b06 45%, #0B0E14 100%);
    font-family:"Liberation Sans",Arial,sans-serif;color:#fff}
  .watermark{position:absolute;right:-90px;top:50%;transform:translateY(-50%);
    width:560px;opacity:.06;filter:grayscale(1) brightness(2)}
  .row{position:absolute;inset:0;display:flex;align-items:center;gap:56px;
    padding:0 72px}
  .mark{width:300px;flex:0 0 300px}
  .col{flex:1 1 auto;min-width:0}
  .kicker{font-size:27px;font-weight:700;letter-spacing:.20em;color:#f97316;
    text-transform:uppercase;margin-bottom:14px;white-space:nowrap}
  .word{font-size:104px;font-weight:700;letter-spacing:-.02em;line-height:1.05;
    white-space:nowrap}
  .word .b{color:#f97316}
  .sub{font-size:34px;font-weight:700;color:#93a0b4;margin-top:16px;
    white-space:nowrap}
  .rule{width:190px;height:5px;border-radius:3px;margin-top:26px;
    background:linear-gradient(90deg,#f97316,#f9731600)}
</style>
<img class="watermark" src="${markUri}">
<div class="row">
  <img class="mark" src="${markUri}">
  <div class="col">
    <div class="kicker" id="kicker">FiveM · QBCore · ESX · Qbox</div>
    <div class="word" id="word"><span>RP</span> <span class="b">Forge</span></div>
    <div class="sub" id="sub">Complete FiveM resources, written by AI</div>
    <div class="rule"></div>
  </div>
</div>`;

const exe = (await Promise.all(CHROME.map(async p =>
  readFile(p).then(() => p).catch(() => null)))).find(Boolean);
const browser = await chromium.launch(exe ? { executablePath: exe } : {});
// 1x нарочно: `index.html` обявява og:image:width/height 1200x630, а @2x
// даваше файл 2400x1260 — несъответствие между обявеното и доставеното.
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
await page.setContent(html, { waitUntil: 'load' });

// Проверката, която липсваше: излиза ли нещо извън платното?
const overflow = await page.evaluate((w) => {
  const bad = [];
  for (const id of ['kicker', 'word', 'sub']) {
    const r = document.getElementById(id).getBoundingClientRect();
    if (r.right > w - 24 || r.left < 0) bad.push(`${id}: ${Math.round(r.left)}..${Math.round(r.right)}`);
  }
  return bad;
}, W);
if (overflow.length) {
  await browser.close();
  console.error('og-image: текст излиза извън платното →', overflow.join('; '));
  process.exit(1);
}

const buf = await page.screenshot({ type: 'png' });
await browser.close();
await writeFile(OUT, buf);
console.log(`og-image: ${OUT} (${W}x${H}, ${(buf.length / 1024) | 0} KB) — нищо не излиза извън платното`);
