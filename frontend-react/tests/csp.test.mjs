import test from 'node:test';
import assert from 'node:assert/strict';
import { buildCsp, injectCsp, inlineScriptsOf, scriptHash } from '../csp.ts';

const PAGE = `<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <script async src="https://www.googletagmanager.com/gtag/js?id=G-X"></script>
    <script>alert(1)</script>
    <script type="application/ld+json">{"@type": "Organization"}</script>
    <script type="module" crossorigin src="/assets/index-abc.js"></script>
  </head>
  <body><div id="root"></div></body>
</html>`;

const directives = (csp) => Object.fromEntries(csp.split(';').map((d) => {
  const [name, ...values] = d.trim().split(/\s+/);
  return [name, values];
}));

test('scriptHash: the base64 SHA-256 the browser compares against', () => {
  // printf 'alert(1)' | openssl dgst -sha256 -binary | base64
  assert.equal(scriptHash('alert(1)'), "'sha256-bhHHL3z2vDgxUt0W3dWQOrprscmda2Y5pLsLg4GF+pI='");
});

test('inlineScriptsOf: only inline scripts that run — not src=, not JSON-LD data blocks', () => {
  assert.deepEqual(inlineScriptsOf(PAGE), ['alert(1)']);
});

test('buildCsp: scripts by hash and named origin only, the API in connect-src', () => {
  const d = directives(buildCsp({ apiOrigin: 'https://api.example.com', inlineScripts: ['alert(1)'] }));
  assert.ok(d['script-src'].includes("'self'"));
  assert.ok(d['script-src'].includes("'sha256-bhHHL3z2vDgxUt0W3dWQOrprscmda2Y5pLsLg4GF+pI='"));
  assert.ok(!d['script-src'].includes("'unsafe-inline'"));
  assert.ok(!d['script-src'].includes("'unsafe-eval'"));
  assert.ok(d['connect-src'].includes('https://api.example.com'));
  assert.deepEqual(d['object-src'], ["'none'"]);
  assert.deepEqual(d['base-uri'], ["'self'"]);
  assert.ok(d['frame-src'].includes('https://accounts.google.com/gsi/'));
  assert.equal(d['frame-ancestors'], undefined);   // ignored in a <meta>; sent as a header (vercel.json)
  // Screenshots are shown from object URLs: the composer's shrunk copy, and a
  // sent one fetched with the login header (src/lib/imageApi.ts).
  assert.ok(d['img-src'].includes('blob:'));
});

test('injectCsp: the meta right after the charset, before every script', () => {
  const html = injectCsp(PAGE, 'https://api.example.com/');
  const meta = html.indexOf('http-equiv="Content-Security-Policy"');
  assert.ok(meta > html.indexOf('<meta charset="UTF-8" />'));
  assert.ok(meta < html.indexOf('<script'));
  assert.ok(html.includes('https://api.example.com;') || html.includes('https://api.example.com '));
});

test('injectCsp: a page without a charset meta still gets the policy first in <head>', () => {
  const html = injectCsp('<html><head><script>alert(1)</script></head></html>', 'http://localhost:8000');
  assert.ok(html.indexOf('Content-Security-Policy') < html.indexOf('<script'));
});

test('images and media: this site, object and data URLs, and Google Analytics — never a whole scheme', () => {
  const d = directives(buildCsp({ apiOrigin: 'https://api.example.com', inlineScripts: [] }));
  // Everything the pages show: files of the site itself (framework logos,
  // icons), data: (the admin panel's QR code, inline SVG), blob: (screenshots),
  // and the image requests Google Analytics may fall back to.
  assert.deepEqual(d['img-src'], ["'self'", 'data:', 'blob:', 'https://*.google-analytics.com', 'https://*.googletagmanager.com']);
  assert.deepEqual(d['media-src'], ["'self'", 'blob:']);
});

test('no directive allows every https site', () => {
  // Until 2026-11-10 img-src and media-src ended in `https:` — an injected
  // <img src="https://anywhere/?stolen"> would have loaded.
  const d = directives(buildCsp({ apiOrigin: 'https://api.example.com', inlineScripts: ['alert(1)'] }));
  for (const [name, values] of Object.entries(d)) {
    for (const value of values) {
      assert.ok(!['https:', 'http:', '*', 'https://*', 'http://*'].includes(value), `${name} allows ${value}`);
    }
  }
});
