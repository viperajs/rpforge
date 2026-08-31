/* Plays the generated vault minigame in Chromium and asserts it behaves:
   opens on the NUI message, rejects a broken path, accepts a real one, and
   reports the right result back to the resource. */
const path = require('path');
const { launch, stubFiveM } = require('./nui_harness');

const RES = '/home/user/rpforge/generated/rpf_bankheist';
let pass = 0, fail = 0;
const check = (n, ok, d) => {
  if (ok) { pass++; console.log(`  PASS  ${n}`); }
  else { fail++; console.log(`  FAIL  ${n}${d ? '  -> ' + d : ''}`); }
};

const tile = (page, r, c) => page.locator(`.tile[data-r="${r}"][data-c="${c}"]`);

(async () => {
  const videoDir = process.env.VIDEO_DIR || null;
  const { browser, ctx } = await launch(videoDir);
  const page = await ctx.newPage();
  const state = { errors: [] };
  await stubFiveM(page, state);
  await page.goto('file://' + path.resolve(RES, 'html/index.html'));
  await page.waitForTimeout(600);

  console.log('\n=== rpf_bankheist NUI (vault minigame) ===');
  check('page loads with no JS errors', state.errors.length === 0, state.errors[0]);

  // The overlay should be hidden until the resource opens it.
  const hiddenFirst = !(await page.locator('#overlay.visible').count());
  check('overlay starts hidden', hiddenFirst);

  // Open it the way client.lua does.
  await page.evaluate(() => window.postMessage({ action: 'open', time: 45000, attempts: 3 }, '*'));
  await page.waitForTimeout(900);
  check('opens on { action: "open" }', (await page.locator('#overlay.visible').count()) === 1);
  check('builds a 5x5 grid', (await page.locator('.tile').count()) === 25);
  check('marks left+right node columns',
        (await page.locator('.tile.node').count()) === 10);
  check('shows the attempt counter',
        (await page.locator('#attempts').textContent()).includes('3'));

  // A deliberately broken path: two disconnected tiles.
  await tile(page, 0, 0).click();
  await tile(page, 4, 4).click();
  await page.waitForTimeout(500);
  await page.locator('#submit').click();
  await page.waitForTimeout(700);
  const attemptsNow = await page.locator('#attempts').textContent();
  check('rejects a disconnected path', attemptsNow.includes('2'), `counter reads "${attemptsNow}"`);
  check('still open after a failed attempt',
        (await page.locator('#overlay.visible').count()) === 1);
  check('clears the selection after a failure',
        (await page.locator('.tile.on').count()) === 0);

  // A real connected path straight across row 2.
  for (let c = 0; c < 5; c++) { await tile(page, 2, c).click(); await page.waitForTimeout(220); }
  check('selection highlights as tiles are traced',
        (await page.locator('.tile.on').count()) === 5);
  await page.waitForTimeout(400);
  await page.locator('#submit').click();
  await page.waitForTimeout(900);

  const calls = await page.evaluate(() => window.__nuiCalls);
  const result = calls.find(c => c.cb === 'minigameResult');
  check('a winning path is accepted', !!result && result.body && result.body.success === true,
        result ? JSON.stringify(result.body) : 'no minigameResult callback fired');
  check('overlay closes on success',
        (await page.locator('#overlay.visible').count()) === 0);
  check('the timer bar animated',
        await page.evaluate(() => {
          const w = document.getElementById('timerbar').style.width;
          return w && w !== '100%' && w !== '';
        }));

  await page.waitForTimeout(600);
  console.log(`\n${pass} passed, ${fail} failed\n`);
  await ctx.close(); await browser.close();
  process.exit(fail === 0 ? 0 : 1);
})();
