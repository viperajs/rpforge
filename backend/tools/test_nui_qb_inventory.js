/* Drives generated/qb-inventory/html in Chromium (browser-preview mode + the messages client/main.lua sends).
   usage: NODE_PATH=$(npm root -g) node backend/tools/test_nui_qb_inventory.js   (screenshots go to $SHOT_DIR or the OS temp dir) */
const { chromium } = require('playwright');
const path = require('path');
const os = require('os');
const URL = 'file://' + path.resolve(__dirname, '../../generated/qb-inventory/html/index.html');
const OUT = process.env.SHOT_DIR || os.tmpdir();
const results = [];
const check = (c, m) => { results.push([c, m]); console.log((c ? 'PASS ' : 'FAIL ') + m); };

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
  await page.goto(URL);
  await page.waitForTimeout(600);
  const amount = (side, slot) => page.$eval(`#grid-${side} .slot[data-slot="${slot}"] .slot-amount`, e => e.textContent);
  const center = async (sel) => { const b = await (await page.$(sel)).boundingBox(); return [b.x + b.width / 2, b.y + b.height / 2]; };

  check(await page.$eval('#inventory', e => !e.classList.contains('hidden') && e.classList.contains('visible')), 'preview opens the inventory');
  check(await page.$$eval('#grid-player .slot', l => l.length) === 41, '41 player slots');
  check(await page.$$eval('#hotbar .slot', l => l.length) === 5, 'hotbar has 5 slots');
  check(await page.$eval('#grid-player .slot[data-slot="1"] .slot-ph', e => !e.classList.contains('hidden')), 'missing image falls back (images/phone.png -> default.png -> placeholder)');
  await page.screenshot({ path: path.join(OUT, 'nui_open_1080p.png') });

  // shift-drag splits in half
  let [x, y] = await center('#grid-player .slot[data-slot="2"]');
  let [tx, ty] = await center('#grid-player .slot[data-slot="7"]');
  await page.mouse.move(x, y); await page.keyboard.down('Shift'); await page.mouse.down();
  await page.mouse.move(x + 20, y + 20, { steps: 3 }); await page.mouse.move(tx, ty, { steps: 8 });
  await page.screenshot({ path: path.join(OUT, 'nui_dragging.png') });
  await page.mouse.up(); await page.keyboard.up('Shift');
  check(await amount('player', 2) === '3' && await amount('player', 7) === '3', 'shift-drag splits 6 water into 3 + 3');

  // amount field moves exactly that many to the other inventory
  await page.fill('#amount', '25');
  [x, y] = await center('#grid-player .slot[data-slot="9"]');
  [tx, ty] = await center('#grid-other .slot[data-slot="3"]');
  await page.mouse.move(x, y); await page.mouse.down(); await page.mouse.move(x + 15, y, { steps: 3 }); await page.mouse.move(tx, ty, { steps: 8 }); await page.mouse.up();
  check(await amount('player', 9) === '155' && await amount('other', 3) === '25', 'amount input 25 moves 25 iron to the ground');
  await page.fill('#amount', '0');

  // plain drag onto another item swaps
  [x, y] = await center('#grid-player .slot[data-slot="3"]');
  [tx, ty] = await center('#grid-player .slot[data-slot="5"]');
  await page.mouse.move(x, y); await page.mouse.down(); await page.mouse.move(x + 15, y, { steps: 3 }); await page.mouse.move(tx, ty, { steps: 8 }); await page.mouse.up();
  const l3 = await page.$eval('#grid-player .slot[data-slot="3"] .slot-label', e => e.textContent);
  const l5 = await page.$eval('#grid-player .slot[data-slot="5"] .slot-label', e => e.textContent);
  check(l3 === 'Bandage' && l5 === 'Sandwich', 'drag onto another item swaps them');
  check(await page.$eval('#hotbar .slot[data-slot="3"] .slot-label', e => e.textContent) === 'Bandage', 'hotbar mirrors slot 3');

  // tooltip
  [x, y] = await center('#grid-player .slot[data-slot="4"]');
  await page.mouse.move(x, y); await page.waitForTimeout(100);
  check(await page.$eval('#tooltip', e => !e.classList.contains('hidden') && e.textContent.includes('Quality 92%')), 'tooltip shows label, weight and quality');
  await page.screenshot({ path: path.join(OUT, 'nui_tooltip.png') });

  // context menu
  [x, y] = await center('#grid-player .slot[data-slot="9"]');
  await page.mouse.click(x, y, { button: 'right' });
  check(await page.$eval('#context', e => !e.classList.contains('hidden')), 'right-click opens the context menu');
  check(await page.$eval('#menu-use', e => e.classList.contains('hidden')), 'Use hidden for a non-usable item (iron)');
  await page.mouse.move(x + 60, y + 40);
  await page.screenshot({ path: path.join(OUT, 'nui_context.png') });
  await page.keyboard.press('Escape');
  check(await page.$eval('#context', e => e.classList.contains('hidden')) && await page.$eval('#inventory', e => !e.classList.contains('hidden')), 'first Escape closes only the menu');

  // count increment flash + weight colours
  await page.evaluate(() => window.postMessage({ action: 'setPlayer', items: [
    { slot: 2, name: 'water_bottle', label: 'Bottle of Water', amount: 9, weight: 500 },
    { slot: 1, name: 'goldbar', label: 'Gold Bar', amount: 16, weight: 7000 },
  ] }, '*'));
  await page.waitForTimeout(30);
  check(await page.$eval('#grid-player .slot[data-slot="2"] .slot-amount', e => e.classList.contains('flash')), 'count increase flashes in the accent colour');
  await page.waitForTimeout(250);
  check(await page.$eval('#player-weight-bar', e => e.classList.contains('crit')), '116.5 / 120 kg (97 %) -> weight bar red');
  await page.screenshot({ path: path.join(OUT, 'nui_weight_critical.png') });
  await page.evaluate(() => window.postMessage({ action: 'setPlayer', items: [{ slot: 1, name: 'goldbar', label: 'Gold Bar', amount: 14, weight: 7000 }] }, '*'));
  await page.waitForTimeout(30);
  check(await page.$eval('#player-weight-bar', e => e.classList.contains('warn') && !e.classList.contains('crit')), '98 kg (82 %) -> orange');
  await page.evaluate(() => window.postMessage({ action: 'itemBox', item: { name: 'sandwich', label: 'Sandwich' }, kind: 'remove', amount: 2 }, '*'));
  await page.evaluate(() => window.postMessage({ action: 'required', items: [{ name: 'lockpick', label: 'Lockpick' }], show: true }, '*'));
  await page.waitForTimeout(250);
  await page.screenshot({ path: path.join(OUT, 'nui_popups.png') });

  // close with Escape -> fade then hidden
  await page.keyboard.press('Escape');
  await page.waitForTimeout(50);
  check(await page.$eval('#inventory', e => !e.classList.contains('hidden') && !e.classList.contains('visible')), 'Escape starts the 180 ms fade-out');
  await page.waitForTimeout(350);
  check(await page.$eval('#inventory', e => e.classList.contains('hidden')), 'inventory hidden after fade');
  check(await page.$eval('#hotbar', e => !e.classList.contains('hidden')), 'hotbar stays visible when closed');
  await page.screenshot({ path: path.join(OUT, 'nui_closed_hotbar.png') });

  // reopen via message (as client.lua sends it) and Tab closes
  await page.evaluate(() => window.postMessage({ action: 'open', player: [{ slot: 1, name: 'iron', label: 'Iron', amount: 3, weight: 500 }], other: { kind: 'stash', label: 'Evidence Locker', slots: 10, maxweight: 50000, items: [] } }, '*'));
  await page.waitForTimeout(300);
  check(await page.$eval('#other-title', e => e.textContent) === 'Evidence Locker' && await page.$$eval('#grid-other .slot', l => l.length) === 10, 'open message renders a 10-slot stash');
  await page.keyboard.press('Tab');
  await page.waitForTimeout(350);
  check(await page.$eval('#inventory', e => e.classList.contains('hidden')), 'Tab closes the inventory');

  for (const [w, h] of [[1280, 720], [2560, 1440]]) {
    await page.setViewportSize({ width: w, height: h });
    await page.evaluate(() => window.postMessage({ action: 'open', player: [{ slot: 1, name: 'iron', label: 'Iron', amount: 3, weight: 500 }], other: null }, '*'));
    await page.waitForTimeout(300);
    const box = await (await page.$('#panel')).boundingBox();
    const hb = await (await page.$('#hotbar')).boundingBox();
    check(box.x >= 0 && box.x + box.width <= w && box.y >= 0 && box.y + box.height <= hb.y, `${w}x${h}: panel on screen and above the hotbar`);
    await page.screenshot({ path: path.join(OUT, `nui_${h}p.png`) });
  }
  check(errors.length === 0, 'no page errors: ' + errors.join(' | '));
  await browser.close();
  const failed = results.filter(r => !r[0]).length;
  console.log(`\n${failed} failure(s)`);
  process.exit(failed ? 1 : 0);
})();
