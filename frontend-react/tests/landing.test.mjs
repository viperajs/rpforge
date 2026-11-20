import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { LANDING_LASTMOD, LANDING_LINK_LABELS, LANDING_PAGES, OX_LIBRARIES, OX_STACK_LINE, faqJsonLd, landingText } from '../src/lib/landingPages.ts';
import { GUIDE_LINK_LABELS } from '../src/lib/guidePages.ts';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const PATHS = ['/qbcore-script-generator', '/esx-script-generator', '/qbox-script-generator', '/fivem-framework-converter'];
const GENERATORS = PATHS.slice(0, 3);
// What a landing page may link to under Related: the other landing pages and the guides.
const LINKABLE = [...PATHS, ...Object.keys(GUIDE_LINK_LABELS)];
const words = (s) => s.split(/\s+/).filter(Boolean).length;
const everyString = (p) => JSON.stringify(p);

test('the four landing pages, each once', () => {
  assert.deepEqual(LANDING_PAGES.map((p) => p.path), PATHS);
  for (const path of PATHS) assert.ok(LANDING_LINK_LABELS[path], `${path} has a link label`);
});

test('unique titles and meta descriptions of search-result length', () => {
  const titles = new Set(LANDING_PAGES.map((p) => p.title));
  const descriptions = new Set(LANDING_PAGES.map((p) => p.description));
  assert.equal(titles.size, LANDING_PAGES.length);
  assert.equal(descriptions.size, LANDING_PAGES.length);
  for (const p of LANDING_PAGES) {
    assert.ok(p.title.length <= 60, `${p.path} title is ${p.title.length} chars`);
    assert.ok(p.description.length >= 110 && p.description.length <= 160, `${p.path} description is ${p.description.length} chars`);
    assert.ok(p.h1 && p.h1 !== p.title, `${p.path} has its own h1`);
  }
});

test('at least 400 words of prose per page, code and table excluded', () => {
  for (const p of LANDING_PAGES) {
    const n = words(landingText(p));
    assert.ok(n >= 400, `${p.path} has ${n} words`);
  }
});

test('a prompt, a Lua sample, an FAQ and a CTA into ScriptForge on every page', () => {
  for (const p of LANDING_PAGES) {
    assert.ok(p.example.prompt.length > 20, p.path);
    assert.ok(p.example.code.split('\n').length >= 10, p.path);
    assert.ok(p.faq.length >= 4, p.path);
    assert.match(p.cta.to, /^\/scriptforge(\?|$)/, p.path);
    for (const r of p.related) assert.ok(LINKABLE.includes(r) && r !== p.path, `${p.path} → ${r}`);
  }
});

// The ox line (2026-11-20): one plain sentence naming the four libraries, the
// same on the home page and the three generator pages, and no <title> changed
// for it.
test('the generator pages and the home page name the ox stack in one line', () => {
  assert.deepEqual([...OX_LIBRARIES], ['ox_lib', 'ox_target', 'ox_inventory', 'oxmysql']);
  for (const lib of OX_LIBRARIES) assert.ok(OX_STACK_LINE.includes(lib), lib);
  assert.ok(!OX_STACK_LINE.includes('\n') && OX_STACK_LINE.length <= 100, 'one short line');
  for (const p of LANDING_PAGES) {
    assert.equal(p.stackNote, GENERATORS.includes(p.path) ? OX_STACK_LINE : undefined, p.path);
  }
  assert.match(read('../src/pages/Landing.tsx'), /\{page\.stackNote && <p[^>]*>\{page\.stackNote\}<\/p>\}/);
  assert.match(read('../src/pages/Home.tsx'), /<p[^>]*>\{OX_STACK_LINE\}<\/p>/);
  assert.deepEqual(LANDING_PAGES.map((p) => p.title), [
    'QBCore Script Generator — AI FiveM Scripts | RP Forge',
    'ESX Script Generator — AI FiveM Scripts | RP Forge',
    'Qbox Script Generator for qbx_core | RP Forge',
    'FiveM Framework Converter — QBCore, ESX & Qbox | RP Forge',
  ]);
});

// Every library the line names is one the product really writes for: the Qbox
// build profile, the system prompt's stack and the build prompt's integrations.
test('each ox library in the line is in the prompts the builds get', () => {
  const profile = read('../../backend/script_prompt.py');
  const system = read('../../ai/prompts/scriptforge_system.md');
  const generator = read('../../backend/ai_generator.py');
  assert.match(profile, /ox_lib \('@ox_lib\/init\.lua' first in/);
  assert.match(profile, /Items \(ox_inventory\)/);
  assert.match(system, /\*\*Stack:\*\* `ox_lib`, `ox_inventory`, `oxmysql`, `ox_target`\./);
  assert.match(generator, /"ox_target": "Use ox_target for world interactions/);
  assert.match(generator, /"ox_inventory":\s+"Use ox_inventory for item management/);
  assert.match(system, /'@oxmysql\/lib\/MySQL\.lua'/);
});

// The samples are presented as real ScriptForge output: every line must come
// from the recorded model output it names, in order.
test('every Lua sample is copied from the raw output it cites', () => {
  for (const p of LANDING_PAGES) {
    const raw = read(`../../${p.example.source}`);
    const lines = p.example.code.split('\n').filter((l) => !/^\s*-- … .* …$/.test(l));
    if (lines.length === p.example.code.split('\n').length) {
      assert.ok(raw.includes(p.example.code), `${p.path}: sample is not a verbatim excerpt of ${p.example.source}`);
      continue;
    }
    let at = 0;
    for (const line of lines) {
      const found = raw.indexOf(`${line}\n`, at);
      assert.ok(found >= 0, `${p.path}: "${line}" is not in ${p.example.source} after the previous line`);
      at = found + line.length;
    }
  }
});

test('no claims the product cannot back', () => {
  const banned = [/paid script/i, /premium script/i, /tebex/i, /escrow/i, /\btrained\b/i, /fine-?tun/i, /own (ai )?model/i, /our model/i, /guarantee(d|s)? (to|that|it)/i, /\b100%/];
  for (const p of LANDING_PAGES) {
    for (const re of banned) assert.doesNotMatch(everyString(p), re, `${p.path} matches ${re}`);
  }
});

test('the FAQ JSON-LD carries the visible questions and answers', () => {
  for (const p of LANDING_PAGES) {
    const ld = faqJsonLd(p);
    assert.equal(ld['@type'], 'FAQPage');
    assert.deepEqual(ld.mainEntity.map((q) => [q.name, q.acceptedAnswer.text]), p.faq.map((f) => [f.q, f.a]));
  }
});

test('the sitemap lists every landing page with its lastmod', () => {
  const sitemap = read('../public/sitemap.xml');
  for (const path of PATHS) {
    const entry = new RegExp(`<loc>https://www\\.rpforge\\.co${path}</loc>\\s*<lastmod>([^<]+)</lastmod>`).exec(sitemap);
    assert.ok(entry, `${path} is in the sitemap`);
    assert.equal(entry[1], LANDING_LASTMOD, `${path} lastmod`);
  }
  assert.match(LANDING_LASTMOD, /^\d{4}-\d{2}-\d{2}$/);
});

test("vercel.json serves each landing page's prerendered file", () => {
  const { rewrites } = JSON.parse(read('../vercel.json'));
  const own = rewrites.find((r) => r.destination === '/:page/index.html');
  const pages = /^\/:page\(([^)]+)\)$/.exec(own.source)[1].split('|').map((s) => `/${s}`);
  for (const path of PATHS) assert.ok(pages.includes(path), path);
});
