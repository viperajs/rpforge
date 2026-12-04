// Everything that is drawn over the footage — the captions and the end card —
// rendered by Chromium as one transparent PNG per frame, so it is real type in
// the site's own font and colours.
//
//   node unaware-hook-01/overlay.mjs            every frame → .work/…/overlay/0000.png …
//   node unaware-hook-01/overlay.mjs --still 60 one frame, over grey, with the safe zones drawn
//
// The page has no clock: draw(frame) sets every style from the frame number, so
// a frame is the same picture whenever it is rendered. While it draws, the page
// reports where each word and the logo sit; a frame that reaches into a
// platform's band (edit.mjs SAFE) stops the build.
import { linkSync, rmSync, writeFileSync, mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join } from 'node:path';
import { END, END_CARD, FPS, H, SAFE, W, timeline } from './edit.mjs';
import { ensureDirs, paths } from './lib/env.mjs';
import { fontFaces, logoDataUrl, theme } from './lib/theme.mjs';

const require = createRequire(import.meta.url);
function loadPlaywright() {
  try {
    return require('playwright');
  } catch {
    console.error('overlay: Playwright is not installed. In marketing/video run:\n  npm install --no-save playwright\n  npx playwright install chromium');
    process.exit(1);
  }
}

const t = theme();
const tl = timeline();

function page() {
  const data = {
    W, H, SAFE, END, END_CARD,
    segments: tl.segments.map((s) => (s.kind === 'clip'
      ? { kind: 'clip', from: s.from, to: s.to, size: s.clip.caption.size, pages: s.pages, words: s.words }
      : { kind: 'end', from: s.from, to: s.to })),
  };
  return `<!doctype html>
<html><head><meta charset="utf-8"><style>
${fontFaces()}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: ${W}px; height: ${H}px; background: transparent; overflow: hidden; }
body { font-family: '${t.family}', sans-serif; color: ${t.text}; -webkit-font-smoothing: antialiased; }
#stage { position: relative; width: ${W}px; height: ${H}px; overflow: hidden; }
.layer { position: absolute; inset: 0; }

/* Captions: the site's display face at its heaviest, ink on a dark outline. */
.cap { position: absolute; left: 0; width: ${W}px; transform: translateY(-50%); text-align: center; font-weight: 900; letter-spacing: -0.02em; line-height: 1.2; }
.cap .line { display: block; width: fit-content; margin: 0 auto; white-space: nowrap; }
.w { display: inline-block; margin: 0 0.11em; color: ${t.text}; paint-order: stroke fill; -webkit-text-stroke: 0.105em ${t.bg}; text-shadow: 0 0.06em 0.3em rgba(0, 0, 0, 0.55); will-change: transform; }
.w.accent { color: ${t.accent}; }

/* End card. */
#scrim { background: radial-gradient(70% 34% at 50% 45%, rgba(249, 115, 22, 0.20), rgba(249, 115, 22, 0) 70%), ${t.bg}; }
#end { position: absolute; left: 0; top: 0; width: ${W}px; height: ${H}px; }
.row { position: absolute; left: 0; width: ${W}px; display: flex; align-items: center; justify-content: center; transform: translateY(-50%); }
.lockup { gap: 30px; }
.mark { height: 124px; width: 248px; }
.wordmark { font-weight: 800; font-size: 122px; letter-spacing: -0.03em; line-height: 1; white-space: nowrap; }
.wordmark .grad { background: ${t.gradient}; -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; }
.url { font-weight: 900; font-size: 136px; letter-spacing: -0.025em; line-height: 1; white-space: nowrap; }
.bar { height: 12px; width: 300px; border-radius: 6px; background: ${t.gradient}; transform-origin: 50% 50%; }
.fw { font-weight: 600; font-size: 48px; letter-spacing: 0.01em; line-height: 1; white-space: nowrap; color: ${t.text}; }
.fw { white-space: pre; }
.fw i { font-style: normal; color: ${t.accent}; padding: 0 0.14em; }

/* --still only. */
#guides { display: none; }
body.still { background: #6b6f76; }
body.still #guides { display: block; }
#guides div { position: absolute; left: 0; width: ${W}px; background: rgba(255, 0, 80, 0.28); border: 0 dashed rgba(255, 0, 80, 0.9); }
</style></head><body>
<div id="stage">
  <div id="scrim" class="layer"></div>
  <div id="caps" class="layer"></div>
  <div id="end">
    <div class="row lockup" id="lockup"><img class="mark fg" src="${logoDataUrl()}" alt=""><div class="wordmark fg"></div></div>
    <div class="row" id="urlrow"><div class="url fg"></div></div>
    <div class="row" id="barrow"><div class="bar fg"></div></div>
    <div class="row" id="fwrow"><div class="fw fg"></div></div>
  </div>
  <div id="guides"><div style="top:0;height:${SAFE.top}px;border-bottom-width:3px"></div><div style="bottom:0;height:${SAFE.bottom}px;border-top-width:3px"></div></div>
</div>
<script>
const D = ${JSON.stringify(data)};
const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

// A word's pop, by frames since it appeared: in fast, a little past, settle.
const POP = [[0.62, 0.55, 24], [0.98, 1, 7], [1.13, 1, -5], [1.06, 1, -2], [1.0, 1, 0], [0.985, 1, 0]];
const POP_ACCENT = [[0.6, 0.55, 26], [1.02, 1, 7], [1.22, 1, -7], [1.11, 1, -3], [1.02, 1, 0], [0.98, 1, 0]];
function pop(k, accent) {
  if (k < 0) return null;
  const table = accent ? POP_ACCENT : POP;
  const [s, o, y] = k < table.length ? table[k] : [1, 1, 0];
  return { s, o, y };
}
const clamp01 = (x) => Math.max(0, Math.min(1, x));
const easeOut = (x) => 1 - (1 - clamp01(x)) ** 3;

let report = { captions: [] };
function setup() {
  const caps = $('#caps');
  const boxes = [];
  D.segments.forEach((seg, si) => {
    if (seg.kind !== 'clip') return;
    const text = [];
    seg.nodes = [];
    seg.pages.forEach((page, pi) => {
      const box = el('div', 'cap');
      box.style.top = page.y + 'px';
      const lines = [];
      for (let l = 0; l < page.lines; l++) { const line = el('span', 'line'); box.appendChild(line); lines.push(line); }
      const nodes = [];
      seg.words.forEach((w, wi) => {
        if (w.page !== pi) return;
        const n = el('span', 'w fg' + (w.accent ? ' accent' : ''), w.text);
        lines[w.line].appendChild(n);
        seg.nodes[wi] = n;
        nodes.push([n, w]);
      });
      caps.appendChild(box);
      page.box = box;
      // Fit: as large as the cap allows while every word, at the peak of its
      // pop and with its outline, still clears the side margins.
      const overflow = () => {
        let worst = 0;
        for (const [n, w] of nodes) {
          const r = n.getBoundingClientRect();
          const peak = Math.max(...(w.accent ? POP_ACCENT : POP).map((p) => p[0]));
          const half = (r.width * peak) / 2 + parseFloat(getComputedStyle(n).fontSize) * 0.0525 + 2;
          const cx = (r.left + r.right) / 2;
          worst = Math.max(worst, D.SAFE.side - (cx - half), cx + half - (D.W - D.SAFE.side));
        }
        return worst;
      };
      let size = seg.size;
      box.style.fontSize = size + 'px';
      while (overflow() > 0 && size > 40) { size -= 1; box.style.fontSize = size + 'px'; }
      boxes.push({ box, size });
      for (const l of lines) text.push([...l.children].map((c) => c.textContent).join(' '));
    });
    report.captions.push({ segment: si, text });
  });
  // One size for every caption in the film: the largest that fits them all.
  const size = Math.min(...boxes.map((b) => b.size));
  for (const b of boxes) b.box.style.fontSize = size + 'px';
  for (const c of report.captions) c.fontSize = size;
  const wm = $('.wordmark');
  wm.appendChild(document.createTextNode(D.END_CARD.wordmark[0] + ' '));
  wm.appendChild(el('span', 'grad', D.END_CARD.wordmark[1]));
  $('.url').textContent = D.END_CARD.url;
  const fw = $('.fw');
  D.END_CARD.frameworks.split(' · ').forEach((name, i) => { if (i) fw.appendChild(el('i', '', ' · ')); fw.appendChild(document.createTextNode(name)); });
  $('#lockup').style.top = (D.END.y - 190) + 'px';
  $('#urlrow').style.top = (D.END.y + 10) + 'px';
  $('#barrow').style.top = (D.END.y + 112) + 'px';
  $('#fwrow').style.top = (D.END.y + 200) + 'px';
  report.endCard = { wordmark: wm.textContent, url: $('.url').textContent, frameworks: fw.textContent };
  return report;
}

function place(node, st) {
  if (!st || st.o <= 0) { node.style.visibility = 'hidden'; return ''; }
  node.style.visibility = 'visible';
  node.style.opacity = st.o;
  node.style.transform = 'translateY(' + st.y + 'px) scale(' + st.s + ')';
  return st.s + ',' + st.o + ',' + st.y + ';';
}

function draw(f) {
  let key = '';
  for (const seg of D.segments) {
    if (seg.kind === 'clip') {
      const k = f - seg.from;
      const on = f >= seg.from && f < seg.to;
      seg.pages.forEach((page, pi) => {
        const shown = on && k >= page.from && k < page.to;
        page.box.style.display = shown ? 'block' : 'none';
        if (!shown) return;
        key += 'c' + seg.from + '.' + pi + ':';
        seg.words.forEach((w, i) => { if (w.page === pi) key += place(seg.nodes[i], pop(k - w.at, w.accent)); });
      });
    } else {
      const on = f >= seg.from && f < seg.to;
      const k = f - seg.from;
      const n = seg.to - seg.from;
      // The card lets go over its last frames; on the very last one it is gone.
      const hold = 1 - clamp01((k - (n - 1 - D.END.release)) / D.END.release);
      const scrim = on ? Math.min([0.55, 0.8, 0.92][k] ?? 0.92, 0.92) * hold : 0;
      $('#scrim').style.opacity = scrim;
      $('#end').style.display = on ? 'block' : 'none';
      key += 'e' + scrim.toFixed(3) + ':';
      if (!on) continue;
      const fade = (st) => st && { ...st, o: st.o * hold };
      key += place($('.mark'), fade(pop(k - D.END.logoAt, true)));
      key += place($('.wordmark'), fade(pop(k - D.END.logoAt - 2, false)));
      key += place($('.url'), fade(pop(k - D.END.urlAt, true)));
      const wipe = easeOut((k - D.END.urlAt - 2) / 6);
      const bar = $('.bar');
      bar.style.visibility = wipe > 0 && hold > 0 ? 'visible' : 'hidden';
      bar.style.opacity = hold;
      bar.style.transform = 'scaleX(' + wipe + ')';
      key += wipe.toFixed(3) + ';';
      const up = easeOut((k - D.END.frameworksAt) / 5);
      key += place($('.fw'), k >= D.END.frameworksAt ? { s: 1, o: up * hold, y: (1 - up) * 18 } : null);
    }
  }
  // Where everything of ours is, on this frame.
  const rects = [];
  for (const node of document.querySelectorAll('.fg')) {
    if (node.offsetParent === null || node.style.visibility === 'hidden') continue;
    const r = node.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const pad = node.classList.contains('w') || node.classList.contains('url') ? parseFloat(getComputedStyle(node).fontSize) * (node.classList.contains('w') ? 0.0525 : 0) : 0;
    rects.push({ what: (node.textContent || node.className).trim().slice(0, 24) || 'logo', left: r.left - pad, right: r.right + pad, top: r.top - pad, bottom: r.bottom + pad });
  }
  return { key, rects };
}
</script></body></html>`;
}

const stillArg = process.argv.indexOf('--still');
const stills = stillArg > -1 ? process.argv.slice(stillArg + 1).map(Number).filter(Number.isFinite) : null;

ensureDirs();
const { chromium } = loadPlaywright();
const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
const pg = await context.newPage();
await pg.setContent(page(), { waitUntil: 'load' });
// A font in a data: URL is fetched only once something uses it, and the fit in
// setup() measures text: load the three weights first.
const loaded = await pg.evaluate(async () => {
  const faces = await Promise.all([600, 800, 900].map((w) => document.fonts.load(`${w} 40px Outfit`)));
  return faces.every((f) => f.length === 1) && [600, 800, 900].every((w) => document.fonts.check(`${w} 40px Outfit`));
});
if (!loaded) { console.error('overlay: the Outfit font did not load'); process.exit(1); }
const report = await pg.evaluate(() => setup());

const limits = { top: SAFE.top, bottom: H - SAFE.bottom, left: SAFE.side, right: W - SAFE.side };
const extent = { top: Infinity, bottom: -Infinity, left: Infinity, right: -Infinity };
const problems = [];
function judge(f, rects) {
  for (const r of rects) {
    extent.top = Math.min(extent.top, r.top);
    extent.bottom = Math.max(extent.bottom, r.bottom);
    extent.left = Math.min(extent.left, r.left);
    extent.right = Math.max(extent.right, r.right);
    if (r.top < limits.top || r.bottom > limits.bottom || r.left < limits.left || r.right > limits.right) {
      problems.push(`frame ${f}: "${r.what}" is at x ${r.left.toFixed(0)}–${r.right.toFixed(0)}, y ${r.top.toFixed(0)}–${r.bottom.toFixed(0)} (allowed x ${limits.left}–${limits.right}, y ${limits.top}–${limits.bottom})`);
    }
  }
}

if (stills) {
  const dir = join(paths.work, 'stills');
  mkdirSync(dir, { recursive: true });
  await pg.evaluate(() => document.body.classList.add('still'));
  for (const f of stills) {
    const { rects } = await pg.evaluate((n) => draw(n), f);
    judge(f, rects);
    const file = join(dir, `overlay-${String(f).padStart(4, '0')}.png`);
    await pg.screenshot({ path: file });
    console.log(`overlay: ${file}`);
  }
} else {
  rmSync(paths.overlay, { recursive: true, force: true });
  mkdirSync(paths.overlay, { recursive: true });
  const name = (f) => join(paths.overlay, `${String(f).padStart(4, '0')}.png`);
  let lastKey = null;
  let lastFile = null;
  let shots = 0;
  for (let f = 0; f < tl.frames; f++) {
    const { key, rects } = await pg.evaluate((n) => draw(n), f);
    judge(f, rects);
    if (key === lastKey) {
      linkSync(lastFile, name(f));            // the same picture as the frame before
    } else {
      await pg.screenshot({ path: name(f), omitBackground: true });
      lastKey = key;
      lastFile = name(f);
      shots++;
    }
  }
  report.frames = tl.frames;
  report.seconds = tl.frames / FPS;
  report.rendered = shots;
  report.extent = Object.fromEntries(Object.entries(extent).map(([k, v]) => [k, Math.round(v)]));
  report.limits = limits;
  writeFileSync(paths.overlayReport, JSON.stringify(report, null, 2));
  console.log(`overlay: ${tl.frames} frames (${shots} drawn), type and logo within x ${report.extent.left}–${report.extent.right}, y ${report.extent.top}–${report.extent.bottom}`);
}
await browser.close();
if (problems.length) {
  console.error(`overlay: ${problems.length} placement problem(s) — outside the safe area:`);
  for (const p of problems.slice(0, 12)) console.error(`  ${p}`);
  process.exit(1);
}
