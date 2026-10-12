// Captures the real RPForge UI for the film's screenshot slots.
//
//   node tools/capture_ui.cjs "<prompt>"     (run from promo/film-a/)
//
// Needs the fake-AI backend on API (backend/tests/manual_run_fake_chat_server.py
// with FAKE_VARIANT=transfer, which builds a give-cash resource whose server.lua
// refuses a negative amount) and Vite on WEB. Writes inputs/editor.png (phone,
// 1080x1920), inputs/result.png and inputs/pricing.png (desktop crops) plus
// inputs/shots.json: where the film's overlays sit, in screenshot pixels.
// Using your own screenshots instead? Replace the PNGs and edit shots.json.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const API = process.env.API || 'http://localhost:8010';
const WEB = process.env.WEB || 'http://localhost:5173';
const OUT = path.resolve(__dirname, '..', 'inputs');
const PROMPT = process.argv[2] || 'Safe cash transfer';

const rel = (b, o, s) => ({ x: (b.x - o.x) * s, y: (b.y - o.y) * s, w: b.width * s, h: b.height * s });

(async () => {
  const login = await (await fetch(`${API}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: 'chat-demo@rpforge.local', password: 'ChatDemo!2026' }) })).json();
  if (!login.access_token) throw new Error('login failed: ' + JSON.stringify(login));
  const browser = await chromium.launch({ executablePath: '/opt/pw-browsers/chromium' });
  const open = async (width, height, dpr) => {
    const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: dpr, colorScheme: 'dark' });
    await ctx.addInitScript(([t, u]) => { localStorage.setItem('rpforge_token', t); localStorage.setItem('rpforge_user', u); },
      [login.access_token, JSON.stringify(login.user)]);
    return ctx.newPage();
  };
  const shots = {};

  // Editor: phone viewport, 432x768 @2.5 = exactly one 1080x1920 frame. The film
  // types the prompt and draws its own Generate button, so the screenshot's
  // placeholder and button are hidden.
  {
    const D = 2.5, page = await open(432, 768, D);
    await page.goto(`${WEB}/scriptforge`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(800);
    const ta = page.locator('textarea.chat-input');
    const btn = page.locator('.chat-composer button[type=submit]');
    const st = await ta.evaluate(el => { const c = getComputedStyle(el);
      return { fontSize: parseFloat(c.fontSize), lineHeight: parseFloat(c.lineHeight), padL: parseFloat(c.paddingLeft),
        padT: parseFloat(c.paddingTop), color: c.color }; });
    const bs = await btn.evaluate(el => { const c = getComputedStyle(el);
      return { radius: parseFloat(c.borderTopLeftRadius), fontSize: parseFloat(c.fontSize), fontWeight: c.fontWeight }; });
    const o = { x: 0, y: 0 };
    const tb = await ta.boundingBox(), bb = await btn.boundingBox(), cb = await page.locator('.chat-composer').boundingBox();
    await ta.evaluate(el => { el.placeholder = ''; el.blur(); });
    await btn.evaluate(el => { el.style.visibility = 'hidden'; });
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(OUT, 'editor.png') });
    shots.editor = { file: 'editor.png', w: 432 * D, h: 768 * D,
      composer: rel(cb, o, D),
      input: { ...rel(tb, o, D), fontSize: st.fontSize * D, lineHeight: st.lineHeight * D,
        textX: (tb.x + st.padL) * D, textY: (tb.y + st.padT) * D, color: st.color },
      button: { ...rel(bb, o, D), radius: bs.radius * D, fontSize: bs.fontSize * D } };
    await page.context().close();
  }

  // Result: desktop, the files card with server.lua open.
  {
    const D = 2, page = await open(1440, 900, D);
    await page.goto(`${WEB}/scriptforge`, { waitUntil: 'networkidle' });
    await page.locator('textarea.chat-input').fill(PROMPT);
    await page.locator('.chat-composer button[type=submit]').click();
    await page.waitForSelector('.chat-file-tab', { timeout: 30000 });
    await page.waitForTimeout(1200);
    await page.locator('.chat-file-tab', { hasText: 'server.lua' }).first().click();
    await page.waitForTimeout(500);
    const card = page.locator('.result').last();
    await card.scrollIntoViewIfNeeded();
    await page.evaluate(() => window.scrollBy(0, -120));
    await page.waitForTimeout(400);
    const cb = await card.boundingBox();
    const box = async sel => rel(await card.locator(sel).first().boundingBox(), cb, D);
    // The guard line: the Range from "if not Player" to the end of that line.
    const guard = await card.evaluate((el, needle) => {
      const pre = el.querySelector('.chat-code pre') || el.querySelector('pre');
      const w = document.createTreeWalker(pre, NodeFilter.SHOW_TEXT); let n, text = '', nodes = [];
      while ((n = w.nextNode())) { nodes.push([n, text.length]); text += n.data; }
      const a = text.indexOf(needle); const b = text.indexOf('\n', a);
      const at = i => { for (let k = nodes.length - 1; k >= 0; k--) if (nodes[k][1] <= i) return [nodes[k][0], i - nodes[k][1]]; };
      const r = document.createRange(); r.setStart(...at(a)); r.setEnd(...at(b));
      const q = r.getBoundingClientRect(); return { x: q.x, y: q.y, width: q.width, height: q.height };
    }, 'if not Player');
    await card.screenshot({ path: path.join(OUT, 'result.png') });
    shots.result = { file: 'result.png', w: cb.width * D, h: cb.height * D,
      head: await box('.result-head'), verify: await box('.chat-verify-head'),
      tabs: await box('.result-tabs'), code: await box('.chat-code'), guard: rel(guard, cb, D) };
    await page.context().close();
  }

  // Pricing: desktop, the row of three pack cards.
  {
    const D = 2, page = await open(1440, 900, D);
    await page.goto(`${WEB}/pricing`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(800);
    const cards = {};
    for (const k of ['Starter', 'Builder', 'Studio'])
      cards[k] = await page.locator('.grid > *').filter({ hasText: `Choose ${k}` }).first().boundingBox();
    const m = 28, x0 = cards.Starter.x - m, y0 = Math.min(...Object.values(cards).map(c => c.y)) - m;
    const x1 = cards.Studio.x + cards.Studio.width + m, y1 = Math.max(...Object.values(cards).map(c => c.y + c.height)) + m;
    const clip = { x: x0, y: y0, width: x1 - x0, height: y1 - y0 };
    await page.screenshot({ path: path.join(OUT, 'pricing.png'), clip });
    shots.pricing = { file: 'pricing.png', w: clip.width * D, h: clip.height * D,
      cards: Object.fromEntries(Object.entries(cards).map(([k, b]) => [k, rel(b, clip, D)])) };
    await page.context().close();
  }

  fs.writeFileSync(path.join(OUT, 'shots.json'), JSON.stringify(shots, null, 1));
  console.log(JSON.stringify(shots, null, 1));
  await browser.close();
})();
