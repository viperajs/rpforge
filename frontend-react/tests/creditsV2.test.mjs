import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  actionCost, actionPrice, buildPrice, convertPrice, freeStart, isMetered, isV2Catalog, landingCta, legacyPlanNote,
  parseCatalogV2, parsePrices, perCredit, planName, priceLabel, pricingDescription, rolloverLine, sameV2Prices,
  scheduledStart, signupNote, termsV2, threadHasScreenshots, toolPrices, usageLine,
} from '../src/lib/creditsV2.ts';
import { buildV2Live, liveCatalogV2 } from '../buildCreditsV2.ts';
import { formatPrice } from '../src/lib/catalog.ts';
import { parsePricingPy, readBuildCatalog, serverPrices } from '../buildPricing.ts';
import { LANDING_PAGES } from '../src/lib/landingPages.ts';
import { siteJsonLd } from '../src/lib/structuredData.ts';
import { v2MarginTone, v2StatusText } from '../src/lib/adminFormat.ts';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

// GET /credits/packs as backend main.credit_packs answers once the server is
// on credits v2 (pricing.v2_catalog + credits_v2.actions_table), at the
// committed defaults: one credit EUR 0.05, a Standard build 10 credits.
const TIERS = {
  standard: { label: 'Standard', credits: 10 },
  plus: { label: 'Pro', credits: 40 },
  pro: { label: 'RPForge 2.0', credits: 80 },
};
const V2 = {
  credits_v2: { status: 'live', live: true, starts_at: '2026-12-31T22:00:00Z' },
  currency: 'eur',
  credit_value_cents: 5,
  packs: [{ key: 'starter', label: 'Starter', amount_cents: 499, currency: 'eur', credits: 90 }],
  plans: [
    { key: 'basic', label: 'Basic', amount_cents: 999, currency: 'eur', credits: 190, rollover_cap: 190 },
    { key: 'pro', label: 'Pro', amount_cents: 2499, currency: 'eur', credits: 530, rollover_cap: 530 },
    { key: 'max', label: 'Max', amount_cents: 4999, currency: 'eur', credits: 1170, rollover_cap: 1170 },
  ],
  rollover_pct: 100,
  signup_credits: 10,
  server_now: '2027-01-02T10:00:00Z',
  tiers: TIERS,
  actions: [
    { key: 'build:standard', label: 'Standard build or update', credits: 10, up_to: false, note: null },
    { key: 'build:plus', label: 'Pro build or update', credits: 40, up_to: false, note: null },
    { key: 'build:pro', label: 'RPForge 2.0 build or update', credits: 80, up_to: false, note: null },
    { key: 'screenshot:standard', label: 'Screenshot → script, Standard', credits: 12, up_to: false, note: null },
    { key: 'screenshot:pro', label: 'Screenshot → script, RPForge 2.0', credits: 84, up_to: false, note: null },
    { key: 'fix:standard', label: 'Fix my script, Standard', credits: 8, up_to: true, note: 'up to 20 for a resource over 60 KB' },
    { key: 'convert:standard', label: 'Convert a single file', credits: 6, up_to: true, note: 'up to 14 for a very large file' },
    { key: 'convert:plus', label: 'Convert a whole resource', credits: 30, up_to: true, note: 'up to 70 for a very large resource' },
    { key: 'ui_edit', label: 'Design mode: change one element', credits: 6, up_to: false, note: null },
    { key: 'ui_redesign', label: 'Design mode: a new design', credits: 12, up_to: false, note: null },
    { key: 'handling', label: 'Handling Tuner: one vehicle', credits: 4, up_to: false, note: null },
    { key: 'plan', label: 'Plan (before you build)', credits: 0, up_to: false, note: null },
  ],
  legacy_plans_until: '2027-03-31T21:00:00Z',
};
const copyOf = (value) => JSON.parse(JSON.stringify(value));

// The old catalog, as the same endpoint answers before the switch: what
// backend/pricing.py sets, with the block a server with the flag on adds.
const OLD = { ...readBuildCatalog(new URL('..', import.meta.url).pathname, {}), server_now: '2026-12-20T10:00:00Z' };
const SCHEDULED = { ...OLD, credits_v2: { status: 'scheduled', live: false, starts_at: '2026-12-31T22:00:00Z' } };

test('the new pricing is shown only when the server itself says it is live', () => {
  assert.equal(isV2Catalog(V2), true);
  for (const notLive of [OLD, SCHEDULED, null, undefined, {}, 'live', { credits_v2: true },
    { credits_v2: { status: 'live' } }, { credits_v2: { live: true } }, { credits_v2: { status: 'live', live: 'true' } },
    { credits_v2: { status: 'scheduled', live: true } }, { credits_v2: { status: 'off', live: false } }]) {
    assert.equal(isV2Catalog(notLive), false, JSON.stringify(notLive)?.slice(0, 60));
    // The build asks the same question of the same payload (buildCreditsV2.ts).
    assert.equal(buildV2Live(notLive), false);
  }
  assert.equal(buildV2Live(V2), true);
  // The old page re-reads the catalog at the start a scheduled server names.
  assert.equal(scheduledStart(SCHEDULED), '2026-12-31T22:00:00Z');
  for (const none of [OLD, V2, null, { credits_v2: { status: 'scheduled', live: false, starts_at: 'soon' } },
    { credits_v2: { status: 'scheduled', live: false } }, { credits_v2: { status: 'off', live: false, starts_at: '2026-12-31T22:00:00Z' } }]) {
    assert.equal(scheduledStart(none), null);
  }
});

test('the v2 catalog is read field by field, or not at all', () => {
  assert.deepEqual(parseCatalogV2(copyOf(V2)), V2);
  const broken = (change) => { const c = copyOf(V2); change(c); return c; };
  for (const [why, bad] of [
    ['the old catalog', OLD],
    ['a scheduled server', SCHEDULED],
    ['no packs', broken((c) => { c.packs = []; })],
    ['no plans', broken((c) => { c.plans = []; })],
    ['a plan without a price', broken((c) => { delete c.plans[1].amount_cents; })],
    ['a free plan', broken((c) => { c.plans[0].amount_cents = 0; })],
    ['a plan with half a credit', broken((c) => { c.plans[0].credits = 190.5; })],
    ['a rollover above the plan', broken((c) => { c.plans[0].rollover_cap = 191; })],
    ['a pack without a currency', broken((c) => { c.packs[0].currency = ''; })],
    ['no tier prices', broken((c) => { delete c.tiers.pro; })],
    ['a tier that costs nothing', broken((c) => { c.tiers.standard.credits = 0; })],
    ['no signup credits', broken((c) => { c.signup_credits = 0; })],
    ['an action without a label', broken((c) => { c.actions[0].label = ''; })],
    ['an action with a negative price', broken((c) => { c.actions[0].credits = -1; })],
    ['no action table', broken((c) => { delete c.actions; })],
    ['no grace date', broken((c) => { c.legacy_plans_until = 'later'; })],
    ['no start', broken((c) => { c.credits_v2.starts_at = ''; })],
  ]) {
    assert.throws(() => parseCatalogV2(bad), /Invalid credit catalog/, why);
  }
});

test('the server\'s catalog replaces the build\'s only when it quotes something else', () => {
  const later = { ...copyOf(V2), server_now: '2027-02-01T00:00:00Z' };
  assert.equal(sameV2Prices(V2, later), true);
  const change = (edit) => { const c = copyOf(V2); edit(c); return sameV2Prices(V2, c); };
  assert.equal(change((c) => { c.plans[1].credits = 540; }), false);
  assert.equal(change((c) => { c.plans[1].amount_cents = 2599; }), false);
  assert.equal(change((c) => { c.plans[1].rollover_cap = 265; }), false);
  assert.equal(change((c) => { c.packs[0].credits = 70; }), false);
  assert.equal(change((c) => { c.plans.pop(); }), false);
  assert.equal(change((c) => { c.tiers.standard.credits = 11; }), false);
  assert.equal(change((c) => { c.actions[5].credits = 9; }), false);
  assert.equal(change((c) => { c.actions[5].up_to = false; }), false);
  assert.equal(change((c) => { c.signup_credits = 11; }), false);
  assert.equal(change((c) => { c.legacy_plans_until = '2027-04-30T21:00:00Z'; }), false);
});

test('the build takes the v2 catalog from the API\'s answer only when it is live, and never fails', async () => {
  assert.deepEqual(liveCatalogV2(V2), V2);
  assert.equal(liveCatalogV2(OLD), null);
  assert.equal(liveCatalogV2(SCHEDULED), null);
  // An API that could not be read (fetchServerCatalog's null) or answered junk.
  for (const unread of [null, undefined, {}, 'down', 503]) assert.equal(liveCatalogV2(unread), null);
  // One request serves the 2027 prices and this: vite.config.ts hands the
  // answer on, and a dev server never asks (serverCatalog is null there).
  const config = read('../vite.config.ts');
  assert.match(config, /const serverCatalog = command === 'build' \? await fetchServerCatalog\(apiUrl\) : null;/);
  assert.match(config, /const catalogV2 = liveCatalogV2\(serverCatalog\);/);
  assert.match(config, /__BUILD_CATALOG_V2__: JSON\.stringify\(catalogV2\)/);
  // Vite loads the emitted vite.config.js before the .ts: it must say the same (tsc -b writes it).
  const emitted = read('../vite.config.js');
  assert.match(emitted, /const catalogV2 = liveCatalogV2\(serverCatalog\);/);
  assert.match(emitted, /__BUILD_CATALOG_V2__: JSON\.stringify\(catalogV2\)/);
  assert.match(read('../buildCreditsV2.js'), /export function liveCatalogV2\(serverCatalog\)/);
  // main's own read of that answer leaves a v2 catalog alone: it has no
  // prices_2027 block, so the old catalog stays pricing.py's.
  assert.equal(serverPrices(V2, parsePricingPy(read('../../backend/pricing.py'))), null);
  // The bundle reads it through the parser, so a payload it can't read is "not live".
  assert.match(read('../src/lib/buildCatalogV2.ts'), /__BUILD_CATALOG_V2__ === null \? null : parseCatalogV2\(__BUILD_CATALOG_V2__\)/);
});

test('"This will use ~N credits (balance: M)" before every paid action', () => {
  assert.equal(usageLine(10, 190), 'This will use ~10 credits (balance: 190).');
  assert.equal(usageLine(1, 0), 'This will use ~1 credit (balance: 0).');
  // The balance is left out while it is unknown, never guessed.
  assert.equal(usageLine(80, null), 'This will use ~80 credits.');
  // Trial credits a Standard action can use are named beside the balance.
  assert.equal(usageLine(10, 40, { trial: 50 }), 'This will use ~10 credits (balance: 40 + 50 trial).');
  assert.equal(usageLine(10, 40, { trial: 0 }), 'This will use ~10 credits (balance: 40).');
  // A metered action: the number is the most it can cost.
  assert.equal(usageLine(30, 190, { metered: true }),
    'This will use ~30 credits (balance: 190). You pay for what the run really uses, never more than 30.');
  assert.equal(priceLabel(30, true), 'up to 30 credits');
  assert.equal(priceLabel(30, false), '30 credits');
  assert.equal(priceLabel(1, false), '1 credit');

  // Where it is shown, and only once GET /credits/prices says credits_v2:
  // the composer (build, convert, fix), the plan card's Generate, Design mode
  // (an edit and a new design) and the Handling Tuner.
  const composer = read('../src/components/chat/Composer.tsx');
  assert.match(composer, /const v2 = !!p\.prices\?\.credits_v2;/);
  assert.match(composer, /const usage = v2 && paidCost !== null && p\.signedIn\s*\n\s*\? usageLine\(/);
  assert.match(composer, /\{usage && <p className="chat-hint" aria-live="polite">\{usage\}<\/p>\}/);
  const chat = read('../src/pages/ScriptForge.tsx');
  assert.match(chat, /generateNote: prices\?\.credits_v2 && cost !== null && token/);
  const design = read('../src/components/chat/DesignMode.tsx');
  assert.match(design, /prices\?\.credits_v2 && cost > 0\s*\n\s*\? usageLine\(cost, balance, \{ trial: trialBalance\?\.credits \}\) : null/);
  assert.match(design, /usage\(price\)/);
  assert.match(design, /usage\(info\.redesign_credits\)/);
  const tuner = read('../src/pages/HandlingTuner.tsx');
  assert.match(tuner, /\{v2 && token\s*\n\s*\? `\$\{usageLine\(tuneCost, credits, \{ trial: trial\?\.credits \}\)\} Charged only when the tuned file is delivered\.`/);
});

test('GET /credits/prices: the actions outside the tiers, and which ones follow real usage', () => {
  const live = {
    credits_v2: true, handling: 4, ui_edit: 6, ui_redesign: 12, metered: ['fix', 'convert', 'parts'],
    terms_version: '2027-01-01', starts_at: '2026-12-31T22:00:00Z', legacy_plans_until: '2027-03-31T21:00:00Z',
    signup_credits: 10, standard_build: 10,
  };
  const before = { credits_v2: false, handling: 1, ui_edit: 1, ui_redesign: 2, metered: [] };
  assert.deepEqual(parsePrices(live), live);
  assert.deepEqual(parsePrices(before), before);
  for (const bad of [null, undefined, '<html>', {}, { ...live, credits_v2: 'yes' }, { ...live, handling: 0 },
    { ...live, ui_edit: 1.5 }, { ...live, metered: 'fix' }, { ...live, metered: [1] }]) {
    assert.equal(parsePrices(bad), null);
  }
  assert.equal(isMetered(live, 'fix'), true);
  assert.equal(isMetered(live, 'convert'), true);
  assert.equal(isMetered(live, 'parts'), true);
  assert.equal(isMetered(live, 'build'), false);
  // Never before the switch, whatever a payload lists; never without an answer.
  assert.equal(isMetered({ ...before, metered: ['fix'] }, 'fix'), false);
  assert.equal(isMetered(null, 'fix'), false);
});

test('a build\'s price is its screenshot price when the turn uses screenshots', () => {
  const v2 = { credits: 10, screenshot_credits: 12 };
  assert.equal(buildPrice(v2, false), 10);
  assert.equal(buildPrice(v2, true), 12);
  // Before the switch the server sends no screenshot price: no extra credits.
  assert.equal(buildPrice({ credits: 1 }, true), 1);
  // An account's free first build on Pro: one price, never with screenshots.
  assert.equal(buildPrice({ credits: 2, first_build_credits: 1 }, false), 1);
  assert.equal(buildPrice({ credits: 2, first_build_credits: 1 }, true), 2);
  assert.equal(buildPrice(null, true), null);
  assert.equal(buildPrice(undefined, false), null);

  const text = (id) => ({ id, role: 'user', kind: 'text' });
  const shot = (id, available = true) => ({ id, role: 'user', kind: 'text', images: [{ id: 'a', available }] });
  const build = (id, generation = 7) => ({ id, role: 'assistant', kind: 'build', generation_id: generation });
  const plan = (id) => ({ id, role: 'assistant', kind: 'plan' });
  assert.equal(threadHasScreenshots([]), false);
  assert.equal(threadHasScreenshots([text(1), plan(2)]), false);
  // Generate on a plan made from a screenshot: the build will be sent it.
  assert.equal(threadHasScreenshots([shot(1), plan(2)]), true);
  // After a delivered build the screenshot is not sent again.
  assert.equal(threadHasScreenshots([shot(1), plan(2), build(3), text(4)]), false);
  assert.equal(threadHasScreenshots([shot(1), build(2), shot(3), plan(4)]), true);
  // A failed build (no generation) delivered nothing: the screenshots still count.
  assert.equal(threadHasScreenshots([shot(1), build(2, null), text(3)]), true);
  // One the server has deleted no longer counts.
  assert.equal(threadHasScreenshots([shot(1, false), plan(2)]), false);
});

test('a conversion is priced by the size of the code, like the server prices it', () => {
  const tier = { credits: 6, convert: [{ max_chars: 20000, credits: 6 }, { max_chars: 60000, credits: 10 }, { max_chars: 200000, credits: 14 }] };
  assert.equal(convertPrice(tier, 0), 6);
  assert.equal(convertPrice(tier, 20000), 6);
  assert.equal(convertPrice(tier, 20001), 10);
  assert.equal(convertPrice(tier, 60001), 14);
  // Past every bracket: the last one (the server's cap refuses bigger input anyway).
  assert.equal(convertPrice(tier, 900000), 14);
  // Brackets in any order.
  assert.equal(convertPrice({ credits: 6, convert: [...tier.convert].reverse() }, 30000), 10);
  // Before the switch: the tier's own price, whatever the size.
  assert.equal(convertPrice({ credits: 1 }, 500000), 1);
  assert.equal(convertPrice({ credits: 4, convert: null }, 5), 4);
  // The converter's own minimum, not what a build on the tier costs.
  assert.equal(convertPrice({ credits: 2, convert_credits: 4, convert: null }, 5), 4);
  assert.equal(convertPrice(null, 5), null);
});

test('the Pricing page: plans, the Starter pack and what actions cost, in the server\'s numbers', () => {
  assert.equal(perCredit(999, 190, 'eur'), '€0.053');
  assert.equal(perCredit(4999, 1170, 'eur'), '€0.043');
  assert.equal(perCredit(499, 90, 'eur'), '€0.055');
  assert.equal(actionCost(V2.actions[0]), '10 credits');
  assert.equal(actionCost(V2.actions[5]), 'up to 8 credits');
  assert.equal(actionCost(V2.actions.at(-1)), 'Free');
  assert.equal(actionCost({ key: 'x', label: 'x', credits: 1, up_to: false, note: null }), '1 credit');
  assert.equal(rolloverLine(V2.plans[0]), 'Unused credits roll over once, up to 190');
  assert.equal(rolloverLine({ ...V2.plans[0], rollover_cap: 0 }), 'Unused credits expire at the end of the month');
  assert.equal(planName(V2.plans, 'pro'), 'Pro');
  assert.equal(planName(V2.plans, null), null);
  assert.equal(planName(V2.plans, 'studio'), null);

  const page = read('../src/pages/PricingV2.tsx');
  // Every card and the table are drawn from the catalog — no number of the page's own.
  assert.match(page, /catalog\.plans\.map\(/);
  assert.match(page, /catalog\.packs\.map\(/);
  assert.match(page, /catalog\.actions\.map\(/);
  assert.doesNotMatch(page.replace(/min-h-\[2\.5rem\]|text-5xl|scroll-mt-24|max-w-\dxl|md:grid-cols-2|xl:grid-cols-4|py-\d+|pt-\d+|pb-\d+|mt-\d+|gap-\d|!p-5|h-5|w-5|mb-\d/g, ''),
    /[€$]\s?\d|\b\d+ credits?\b/, 'a price or credit count typed into the page');
  // Nothing can be picked before the server has answered this page load.
  assert.match(page, /disabled=\{busy \|\| !loaded\}/);
  assert.match(page, /if \(!accepted \|\| !loaded \|\| busy/);
  // Checkout sends what the page showed, and agrees to the v2 Terms.
  assert.match(page, /terms_version: TERMS_VERSION_V2,/);
  assert.match(page, /amount: item\.amount_cents,\s*\n\s*credits: item\.credits,/);
  assert.match(page, /startSubscriptionCheckout\(selectedPlan, selectedPlan\.currency, window\.location\.origin, TERMS_VERSION_V2\)/);
  // The Builder pack is gone from it.
  assert.doesNotMatch(page, /builder/i);

  // The wrapper: v2 only from a catalog that says live — the server's, or the build's read of it.
  const wrapper = read('../src/pages/Pricing.tsx');
  assert.match(wrapper, /BUILD_CATALOG_V2 \? \{ catalog: BUILD_CATALOG_V2, fromServer: false \} : null/);
  assert.match(wrapper, /if \(isV2Catalog\(data\)\) \{ onV2\(parseCatalogV2\(data\)\); return; \}/);
  assert.match(wrapper, /setV2StartsAt\(scheduledStart\(data\)\);/);
  assert.match(wrapper, /v2StartsAt \? Date\.parse\(v2StartsAt\) : NaN,/);
  assert.match(page, /if \(!isV2Catalog\(data\)\) \{ onV1\(\); return; \}/);
});

test('no struck-out price, no "was" price and no countdown on the new pricing (EU Omnibus)', () => {
  for (const name of ['pages/PricingV2.tsx', 'pages/Pricing.tsx', 'pages/Home.tsx', 'components/SubscriptionCard.tsx', 'lib/creditsV2.ts']) {
    const src = read(`../src/${name}`);
    assert.doesNotMatch(src, /line-through|<s[\s>]|<del[\s>]|<strike/i, `${name}: a struck-out price`);
    assert.doesNotMatch(src, /\bwas\s+(\{formatPrice|\{money|[€$]\d)|\bwas:?\s*<\/?s[\s>]/i, `${name}: a "was" price`);
  }
  const page = read('../src/pages/PricingV2.tsx');
  assert.doesNotMatch(page, /\bsave\b|% off|\bdiscount|\bnow only\b|\bwas\b[^.]{0,40}\bnow\b|regular price|setInterval|countdown|hurry|limited time|best value/i);
});

test('a plan from before the switch says how long it keeps its terms and what happens then', () => {
  const lastDay = (iso) => new Date(Date.parse(iso) - 1).toLocaleDateString('en-US', {
    month: 'long', day: 'numeric', year: 'numeric', timeZone: 'Europe/Sofia',
  });
  const money = (cents) => formatPrice(cents, 'eur');
  const legacy = { plan_key: null, legacy: true, legacy_until: '2027-03-31T21:00:00Z' };
  assert.equal(
    legacyPlanNote({ ...legacy, legacy_move: { plan_key: 'pro', label: 'Pro', credits: 530, amount_cents: 2499 } }, lastDay, money),
    'Your plan started before the new credits: it keeps its price, its credits and its carry-over rule until March 31, 2027. '
    + 'From its first renewal after that it becomes Pro: 530 credits a month for €24.99, never more than you pay now. '
    + 'You can pick another plan or cancel at any time.');
  // Cheaper than every plan on sale: it ends, and nothing more is charged.
  assert.equal(
    legacyPlanNote({ ...legacy, legacy_move: null }, lastDay, money),
    'Your plan started before the new credits: it keeps its price, its credits and its carry-over rule until March 31, 2027. '
    + 'After that it ends with the month you paid for, because no plan costs as little, and nothing more is charged. '
    + 'You can pick another plan or cancel at any time.');
  // A v2 plan, no plan, or a server not on credits v2: nothing to say.
  assert.equal(legacyPlanNote({ plan_key: 'pro', legacy: false, legacy_until: null }, lastDay, money), null);
  assert.equal(legacyPlanNote({ plan_key: null, legacy: false, legacy_until: null }, lastDay, money), null);
  assert.equal(legacyPlanNote(null, lastDay, money), null);
  // The Account card and Pricing both show it, and the card offers the plans by name.
  const card = read('../src/components/SubscriptionCard.tsx');
  assert.match(card, /const legacy = legacyPlanNote\(sub, promoLastDay, money\);/);
  assert.match(card, /\{legacy && <p>\{legacy\}<\/p>\}/);
  assert.match(card, /next = await changePlan\(to, to\.currency\);/);
  assert.match(read('../src/pages/PricingV2.tsx'), /legacyPlanNote\(myPlan, promoLastDay,/);
});

test('the site\'s copy under credits v2 says the server\'s numbers, never "1 credit"', () => {
  assert.equal(signupNote(10), '10 credits free when you verify your email: enough for one Standard build.');
  assert.deepEqual(freeStart(10), {
    title: 'Start with a free Standard build',
    body: 'Verify your email and you get 10 credits: enough for one Standard build. '
      + 'Every action shows what it will use before you run it, and a build that fails costs nothing.',
  });
  assert.equal(actionPrice(V2.actions, 'handling'), '4 credits');
  assert.equal(actionPrice(V2.actions, 'convert:plus'), 'up to 30 credits');
  assert.equal(actionPrice(V2.actions, 'lore'), null);
  assert.deepEqual(toolPrices(V2.actions), {
    convert: 'A single file up to 6 credits · a whole resource up to 30 credits. You pay for what the run used.',
    fix: "From 8 credits, by the size of the code. A fix that doesn't apply isn't charged.",
    design: 'One element 6 credits · a new design 12 credits. Undo is free.',
    screenshot: 'Standard 12 credits · RPForge 2.0 84 credits.',
  });
  // A table without a row keeps that card's own words.
  assert.deepEqual(toolPrices([]), { convert: null, fix: null, design: null, screenshot: null });
  assert.equal(pricingDescription(V2, formatPrice),
    'Monthly RP Forge plans from €9.99 for 190 credits a month, or the Starter pack once for €4.99. '
    + 'Every action shows what it will use before you run it, a failed build costs nothing, and Starter pack credits never expire.');

  // The one landing page that promises "1 free credit" for a conversion.
  const promising = LANDING_PAGES.filter((p) => /1 free credit/.test(p.cta.body));
  assert.equal(promising.length, 1);
  const rewritten = landingCta(promising[0].cta.body, 10);
  assert.doesNotMatch(rewritten, /1 free credit/);
  assert.match(rewritten, /^Verify your email for 10 credits to start with, enough for one Standard build; a whole resource is one charge/);
  for (const page of LANDING_PAGES.filter((p) => !promising.includes(p))) {
    assert.equal(landingCta(page.cta.body, 10), page.cta.body);
  }
  // Home, the tool cards and the landing pages switch on the catalog or the prices, nothing else.
  const home = read('../src/pages/Home.tsx');
  assert.match(home, /\{v2 \? signupNote\(v2\.signup_credits\) : t\('home\.hero\.note'\)\}/);
  assert.match(home, /<Tools tiers=\{costs\} actions=\{v2\?\.actions\} \/>/);
  assert.match(home, /if \(isV2Catalog\(data\)\) \{ setV2\(parseCatalogV2\(data\)\); setCatalog\(null\); return; \}/);
  assert.match(read('../src/pages/Landing.tsx'), /prices \? \(prices\.credits_v2 \? prices\.signup_credits : undefined\) : BUILD_CATALOG_V2\?\.signup_credits/);
});

test('the JSON-LD offers under credits v2 are the Starter pack and the three plans', () => {
  const graph = (ld) => ld['@graph'].find((n) => n['@type'] === 'SoftwareApplication').offers;
  const before = graph(siteJsonLd('https://www.rpforge.co', OLD));
  assert.deepEqual(before.offers.map((o) => o.name.split(' ')[0]), ['Starter', 'Builder']);
  assert.deepEqual(graph(siteJsonLd('https://www.rpforge.co', OLD, null)), before);
  const offers = graph(siteJsonLd('https://www.rpforge.co', OLD, V2));
  assert.deepEqual(offers.offers.map((o) => [o.name, o.price]),
    [['Starter', '4.99'], ['Basic (monthly)', '9.99'], ['Pro (monthly)', '24.99'], ['Max (monthly)', '49.99']]);
  assert.deepEqual([offers.lowPrice, offers.highPrice, offers.offerCount, offers.priceCurrency], ['4.99', '49.99', 4, 'EUR']);
  // A plan's price is a month's; the pack has no billing period; no sale end date on either.
  assert.equal(offers.offers[0].priceSpecification, undefined);
  assert.deepEqual(offers.offers[1].priceSpecification,
    { '@type': 'UnitPriceSpecification', price: '9.99', priceCurrency: 'EUR', billingDuration: 'P1M' });
  assert.ok(offers.offers.every((o) => !('priceValidUntil' in o)));
  assert.match(read('../src/prerender.tsx'), /siteJsonLd\(SITE_URL, BUILD_CATALOG, BUILD_CATALOG_V2\)/);
});

test('the Terms describe usage-based credits once the server is on them', () => {
  const backend = read('../../backend/legal.py');
  const page = read('../src/lib/legal.ts');
  const version = /^TERMS_VERSION_V2 = "(\d{4}-\d\d-\d\d)"$/m.exec(backend)[1];
  assert.match(page, new RegExp(`export const TERMS_VERSION_V2 = '${version}';`));
  // The earlier version is still the one a server that has not switched records.
  assert.equal(/^TERMS_VERSION = "(.+)"$/m.exec(backend)[1], /export const TERMS_VERSION = '(.+)';/.exec(page)[1]);

  const terms = termsV2('DISCLOSURE.', '1 January 2027', '31 March 2027');
  assert.ok(terms.credits.startsWith('DISCLOSURE. Credits are prepaid units'));
  assert.match(terms.credits, /The price is shown before every paid action\./);
  assert.match(terms.credits, /charged by what the run really used and never more than the price shown/);
  assert.match(terms.credits, /a failed generation releases the reserved credits/);
  assert.match(terms.credits, /Credits from the one-time Starter pack do not expire\./);
  assert.match(terms.credits, /roll over into the next month, up to that month’s plan credits\. Rolled-over credits expire at the end of that next month and never roll over again\./);
  assert.match(terms.credits, /Credits from a monthly plan are spent before credits from packs\./);
  assert.match(terms.credits, /On 1 January 2027 the credit unit changed: every credit held then was converted/);
  assert.doesNotMatch(terms.credits, /half/);
  assert.match(terms.plans, /A monthly plan \(Basic, Pro or Max\)/);
  assert.match(terms.plans, /A plan started before 1 January 2027 keeps its price, its credits \(converted like every balance\) and its earlier carry-over rule, up to half of the month’s plan size, until 31 March 2027\./);
  assert.match(terms.plans, /moves to the largest current plan that costs no more than it does/);
  assert.match(terms.plans, /ends with the month already paid for, and nothing more is charged/);

  // The page shows them only when the server (or the build's read of it) is live,
  // with the server's own dates; the earlier sections stay in the source.
  const legal = read('../src/pages/Legal.tsx');
  assert.match(legal, /const live = prices \? prices\.credits_v2 : !!BUILD_CATALOG_V2;/);
  assert.match(legal, /if \(!live \|\| !startsAt \|\| !until\) return pages\.terms;/);
  assert.match(legal, /version: TERMS_VERSION_V2,/);
  assert.match(legal, /up to half of that month's plan size/);
  // Rollover of a whole month is the server's rule (pricing.CREDITS_V2_ROLLOVER_PCT).
  assert.match(read('../../backend/pricing.py'), /^CREDITS_V2_ROLLOVER_PCT = 100\b/m);
});

test('Admin → Credits: the switch in words, and a margin\'s colour', () => {
  const base = {
    status: 'off', live: false, starts_at: '2026-12-31T22:00:00Z', enabled: false, ready: false,
    not_ready_reason: null, basis_measured: false, basis_source: 'modelled', migrated_at: null, factor: null,
  };
  assert.equal(v2StatusText(base).label, 'Off');
  assert.match(v2StatusText(base).hint, /Nothing changes/);
  assert.equal(v2StatusText({ ...base, status: 'scheduled', enabled: true }).label, 'Scheduled');
  assert.match(v2StatusText({ ...base, status: 'scheduled', enabled: true }).hint, /2026-12-31 22:00 UTC/);
  const waiting = v2StatusText({ ...base, status: 'pending', enabled: true, not_ready_reason: 'the cost basis is provisional' });
  assert.equal(waiting.label, 'Waiting');
  assert.match(waiting.hint, /the cost basis is provisional/);
  assert.equal(v2StatusText({ ...base, status: 'live', live: true, enabled: true, ready: true }).label, 'Live');
  assert.equal(v2MarginTone(0.62, 0.5), 'good');
  assert.equal(v2MarginTone(0.5, 0.5), 'good');
  assert.equal(v2MarginTone(0.2, 0.5), 'warn');
  assert.equal(v2MarginTone(0, 0.5), 'warn');
  assert.equal(v2MarginTone(-0.1, 0.5), 'bad');
  assert.equal(v2MarginTone(null, 0.5), 'none');
  const tab = read('../src/components/admin/CreditsTab.tsx');
  assert.match(tab, /adminFetch<CreditsAnswer>\(`\/admin\/credits-v2\?days=\$\{days\}`\)/);
  assert.match(read('../src/pages/Admin.tsx'), /\{tab === 'credits' && <CreditsTab \/>\}/);
});
