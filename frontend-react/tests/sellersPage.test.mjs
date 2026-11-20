import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { CHECKER_RULES } from '../src/lib/checkerRules.ts';
import { PUBLIC_PATHS } from '../src/lib/routes.ts';
import { CHECKER_PATH, backdoorVerdict, summaryText } from '../src/lib/scriptChecker.ts';
import {
  LIMIT_LINE, SAMPLE_RESULT, SELLERS_LASTMOD, SELLERS_PAGE, SELLERS_PATH, SELLERS_SEO, reportExample, sellersText,
} from '../src/lib/sellersPage.ts';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const words = (s) => s.split(/\s+/).filter(Boolean).length;
/** Everything the page can show or put in its head. */
const everything = () => JSON.stringify([SELLERS_PAGE, SELLERS_SEO, reportExample(), LIMIT_LINE]);
const pageSource = read('../src/pages/ForScriptSellers.tsx');

test('a public, prerendered page at /for-script-sellers', () => {
  assert.equal(SELLERS_PATH, '/for-script-sellers');
  assert.equal(SELLERS_PAGE.path, SELLERS_PATH);
  assert.ok(PUBLIC_PATHS.includes(SELLERS_PATH));
  assert.match(read('../src/App.tsx'), /<Route path="\/for-script-sellers" element=\{<ForScriptSellers \/>\} \/>/);
});

test('its own title, a meta description of search-result length and an h1', () => {
  assert.ok(SELLERS_SEO.title.length <= 60, `title is ${SELLERS_SEO.title.length} chars`);
  assert.ok(SELLERS_SEO.description.length >= 110 && SELLERS_SEO.description.length <= 160,
    `description is ${SELLERS_SEO.description.length} chars`);
  assert.equal(SELLERS_PAGE.h1, 'Check your resource before you list it');
  assert.match(read('../src/lib/seo.ts'), /\[SELLERS_PATH\]: \{ \.\.\.SELLERS_SEO, path: SELLERS_PATH \}/);
});

test('400 to 600 words of prose', () => {
  const n = words(sellersText());
  assert.ok(n >= 400 && n <= 600, `${n} words`);
});

// The groups are the checker's real rules, in a buyer's words: every rule of
// backend/script_checker.py (mirrored by lib/checkerRules.ts) exactly once, so
// a new rule cannot go unmentioned and nothing here is a rule the checker lacks.
test('the rule groups name every checker rule exactly once, and nothing else', () => {
  const named = SELLERS_PAGE.checks.groups.flatMap((g) => g.items.flatMap((i) => i.rules));
  assert.equal(new Set(named).size, named.length, 'a rule is named twice');
  assert.deepEqual([...named].sort(), CHECKER_RULES.map((r) => r.id).sort());
  assert.deepEqual(SELLERS_PAGE.checks.groups.map((g) => g.title), ['Backdoor patterns', 'Framework mistakes', 'Will it start']);
  const backdoors = SELLERS_PAGE.checks.groups.find((g) => g.id === 'backdoors').items.flatMap((i) => i.rules);
  assert.deepEqual(backdoors.sort(), ['backdoor-hidden-loader', 'backdoor-remote-code', 'manifest-hidden-script']);
});

// The free checker has no rule on client input into money, item or
// player-action handlers; the page says so instead of listing one.
test('what the checker does not look at is said, not listed as a check', () => {
  const not = SELLERS_PAGE.notChecked.paragraphs.join(' ');
  assert.match(not, /does not trace what a client sends/);
  assert.match(not, /amount the client chose/);
  assert.match(not, /another player/);
  for (const r of CHECKER_RULES) assert.doesNotMatch(`${r.id} ${r.title}`, /money|payout|balance|another player/i, r.id);
});

test('the limit line, word for word, on the page and in the sample report', () => {
  assert.equal(LIMIT_LINE, "A clean report means our static rules found nothing. It is not a security guarantee, and we don't run your code.");
  assert.match(pageSource, /\{LIMIT_LINE\}/);
  assert.equal(reportExample().at(-1), LIMIT_LINE);
});

test("the sample check report quotes the checker's own result lines", () => {
  const lines = reportExample();
  const verdict = backdoorVerdict(SAMPLE_RESULT);
  assert.equal(summaryText(SAMPLE_RESULT), 'No issues found by these checks.');
  assert.match(lines[0], /^Check report: RP Forge Script Checker, \[date\]$/);
  assert.equal(lines[1], `www.rpforge.co${CHECKER_PATH}`);
  assert.equal(lines[2], `Framework: ${SAMPLE_RESULT.framework}`);
  assert.equal(lines[3], `Result: ${summaryText(SAMPLE_RESULT)}`);
  assert.equal(verdict.title, 'No backdoor patterns found');
  assert.ok(verdict.text.startsWith(`${verdict.scanned} Lua and JavaScript files scanned`), verdict.text);
  assert.equal(lines[4], `Backdoor check: ${verdict.title} (${verdict.scanned} Lua and JavaScript files scanned)`);
  assert.match(SELLERS_PAGE.report.heading, /check report/);
});

test('never verified, certified, safe or approved; no store, competitor, price or MCP / VS Code', () => {
  const text = everything();
  const banned = [
    /\bverif(y|ied|ication)\b/i, /\bcertifi/i, /\bsafe(ty)?\b/i, /\bapprov/i, /\bguaranteed\b/i, /\b100%/,
    /tebex/i, /marketplace/i, /cfx\.re/i,
    /[€$£]\s?\d/, /\bcredits?\b/i, /\bpric(e|es|ing)\b/i,
    /\bMCP\b/, /vs ?code/i, /\bextension\b/i,
    /\btrained\b/i, /own (ai )?model/i,
  ];
  for (const re of banned) assert.doesNotMatch(text, re, `matches ${re}`);
  assert.doesNotMatch(pageSource, /pricing|credits/i);
});

test('the call to action opens the Script Checker, the second one the generator', () => {
  assert.equal(SELLERS_PAGE.cta.to, CHECKER_PATH);
  assert.equal(SELLERS_PAGE.generator.to, '/scriptforge');
});

test('the sitemap lists the page with its lastmod, the footer links to it', () => {
  const entry = /<loc>https:\/\/www\.rpforge\.co\/for-script-sellers<\/loc>\s*<lastmod>([^<]+)<\/lastmod>/.exec(read('../public/sitemap.xml'));
  assert.ok(entry, 'in the sitemap');
  assert.equal(entry[1], SELLERS_LASTMOD);
  assert.match(read('../src/components/Footer.tsx'), /\{ to: '\/for-script-sellers', label: 'For script sellers' \}/);
});
