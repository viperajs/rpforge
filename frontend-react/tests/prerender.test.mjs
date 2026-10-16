import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { applyHead, injectApp, noindexHead, pageFile, routeFile, SITE_URL } from '../prerender.ts';

const INDEX = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const ROUTE = {
  path: '/esx-script-generator',
  title: 'ESX Script Generator & more | RP Forge',
  description: 'Say "buy a coffee" <now>.',
  jsonLd: { '@type': 'FAQPage', name: '</script><script>alert(1)</script>' },
};

const attr = (html, re) => re.exec(html)?.[1];

test('applyHead swaps every per-page tag of the real index.html', () => {
  const html = applyHead(INDEX, ROUTE);
  const url = `${SITE_URL}${ROUTE.path}`;
  assert.equal(attr(html, /<title>([^<]*)<\/title>/), 'ESX Script Generator &amp; more | RP Forge');
  assert.equal(attr(html, /<meta\s+name="description"\s+content="([^"]*)"/), 'Say &quot;buy a coffee&quot; &lt;now&gt;.');
  assert.equal(attr(html, /<link rel="canonical" href="([^"]*)"/), url);
  assert.equal(attr(html, /<meta property="og:url" content="([^"]*)"/), url);
  assert.equal(attr(html, /<meta property="og:title" content="([^"]*)"/), 'ESX Script Generator &amp; more | RP Forge');
  assert.equal(attr(html, /<meta\s+property="og:description"\s+content="([^"]*)"/), 'Say &quot;buy a coffee&quot; &lt;now&gt;.');
  assert.equal(attr(html, /<meta name="twitter:title" content="([^"]*)"/), 'ESX Script Generator &amp; more | RP Forge');
  assert.equal(attr(html, /<meta\s+name="twitter:description"\s+content="([^"]*)"/), 'Say &quot;buy a coffee&quot; &lt;now&gt;.');
  // Nothing of the homepage's own head is left on the page.
  assert.ok(!html.includes(`href="${SITE_URL}/"`));
  assert.ok(!html.includes(`content="${SITE_URL}/"`));
  // Exactly one title, one description, one canonical.
  assert.equal(html.match(/<title>/g).length, 1);
  assert.equal(html.match(/name="description"/g).length, 1);
  assert.equal(html.match(/rel="canonical"/g).length, 1);
});

test('JSON-LD lands in the head, in order, and cannot close its script element', () => {
  const site = { '@type': 'Organization', name: 'RP Forge' };
  const html = applyHead(INDEX, { ...ROUTE, jsonLd: [site, ROUTE.jsonLd] });
  const head = html.slice(0, html.indexOf('</head>'));
  const blocks = [...head.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)];
  assert.equal(blocks.length, 2); // the site's own graph + the page's FAQ
  assert.deepEqual(JSON.parse(blocks[0][1]), site);
  assert.deepEqual(JSON.parse(blocks[1][1]), ROUTE.jsonLd);
  assert.ok(!blocks[1][1].includes('</script'));
  // A single object is one block; index.html itself carries none (the build adds it).
  assert.equal([...applyHead(INDEX, ROUTE).matchAll(/application\/ld\+json/g)].length, 1);
  assert.ok(!INDEX.includes('<script type="application/ld+json">'));
});

test('a template without the expected tags fails the build instead of shipping wrong tags', () => {
  assert.throws(() => applyHead(INDEX.replace(/<link rel="canonical"[^>]*>/, ''), ROUTE), /canonical/);
  assert.throws(() => applyHead(INDEX.replace(/<title>[^<]*<\/title>/, ''), ROUTE), /title/);
});

test('injectApp fills the one empty root', () => {
  const html = injectApp(INDEX, '<main><h1>Hi</h1></main>');
  assert.ok(html.includes('<div id="root"><main><h1>Hi</h1></main></div>'));
  assert.throws(() => injectApp(html, '<p>again</p>'), /exactly one empty #root/);
});

test('routeFile maps a slug to its directory index and refuses anything else', () => {
  assert.equal(routeFile('/fivem-framework-converter'), 'fivem-framework-converter/index.html');
  for (const bad of ['/', '/../x', '/a/b', 'esx', '/ESX', '/a-']) assert.throws(() => routeFile(bad), bad);
});

test('pageFile puts the homepage at dist/index.html and the rest in their directories', () => {
  assert.equal(pageFile('/'), 'index.html');
  assert.equal(pageFile('/pricing'), 'pricing/index.html');
  assert.throws(() => pageFile('/a/b'));
});

test('noindexHead takes a page out of the index: noindex, no canonical, its own title', () => {
  const html = noindexHead(INDEX, 'Page not found | RP Forge');
  assert.equal(attr(html, /<meta name="robots" content="([^"]*)"/), 'noindex');
  assert.ok(!/rel="canonical"/.test(html));
  assert.equal(attr(html, /<title>([^<]*)<\/title>/), 'Page not found | RP Forge');
  assert.equal(html.match(/name="robots"/g).length, 1);
  // Without a title it keeps the template's (the app shell: RouteSeo sets it).
  assert.equal(attr(noindexHead(INDEX), /<title>([^<]*)<\/title>/), attr(INDEX, /<title>([^<]*)<\/title>/));
  assert.throws(() => noindexHead(html), /canonical/);
});
