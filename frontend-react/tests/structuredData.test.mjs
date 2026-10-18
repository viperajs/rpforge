import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { buildCatalog, parsePricingPy, parseTiersPy } from '../buildPricing.ts';
import { siteJsonLd } from '../src/lib/structuredData.ts';
import { SOCIAL_PROFILES } from '../src/lib/socials.ts';

const SOURCE = parsePricingPy(readFileSync(new URL('../../backend/pricing.py', import.meta.url), 'utf8'));
const TIERS = parseTiersPy(readFileSync(new URL('../../backend/model_tiers.py', import.meta.url), 'utf8'));
const at = (when) => buildCatalog(SOURCE, new Date(when), undefined, TIERS);
const END = Date.parse(SOURCE.defaultPromoEnd);
const ORIGIN = 'https://www.rpforge.co';
const node = (ld, type) => ld['@graph'].find((n) => n['@type'] === type);

test('the offers are the packs at the price pricing.py charges at build time', () => {
  for (const [when, active] of [[END - 1000, true], [END, false]]) {
    const catalog = at(when);
    const { offers } = node(siteJsonLd(ORIGIN, catalog), 'SoftwareApplication');
    const cents = Object.values(SOURCE.packs).map((p) => (active ? p.launch_cents : p.regular_cents));
    assert.equal(offers['@type'], 'AggregateOffer');
    assert.equal(offers.priceCurrency, 'EUR');
    assert.equal(offers.lowPrice, (Math.min(...cents) / 100).toFixed(2));
    assert.equal(offers.highPrice, (Math.max(...cents) / 100).toFixed(2));
    assert.equal(offers.offerCount, 2);
    assert.deepEqual(offers.offers.map((o) => o.price), cents.map((c) => (c / 100).toFixed(2)));
    assert.deepEqual(offers.offers.map((o) => o.name), Object.values(SOURCE.packs).map((p) => p.label));
    // Launch prices say when they end; regular ones don't.
    assert.equal(offers.offers[0].priceValidUntil, active ? '2026-10-02' : undefined);
  }
  const regular = node(siteJsonLd(ORIGIN, at(END)), 'SoftwareApplication').offers;
  assert.deepEqual([regular.lowPrice, regular.highPrice], ['4.99', '19.99']);
});

test('the Organization names its profiles and the forms the brand is searched by', () => {
  const ld = siteJsonLd(ORIGIN, at(END));
  const org = node(ld, 'Organization');
  assert.equal(org.name, 'RP Forge');
  assert.deepEqual(org.alternateName, ['RPForge']);
  assert.deepEqual(org.sameAs, SOCIAL_PROFILES.map((s) => s.href));
  assert.equal(org['@id'], `${ORIGIN}/#organization`);
  const site = node(ld, 'WebSite');
  assert.equal(site.url, `${ORIGIN}/`);
  assert.ok(site.alternateName.includes('RPForge'));
  assert.deepEqual(site.publisher, { '@id': org['@id'] });
  assert.deepEqual(node(ld, 'SoftwareApplication').publisher, { '@id': org['@id'] });
});

test("the footer's icons cover exactly the profiles", () => {
  const footer = readFileSync(new URL('../src/components/Footer.tsx', import.meta.url), 'utf8');
  const icons = /const ICONS[^{]*\{([\s\S]*?)\n\};/.exec(footer)[1];
  const keys = [...icons.matchAll(/^ {2}(\w+):/gm)].map((m) => m[1]);
  assert.deepEqual(keys, SOCIAL_PROFILES.map((s) => s.label));
});
