// Replays the NUI messages the simulation recorded (dump_nui.py) into the real page and checks
// the DOM: objectives seen, final state, no page errors, no undefined/NaN on screen.
// Usage: node replay.js <resource html dir>   (reads sim/out/nui_log.json)
const fs = require('fs'), path = require('path');
let pw;
try { pw = require('playwright'); } catch (e) {
  pw = require(path.join(require('child_process').execSync('npm root -g').toString().trim(), 'playwright'));
}
const { chromium } = pw;
const htmlDir = process.argv[2];
(async () => {
  const log = JSON.parse(fs.readFileSync(path.join(__dirname, 'out', 'nui_log.json'), 'utf8'));
  const b = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
  for (const [type, msgs] of Object.entries(log)) {
    const p = await b.newPage({ viewport: { width: 1920, height: 1080 } });
    const errors = [];
    p.on('pageerror', e => errors.push(String(e)));
    // pretend to be in game so the preview sample data is not shown
    await p.addInitScript(() => { window.GetParentResourceName = () => 'qb-gopostal'; window.fetch = () => Promise.resolve({}); });
    await p.goto('file://' + path.resolve(htmlDir, 'index.html'));
    const texts = new Set();
    const padTexts = [];
    for (const m of msgs) {
      await p.evaluate(m => window.postMessage(m, '*'), m);
      await p.waitForTimeout(20);
      if (m.action === 'tabletShow') {
        await p.waitForTimeout(300);
        for (const tab of ['routes', 'profile', 'stats', 'board']) {
          await p.click('[data-tab=' + tab + ']');
          padTexts.push(await p.evaluate(() => document.querySelector('.pad-main').innerText));
        }
        const bad = padTexts.filter(t => /undefined|NaN|\[object|null/.test(t));
        console.log('  tablet tabs rendered:', padTexts.length, bad.length ? 'BAD TEXT: ' + bad.join(' | ').slice(0, 300) : 'no undefined/NaN');
        padTexts.length = 0;
      }
      const objective = await p.evaluate(() => {
        const v = !document.getElementById('view-done').classList.contains('hidden');
        return (v ? document.getElementById('done-obj-text') : document.getElementById('obj-text')).textContent;
      });
      texts.add(objective);
    }
    await p.waitForTimeout(1200);
    const final = await p.evaluate(() => ({
      visible: document.getElementById('tracker').classList.contains('visible'),
      payout: document.getElementById('payout').textContent,
      status: document.getElementById('pay-status-text').textContent,
      undef: /undefined|NaN|null/.test(document.body.innerText),
    }));
    console.log(type, msgs.length, 'messages | objectives seen:', [...texts].filter(Boolean).join(' / '));
    console.log('  final:', JSON.stringify(final), errors.length ? 'ERRORS: ' + errors.join('; ') : 'no page errors');
    await p.close();
  }
  await b.close();
})();
