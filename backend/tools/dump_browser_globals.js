/* Regenerate backend/data/browser_globals.json — every name a bare identifier
 * can resolve to at the top level of a classic <script> in Chromium.
 *
 *   NODE_PATH=<dir containing playwright> node backend/tools/dump_browser_globals.js
 *
 * js_scope (rule nui-undeclared-identifier) treats these names as declared.
 * The page is served from a secure https origin (a Playwright route), the way
 * FiveM serves NUI from https://cfx-nui-<resource>/: about:blank is not a
 * secure context and lacks caches, cookieStore, crypto.subtle's siblings and
 * the rest of the secure-only API surface (985 names instead of ~1220).
 *
 * The names are the own properties of window and of its whole prototype chain
 * (Window.prototype, WindowProperties, EventTarget.prototype, Object.prototype).
 * A current Chromium is newer than FiveM's CEF, so the list is a superset:
 * the safe direction for the rule (no false positives; at worst a very new API
 * that CEF lacks is not reported).
 *
 * Manual tool, not run in CI: it needs Playwright and its Chromium build.
 */
'use strict';

const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const OUT = path.join(__dirname, '..', 'data', 'browser_globals.json');
const ORIGIN = 'https://cfx-nui-probe';

(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    await page.route(`${ORIGIN}/**`, (route) => route.fulfill({
      status: 200,
      contentType: 'text/html',
      body: '<!DOCTYPE html><html><head><meta charset="UTF-8"></head><body></body></html>',
    }));
    await page.goto(`${ORIGIN}/index.html`);
    const probe = await page.evaluate(() => {
      const names = new Set();
      for (let o = window; o; o = Object.getPrototypeOf(o)) {
        Object.getOwnPropertyNames(o).forEach((n) => names.add(n));
      }
      return {
        userAgent: navigator.userAgent,
        secureContext: window.isSecureContext,
        names: [...names].filter((n) => /^[A-Za-z_$][\w$]*$/.test(n)).sort(),
      };
    });
    if (!probe.secureContext) {
      throw new Error('probe page is not a secure context; the list would miss secure-only APIs');
    }
    const version = require('playwright/package.json').version;
    const data = {
      source: `Chromium (Playwright ${version}), secure origin ${ORIGIN}/`,
      userAgent: probe.userAgent,
      secureContext: probe.secureContext,
      count: probe.names.length,
      names: probe.names,
    };
    fs.mkdirSync(path.dirname(OUT), { recursive: true });
    fs.writeFileSync(OUT, JSON.stringify(data, null, 0) + '\n');
    process.stdout.write(`wrote ${path.relative(process.cwd(), OUT)} (${data.count} names)\n`);
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
