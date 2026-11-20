import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  GUIDE_BY_PATH, GUIDE_LASTMOD, GUIDE_LINK_LABELS, GUIDE_PAGES,
  guideJsonLd, guideSnippets, guideText, inlineParts, plainText,
} from '../src/lib/guidePages.ts';
import { LANDING_PAGES } from '../src/lib/landingPages.ts';
import { APP_PATHS, PUBLIC_PATHS } from '../src/lib/routes.ts';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const words = (s) => s.split(/\s+/).filter(Boolean).length;
const everyString = (p) => JSON.stringify(p);
const page = GUIDE_BY_PATH['/qbcore-vs-qbox'];

/** Where a link inside the site may lead: a prerendered page, or the app. */
const SITE_PATHS = [...PUBLIC_PATHS, ...APP_PATHS, ...LANDING_PAGES.map((p) => p.path), ...GUIDE_PAGES.map((p) => p.path)];
const known = (to) => SITE_PATHS.includes(to.split(/[?#]/)[0]);

test('the guides, each once, with a link label', () => {
  assert.deepEqual(GUIDE_PAGES.map((p) => p.path), ['/qbcore-vs-qbox']);
  for (const p of GUIDE_PAGES) {
    assert.ok(GUIDE_LINK_LABELS[p.path], `${p.path} has a link label`);
    assert.ok(!LANDING_PAGES.some((l) => l.path === p.path), `${p.path} is not also a landing page`);
  }
});

test('unique titles and meta descriptions of search-result length', () => {
  const others = LANDING_PAGES.map((p) => [p.title, p.description]).flat();
  for (const p of GUIDE_PAGES) {
    assert.ok(p.title.length <= 60, `${p.path} title is ${p.title.length} chars`);
    assert.ok(p.description.length >= 110 && p.description.length <= 160, `${p.path} description is ${p.description.length} chars`);
    assert.ok(p.h1 && p.h1 !== p.title, `${p.path} has its own h1`);
    assert.ok(!others.includes(p.title) && !others.includes(p.description), `${p.path} repeats a landing page's head`);
    assert.ok(!p.title.includes('`') && !p.description.includes('`') && !p.h1.includes('`'), 'no code marks in the head');
  }
});

test('QBCore vs Qbox: the brief\'s title, 700 to 1000 words, every topic covered', () => {
  assert.equal(page.h1, 'QBCore vs Qbox: what changes for your scripts');
  assert.match(page.title, /^QBCore vs Qbox: What Changes for Your Scripts/);
  const n = words(guideText(page));
  assert.ok(n >= 700 && n <= 1000, `${n} words`);
  const text = guideText(page);
  for (const topic of [
    "exports['qb-core']:GetCoreObject()", 'exports.qbx_core:GetCoreObject()', 'bridge',
    'QBX.PlayerData', 'ox_inventory', 'lib.callback.register', 'lib.callback.await', 'ox_target',
  ]) assert.ok(text.includes(topic), topic);
  const headings = page.sections.map((s) => s.heading);
  for (const re of [/What Qbox is/, /still works/, /does not exist/, /Player data/, /inventory/i, /Callbacks/, /Common errors/, /Checklist/]) {
    assert.ok(headings.some((h) => re.test(h)), `a section for ${re}`);
  }
  const checklist = page.sections.at(-1).blocks.find((b) => b.kind === 'list');
  assert.ok(checklist.ordered && checklist.items.length >= 4 && checklist.items.length <= 8, 'a short numbered checklist');
});

test('the call to action is the Script Checker, the second link the Qbox generator', () => {
  assert.equal(page.cta.label, 'Check your resource with the free Script Checker');
  assert.equal(page.cta.to, '/fivem-script-checker');
  assert.equal(page.cta.secondary.to, '/qbox-script-generator');
  for (const p of GUIDE_PAGES) {
    for (const to of [p.cta.to, p.cta.secondary.to, ...p.related]) assert.ok(known(to) && to !== p.path, `${p.path} → ${to}`);
  }
  // Every related link has a label to show (lib/pageLinks.ts).
  const labels = read('../src/lib/pageLinks.ts');
  assert.match(labels, /\.\.\.LANDING_LINK_LABELS/);
  assert.match(labels, /\.\.\.GUIDE_LINK_LABELS/);
  assert.match(labels, /\[CHECKER_PATH\]/);
});

// What the call to action says the checker reports is what its rules report.
test('the checker rules the call to action names exist', () => {
  const rules = read('../src/lib/checkerRules.ts');
  for (const id of ['framework-wrong-export', 'manifest-missing-import', 'lua-syntax-error', 'manifest-file-missing']) {
    assert.ok(rules.includes(`id: '${id}'`), id);
  }
  assert.match(read('../../backend/security_scan.py'), /\("qbx_core", "GetCoreObject"\)/);
});

test('snippets are a few lines each, written for the page', () => {
  const snippets = guideSnippets(page);
  assert.ok(snippets.length >= 2 && snippets.length <= 5);
  for (const code of snippets) {
    assert.ok(code.split('\n').length <= 8, `a snippet of ${code.split('\n').length} lines`);
  }
  // Never an excerpt of recorded model output, which the landing pages use.
  for (const l of LANDING_PAGES) {
    for (const code of snippets) assert.ok(!l.example.code.includes(code), 'a snippet copied from a landing sample');
  }
});

test('no vendors, no competitors, none of the words the brief rules out', () => {
  const banned = [
    /ai checker/i, /production[- ]ready/i, /\btrained\b/i, /\bsafe\b/i, /guarantee/i, /benchmark/i,
    /paid script/i, /premium script/i, /tebex/i, /escrow/i, /fine-?tun/i, /own (ai )?model/i, /our model/i, /\b100%/,
    /chatgpt|copilot|cursor|gemini/i,
  ];
  for (const p of GUIDE_PAGES) {
    for (const re of banned) assert.doesNotMatch(everyString(p), re, `${p.path} matches ${re}`);
  }
});

test('sources are official docs and source only, each once', () => {
  const official = /^https:\/\/(docs\.qbox\.re|docs\.qbcore\.org|coxdocs\.dev|github\.com\/Qbox-project)\//;
  for (const p of GUIDE_PAGES) {
    assert.ok(p.sources.length >= 4, p.path);
    assert.equal(new Set(p.sources.map((s) => s.href)).size, p.sources.length);
    for (const s of p.sources) assert.match(s.href, official, s.href);
    assert.match(p.checked, /\d{1,2} \w+ \d{4}/);
  }
});

test('inline code marks: balanced in every string, split and stripped', () => {
  assert.deepEqual(inlineParts('Use `a.b` and `c`.'), [
    { code: false, text: 'Use ' }, { code: true, text: 'a.b' }, { code: false, text: ' and ' },
    { code: true, text: 'c' }, { code: false, text: '.' },
  ]);
  assert.deepEqual(inlineParts('`x` first'), [{ code: true, text: 'x' }, { code: false, text: ' first' }]);
  assert.deepEqual(inlineParts('plain'), [{ code: false, text: 'plain' }]);
  assert.equal(plainText('Use `a.b`.'), 'Use a.b.');
  const strings = [];
  JSON.stringify(page, (_, v) => { if (typeof v === 'string') strings.push(v); return v; });
  for (const s of strings) {
    if (s.includes('\n')) continue; // a code snippet
    assert.equal((s.match(/`/g) ?? []).length % 2, 0, `unbalanced code marks in "${s}"`);
  }
});

test('the Article JSON-LD carries the visible headline and the canonical URL', () => {
  const ld = guideJsonLd(page, 'https://www.rpforge.co');
  assert.equal(ld['@type'], 'Article');
  assert.equal(ld.headline, page.h1);
  assert.equal(ld.description, page.description);
  assert.equal(ld.mainEntityOfPage, 'https://www.rpforge.co/qbcore-vs-qbox');
  assert.equal(ld.dateModified, GUIDE_LASTMOD);
  assert.deepEqual(ld.publisher, { '@id': 'https://www.rpforge.co/#organization' });
});

test('the sitemap lists every guide with its lastmod', () => {
  const sitemap = read('../public/sitemap.xml');
  for (const p of GUIDE_PAGES) {
    const entry = new RegExp(`<loc>https://www\\.rpforge\\.co${p.path}</loc>\\s*<lastmod>([^<]+)</lastmod>`).exec(sitemap);
    assert.ok(entry, `${p.path} is in the sitemap`);
    assert.equal(entry[1], GUIDE_LASTMOD, `${p.path} lastmod`);
  }
  assert.match(GUIDE_LASTMOD, /^\d{4}-\d{2}-\d{2}$/);
});

test("vercel.json serves each guide's prerendered file", () => {
  const { rewrites } = JSON.parse(read('../vercel.json'));
  const own = rewrites.find((r) => r.destination === '/:page/index.html');
  const pages = /^\/:page\(([^)]+)\)$/.exec(own.source)[1].split('|').map((s) => `/${s}`);
  for (const p of GUIDE_PAGES) assert.ok(pages.includes(p.path), p.path);
});

test('the guide has its route, head tags, prerender entry and a footer link', () => {
  assert.match(read('../src/lib/seo.ts'), /GUIDE_PAGES\.map\(\(p\) => \[p\.path, \{ title: p\.title, description: p\.description, path: p\.path \}\]\)/);
  assert.match(read('../src/prerender.tsx'), /GUIDE_PAGES\.map\(\(p\) => \(\{\s*path: p\.path,\s*title: p\.title,\s*description: p\.description,\s*jsonLd: \[site, guideJsonLd\(p, SITE_URL\)\]/);
  assert.match(read('../src/components/Footer.tsx'), /GUIDE_PAGES\.map\(\(p\) => \(\{ to: p\.path, label: GUIDE_LINK_LABELS\[p\.path\] \}\)\)/);
  // The pages a reader would come from link to it.
  const linking = LANDING_PAGES.filter((p) => p.related.includes('/qbcore-vs-qbox')).map((p) => p.path);
  assert.deepEqual(linking, ['/qbcore-script-generator', '/qbox-script-generator', '/fivem-framework-converter']);
});
