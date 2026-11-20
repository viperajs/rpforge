import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { APP_PATHS, PUBLIC_PATHS } from '../src/lib/routes.ts';
import { LANDING_PAGES } from '../src/lib/landingPages.ts';
import { GUIDE_PAGES } from '../src/lib/guidePages.ts';
import { rewriteFor } from '../prerender.ts';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const { rewrites } = JSON.parse(read('../vercel.json'));
const PRERENDERED = [...PUBLIC_PATHS, ...LANDING_PAGES.map((p) => p.path), ...GUIDE_PAGES.map((p) => p.path)];

test('vercel.json gives every public page its prerendered file and every app page the shell', () => {
  for (const path of PRERENDERED) {
    assert.equal(rewriteFor(path, rewrites), path === '/' ? null : `${path}/index.html`, path);
  }
  for (const path of APP_PATHS) assert.equal(rewriteFor(path, rewrites), '/app.html', path);
  // Nothing else is mapped: an unknown path gets dist/404.html with a 404.
  const mapped = rewrites.flatMap((r) => /\(([^()]+)\)/.exec(r.source)[1].split('|').map((s) => `/${s}`));
  assert.deepEqual(mapped.sort(), [...PRERENDERED.filter((p) => p !== '/'), ...APP_PATHS].sort());
  assert.ok(!rewrites.some((r) => r.source.includes('.*')), 'no catch-all rewrite');
  for (const path of ['/nope', '/pricing/extra', '/scriptforgex', '/xpricing', '/dashboard/x']) {
    assert.equal(rewriteFor(path, rewrites), null, path);
  }
});

test("every route App.tsx declares is a public or an app page", () => {
  const app = read('../src/App.tsx');
  const declared = [...app.matchAll(/<Route path="([^"]+)"/g)].map((m) => m[1]).filter((p) => p !== '*');
  assert.ok(declared.length >= 10);
  for (const path of declared) {
    assert.ok([...PUBLIC_PATHS, ...APP_PATHS].includes(path), `${path} has no entry in lib/routes.ts`);
  }
  assert.match(app, /LANDING_PAGES\.map\(\(p\) => <Route key=\{p\.path\} path=\{p\.path\}/);
  assert.match(app, /GUIDE_PAGES\.map\(\(p\) => <Route key=\{p\.path\} path=\{p\.path\}/);
});

test('the sitemap lists exactly the prerendered pages, robots.txt points at it', () => {
  const locs = [...read('../public/sitemap.xml').matchAll(/<loc>https:\/\/www\.rpforge\.co([^<]*)<\/loc>/g)].map((m) => m[1]);
  assert.deepEqual([...locs].sort(), [...PRERENDERED].sort());
  const robots = read('../public/robots.txt');
  assert.match(robots, /^Sitemap: https:\/\/www\.rpforge\.co\/sitemap\.xml$/m);
  for (const path of PRERENDERED) assert.ok(!new RegExp(`^Disallow: ${path}$`, 'm').test(robots), path);
});

test('rewriteFor refuses a rewrite form it does not understand', () => {
  assert.throws(() => rewriteFor('/a', [{ source: '/:path*', destination: '/x' }]), /unsupported/);
});

test('the production vercel.app alias redirects permanently to www, nothing else is redirected', () => {
  const { redirects } = JSON.parse(read('../vercel.json'));
  assert.deepEqual(redirects, [{
    source: '/:path*',
    has: [{ type: 'host', value: 'rpforge.vercel.app' }],
    destination: 'https://www.rpforge.co/:path*',
    permanent: true,
  }]);
});
