import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import {
  ADMIN_STATUS_FILTERS, EXPLORER_TX_URL, PAY_CRYPTO_PATH, PRICING_LINE, UNAVAILABLE_TEXT, WARNING_TEXT,
  adminStatusLabel, approvalText, canDecide, canReject, checkLabel, checkLine, checkTone, closedOrders, countdownText,
  createBlocked, creditsText, emailOutcomeText, grantedLine, needsConfirmation, newlyApproved, openOrders, packName, packUsdcText,
  rejectReasonProblem, secondsLeft, shortHash, statusLabel, statusTone, termsVersionToSend, txHashFrom, txHashProblem,
  waitingForReview,
} from '../src/lib/cryptoPay.ts';
import { APP_PATHS, PUBLIC_PATHS } from '../src/lib/routes.ts';

const SRC = new URL('../src/', import.meta.url);
const read = (path) => readFileSync(new URL(path, SRC), 'utf8');
const HASH = `0x${'ab12'.repeat(16)}`;
const order = (over = {}) => ({
  id: 'o1', status: 'pending', auto_check: null, auto_check_detail: null, tx_hash: null, total_credits: 10,
  credits_granted: null, ...over,
});

test("the warning and the unavailable line are the owner's sentences, word for word", () => {
  assert.equal(WARNING_TEXT, "Send USDC on the Base network only. Send the exact amount. Other coins or networks can't be recovered.");
  assert.equal(UNAVAILABLE_TEXT, 'Crypto payments temporarily unavailable');
  // The page shows the warning itself, wherever it shows the address.
  assert.match(read('pages/PayCrypto.tsx'), /\{order\.address && <div className="notice notice-warn" role="note"><Icon name="warning" \/> <span>\{WARNING_TEXT\}<\/span><\/div>\}/);
  // And says the server's own words when it has no rate or no address.
  assert.match(read('pages/PayCrypto.tsx'), /\{page\.unavailable_text\}/);
});

test('the pricing line links to /pay-crypto, on both pricing pages, only when the server takes crypto', () => {
  assert.deepEqual(PRICING_LINE, { lead: 'Prefer crypto?', link: 'Pay with USDC on Base' });
  assert.equal(PAY_CRYPTO_PATH, '/pay-crypto');
  const link = read('components/CryptoLink.tsx');
  assert.match(link, /to=\{PAY_CRYPTO_PATH\}/);
  assert.match(link, /if \(!on\) return null/);
  assert.match(link, /useState\(false\)/);          // nothing until GET /crypto/status says enabled
  assert.match(link, /text-xs text-subtle/);        // small and muted
  for (const page of ['pages/Pricing.tsx', 'pages/PricingV2.tsx']) {
    const src = read(page);
    assert.equal(src.match(/<CryptoLink /g)?.length, 1, page);
    // Under the packs: after the grid's closing line, before the purchase review.
    assert.ok(src.indexOf('<CryptoLink ') > src.indexOf('Could not load current prices'), page);
    assert.ok(src.indexOf('<CryptoLink ') < src.indexOf('id="purchase-review"'), page);
  }
});

test('/pay-crypto is an app page: signed-in only, never prerendered, never indexed', () => {
  assert.ok(APP_PATHS.includes('/pay-crypto'));
  assert.ok(!PUBLIC_PATHS.includes('/pay-crypto'));
  assert.match(read('App.tsx'), /<Route path="\/pay-crypto" element=\{<PayCrypto \/>\} \/>/);
  assert.match(read('lib/seo.ts'), /'\/pay-crypto': \{\s*title: 'Pay with USDC \| RP Forge',\s*path: '\/pay-crypto',\s*noindex: true/);
  const page = read('pages/PayCrypto.tsx');
  assert.match(page, /if \(!token\) \{/);
  assert.match(page, /Sign in to pay with USDC/);
});

test('no address and no key is anywhere in the frontend: the address comes from the server, inside an order', () => {
  const files = [];
  const walk = (dir) => {
    for (const name of readdirSync(dir)) {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) walk(path);
      else if (/\.(ts|tsx|css|html|json)$/.test(name)) files.push(path);
    }
  };
  walk(SRC.pathname);
  assert.ok(files.length > 100);
  const rel = (f) => f.slice(SRC.pathname.length);
  const crypto = files.filter((f) => /crypto/i.test(rel(f)));
  assert.deepEqual(crypto.map(rel).sort(), ['components/CryptoLink.tsx', 'components/admin/CryptoTab.tsx',
    'lib/cryptoPay.ts', 'lib/cryptoPayApi.ts', 'pages/PayCrypto.tsx']);
  for (const file of files) {
    const text = readFileSync(file, 'utf8');
    const wallets = [...text.matchAll(/\b0x[0-9a-fA-F]{40}\b/g)].map((m) => m[0]);
    assert.deepEqual(wallets, [], `${rel(file)} holds a wallet address`);
  }
  for (const file of crypto) {
    const text = readFileSync(file, 'utf8');
    assert.doesNotMatch(text, /private[_ ]?key\s*[:=]|mnemonic|seed phrase|signTransaction|sendTransaction|window\.ethereum/i, rel(file));
  }
  // The only places an order's address is rendered or read: the /pay-crypto page.
  const users = crypto.filter((f) => /\.address\b/.test(readFileSync(f, 'utf8')));
  assert.deepEqual(users.map(rel), ['pages/PayCrypto.tsx']);
  // The admin tab's types carry none.
  assert.doesNotMatch(read('lib/cryptoPay.ts').split('// ─── Admin')[1], /\baddress\b\s*:/);
});

test('a transaction hash is 0x and 64 hex characters, or the basescan link to one', () => {
  assert.equal(txHashFrom(HASH), HASH);
  assert.equal(txHashFrom(`  ${HASH.toUpperCase().replace('0X', '0x')}\n`), HASH);
  assert.equal(txHashFrom(`https://basescan.org/tx/${HASH}`), HASH);
  assert.equal(txHashFrom(`https://www.basescan.org/tx/${HASH}?utm=x#logs`), HASH);
  assert.equal(EXPLORER_TX_URL, 'https://basescan.org/tx/');
  for (const bad of ['', '0x', HASH.slice(2), `${HASH}0`, HASH.slice(0, -1), `0x${'g'.repeat(64)}`, `0X${'a'.repeat(64)}`,
    `https://etherscan.io/tx/${HASH}`, `https://basescan.org.evil.io/tx/${HASH}`, `https://basescan.org/address/${HASH}`,
    `javascript:alert(1)//basescan.org/tx/${HASH}`, `${HASH} ${HASH}`]) {
    assert.equal(txHashFrom(bad), null, bad);
  }
});

test('the hash field says what is wrong, and nothing while it is empty', () => {
  assert.equal(txHashProblem(''), null);
  assert.equal(txHashProblem('   '), null);
  assert.equal(txHashProblem(HASH), null);
  assert.equal(txHashProblem('0x1234'), 'Enter the transaction hash: 0x followed by 64 characters (0-9, a-f).');
  // The commonest mistake: the wallet address instead of the transaction.
  assert.match(txHashProblem(`0x${'a'.repeat(40)}`), /That is a wallet address/);
  assert.equal(shortHash(HASH), `${HASH.slice(0, 10)}…${HASH.slice(-8)}`);
  assert.equal(shortHash('0x12'), '0x12');
});

test("the countdown runs on the server's clock, whatever the visitor's own says", () => {
  const serverNow = '2026-12-09T12:00:00Z';
  const expires = '2026-12-09T12:30:00Z';
  // The page's clock is three hours off: still 30 minutes.
  const received = Date.parse('2026-12-09T15:00:00Z');
  assert.equal(secondsLeft(expires, serverNow, received, received), 1800);
  assert.equal(secondsLeft(expires, serverNow, received, received + 1000), 1799);
  assert.equal(secondsLeft(expires, serverNow, received, received + 1799_001), 1);
  assert.equal(secondsLeft(expires, serverNow, received, received + 1800_000), 0);
  assert.equal(secondsLeft(expires, serverNow, received, received + 9_000_000), 0);       // never negative
  // A clock set back while the page is open gains nothing.
  assert.equal(secondsLeft(expires, serverNow, received, received - 600_000), 1800);
  // Dates without a zone are UTC, as the API writes them.
  assert.equal(secondsLeft('2026-12-09T12:30:00', '2026-12-09T12:00:00', 0, 0), 1800);
  assert.equal(secondsLeft('soon', serverNow, 0, 0), 0);
  assert.equal(countdownText(1800), '30:00');
  assert.equal(countdownText(1799), '29:59');
  assert.equal(countdownText(61), '1:01');
  assert.equal(countdownText(9), '0:09');
  assert.equal(countdownText(0), '0:00');
  assert.equal(countdownText(-5), '0:00');
});

test('an order says where it stands, and a match is never called paid', () => {
  assert.equal(statusLabel(order()), 'Waiting for your payment');
  assert.equal(statusLabel(order({ status: 'submitted', auto_check: 'match' })), 'Payment found, waiting for approval');
  for (const check of ['mismatch', 'not_found', 'too_early', null]) {
    assert.equal(statusLabel(order({ status: 'submitted', auto_check: check })), 'Waiting for review');
  }
  assert.equal(statusLabel(order({ status: 'approved' })), 'Approved, credits added');
  assert.equal(statusLabel(order({ status: 'approved', credits_granted: 10 })), 'Approved, 10 credits added');
  assert.equal(statusLabel(order({ status: 'approved', credits_granted: 1 })), 'Approved, 1 credit added');
  // More than the order showed (a first purchase's bonus is decided at approval, as at card checkout): said in words.
  assert.equal(grantedLine(order({ status: 'approved', credits_granted: 13 })),
    '13 credits were added: 10 from the pack and 3 bonus credits.');
  assert.equal(grantedLine(order({ status: 'approved', credits_granted: 11 })),
    '11 credits were added: 10 from the pack and 1 bonus credit.');
  assert.equal(grantedLine(order({ status: 'approved', credits_granted: 10 })), null);
  assert.equal(grantedLine(order({ status: 'submitted', credits_granted: null })), null);
  assert.equal(statusLabel(order({ status: 'rejected' })), 'Rejected');
  assert.equal(statusLabel(order({ status: 'expired' })), 'Expired');
  assert.deepEqual(['pending', 'submitted', 'approved', 'rejected', 'expired'].map(statusTone), ['warn', 'warn', 'ok', 'bad', 'muted']);

  assert.equal(checkLine(order()), null);
  const match = checkLine(order({ status: 'submitted', auto_check: 'match', auto_check_detail: '5.63 USDC arrived at our address, confirmed on 9 Dec 2026, 12:03 UTC.' }));
  assert.match(match, /^5\.63 USDC arrived at our address/);
  assert.match(match, /An admin confirms each payment by hand; your credits are added once it is approved\.$/);
  assert.equal(checkLine(order({ status: 'submitted', auto_check: 'mismatch', auto_check_detail: 'This transaction sent 5.00 USDC. The order asks for exactly 5.63 USDC.' })),
    'This transaction sent 5.00 USDC. The order asks for exactly 5.63 USDC.');
  assert.equal(checkLine(order({ status: 'submitted' })), 'We have not checked this transaction yet.');
  assert.equal(checkLine(order({ status: 'approved', auto_check: 'match', auto_check_detail: 'x' })), null);
});

test('the admin badge names the four results and "not checked"', () => {
  assert.deepEqual(['match', 'mismatch', 'not_found', 'too_early', null, undefined].map(checkLabel),
    ['Match', 'Mismatch', 'Not found', 'Too early', 'Not checked', 'Not checked']);
  assert.deepEqual(['match', 'mismatch', 'not_found', 'too_early', null].map(checkTone), ['ok', 'bad', 'warn', 'bad', 'muted']);
});

test('packs and credits read as the server sent them', () => {
  assert.equal(packUsdcText({ usdc_from: '5.61', usdc_to: '5.69' }), '5.61 to 5.69 USDC');
  assert.equal(creditsText({ credits: 10, bonus_credits: 0, total_credits: 10 }), '10 credits');
  assert.equal(creditsText({ credits: 50, bonus_credits: 10, total_credits: 60 }), '60 credits (50 + 10 bonus)');
  assert.equal(creditsText({ credits: 1, bonus_credits: 0, total_credits: 1 }), '1 credit');
  // The checkout label names the pack's own count; beside creditsText it would say it twice,
  // and with a bonus it would say the smaller number first.
  assert.equal(packName('Starter — 10 credits'), 'Starter');
  assert.equal(packName('Builder - 50 credits'), 'Builder');
  assert.equal(packName('Studio'), 'Studio');
  assert.equal(packName('Add-on pack — 5 credits'), 'Add-on pack');
  for (const use of ['{packName(order.pack_label)} · {creditsText(order)}', '{packName(p.label)}', '{packName(o.pack_label)}']) {
    assert.ok(read('pages/PayCrypto.tsx').includes(use), use);
  }
  // No price, rate or pack is written into the page: they are fields of the server's answer.
  const page = read('pages/PayCrypto.tsx') + read('lib/cryptoPay.ts');
  assert.doesNotMatch(page, /4\.99|19\.99|3\.49|15\.99|\b499\b|\b1999\b|starter|builder/i);
  assert.doesNotMatch(page, /CRYPTO_FX_BUFFER|1\.0\d\d/);
});

test('a new order is blocked while crypto is unavailable or three are open', () => {
  const page = (over = {}) => ({ available: true, unavailable_text: null, open: 0, max_open: 3, ...over });
  assert.equal(createBlocked(page()), null);
  assert.equal(createBlocked(page({ open: 2 })), null);
  assert.match(createBlocked(page({ open: 3 })), /^You have 3 open crypto orders/);
  assert.equal(createBlocked(page({ available: false, unavailable_text: UNAVAILABLE_TEXT })), UNAVAILABLE_TEXT);
  assert.equal(createBlocked(page({ available: false })), UNAVAILABLE_TEXT);
});

test('open orders come first; an approval since the last read is noticed once', () => {
  const list = [order({ id: 'a', status: 'approved' }), order({ id: 'b' }), order({ id: 'c', status: 'submitted' }),
    order({ id: 'd', status: 'expired' }), order({ id: 'e', status: 'rejected' })];
  assert.deepEqual(openOrders(list).map((o) => o.id), ['b', 'c']);
  assert.deepEqual(closedOrders(list).map((o) => o.id), ['a', 'd', 'e']);
  assert.equal(waitingForReview(list), true);
  assert.equal(waitingForReview([order(), order({ status: 'approved' })]), false);

  const before = [order({ id: 'c', status: 'submitted' }), order({ id: 'a', status: 'approved' })];
  const after = [order({ id: 'c', status: 'approved' }), order({ id: 'a', status: 'approved' }), order({ id: 'new', status: 'approved' })];
  assert.deepEqual(newlyApproved(before, after).map((o) => o.id), ['c']);
  assert.deepEqual(newlyApproved(after, after), []);
  assert.deepEqual(newlyApproved([], after), []);      // the first load is not news
});

test('the Terms version sent is one this bundle can show', () => {
  assert.equal(termsVersionToSend('2026-10-18', ['2026-10-18', '2027-01-01']), '2026-10-18');
  assert.equal(termsVersionToSend('2027-01-01', ['2026-10-18', '2027-01-01']), '2027-01-01');
  // Terms newer than this bundle: its own version goes out and the server asks for a reload.
  assert.equal(termsVersionToSend('2028-05-05', ['2026-10-18', '2027-01-01']), '2026-10-18');
});

test('admin: what can be decided, and what needs a confirmation', () => {
  assert.equal(canDecide({ status: 'submitted', tx_hash: HASH }), true);
  for (const o of [{ status: 'pending', tx_hash: null }, { status: 'approved', tx_hash: HASH }, { status: 'rejected', tx_hash: HASH },
    { status: 'expired', tx_hash: null }, { status: 'submitted', tx_hash: null }]) {
    assert.equal(canDecide(o), false, o.status);
  }
  assert.deepEqual(['submitted', 'pending', 'approved', 'rejected', 'expired'].map((status) => canReject({ status })),
    [true, true, false, false, false]);
  assert.equal(needsConfirmation({ auto_check: 'match' }), false);
  for (const check of ['mismatch', 'not_found', 'too_early', null]) assert.equal(needsConfirmation({ auto_check: check }), true);
  // The dialog cannot approve an unmatched order until the box is ticked, and sends the hash it shows.
  const tab = read('components/admin/CryptoTab.tsx');
  assert.match(tab, /disabled=\{busy \|\| \(unmatched && !confirmed\)\}/);
  assert.match(read('lib/cryptoPayApi.ts'), /tx_hash: order\.tx_hash, confirm_unmatched: confirmUnmatched/);
  // Waiting orders first is the server's order; the filter offers each state.
  assert.deepEqual(ADMIN_STATUS_FILTERS.map((f) => f.value), ['', 'submitted', 'pending', 'approved', 'rejected', 'expired']);
  assert.deepEqual(['submitted', 'pending', 'approved', 'rejected', 'expired'].map(adminStatusLabel),
    ['Waiting for review', 'Waiting for a hash', 'Approved', 'Rejected', 'Expired']);
});

test('admin: the tab is in the panel, with the columns the owner asked for', () => {
  const admin = read('pages/Admin.tsx');
  assert.match(admin, /\{ key: 'crypto', label: 'Crypto payments', icon: '[a-zA-Z]+' \}/);
  assert.match(admin, /\{tab === 'crypto' && <CryptoTab \/>\}/);
  const tab = read('components/admin/CryptoTab.tsx');
  for (const column of ['User', 'Pack', 'EUR price', 'USDC amount', 'Auto-check', 'Transaction', 'Status']) {
    assert.match(tab, new RegExp(`<th[^>]*>(<span>)?${column}`), column);
  }
  for (const piece of ['o.user_email', 'o.pack_label', 'eur(o.amount_eur)', 'o.usdc_amount', 'checkLabel(o.auto_check)',
    'o.explorer_url', 'Re-check', 'Approve', 'Reject', 'basescan.org']) {
    assert.ok(tab.includes(piece), piece);
  }
  // Every call goes through the admin session.
  const api = read('lib/cryptoPayApi.ts').split('// ─── Admin')[1];
  assert.equal(api.match(/adminFetch</g).length, 4);
  assert.doesNotMatch(api, /apiFetch/);
});

test('admin: the toast after an approval says what was granted and what became of the email', () => {
  assert.equal(approvalText({ granted: true, credits_granted: 10, bonus_credits: 0, email: 'sent' }),
    'Approved: 10 credits granted. The confirmation email was sent.');
  assert.equal(approvalText({ granted: true, credits_granted: 63, bonus_credits: 13, email: 'opted_out' }),
    'Approved: 63 credits granted (13 bonus included). No email: the user turned account emails off.');
  assert.equal(approvalText({ granted: false, credits_granted: 10, bonus_credits: 0, email: 'already' }),
    'This order was already approved: 10 credits granted, nothing added now. The confirmation email had already been sent.');
  assert.match(emailOutcomeText('failed'), /Approve the order again to retry it\.$/);
  assert.equal(emailOutcomeText('unverified'), "No email: the account's address is not verified.");
  assert.equal(emailOutcomeText('no_account'), 'No email was sent.');
  // Error toasts log the server's code, never the order or its user (lib/toast's third argument).
  const tab = read('components/admin/CryptoTab.tsx');
  const errors = tab.split('\n').filter((line) => /show\(.*'error'/.test(line));
  assert.equal(errors.length, 3);
  for (const line of errors) assert.match(line, /'error', `Crypto (re-check|approve|reject) failed: \$\{code\(e\)\}`\);$/);
});

test('admin: a rejection needs a reason the user can read', () => {
  assert.match(rejectReasonProblem(''), /Write a reason/);
  assert.match(rejectReasonProblem('  a '), /Write a reason/);
  assert.equal(rejectReasonProblem('Not ours.'), null);
  assert.equal(rejectReasonProblem('x'.repeat(500)), null);
  assert.match(rejectReasonProblem('x'.repeat(501)), /under 500 characters/);
});

test('calm copy: no exclamation marks, no countdown pressure words', () => {
  const copy = read('lib/cryptoPay.ts') + read('pages/PayCrypto.tsx') + read('components/CryptoLink.tsx');
  const strings = [...copy.matchAll(/'([^'\n]{12,})'|>([^<>{}\n]{12,})</g)].map((m) => m[1] ?? m[2]);
  assert.ok(strings.length > 30);
  for (const s of strings) {
    assert.doesNotMatch(s, /!(?!=)/, s);
    assert.doesNotMatch(s, /hurry|last chance|act now|don't miss/i, s);
  }
});
