import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import {
  ADMIN_STATUS_FILTERS, CRYPTO_CONTINUE, DEFAULT_METHOD, EXPLORER_TX_URL, METHOD_LABELS, NEW_TAB_FEATURES, PACKS_ONLY_HINT,
  PAY_CRYPTO_PATH, PAY_METHODS, PAY_WITH_LABEL, UNAVAILABLE_TEXT, WARNING_TEXT,
  adminStatusLabel, approvalText, canDecide, canReject, checkLabel, checkLine, checkTone, closedOrders, countdownText,
  createBlocked, creditsText, cryptoButtonLabel, cryptoChoice, cryptoTotalText, emailOutcomeText, grantedLine,
  methodAfterSelect, methodInForce, needsConfirmation, newlyApproved, openOrders, ordersSummary, packName, packUsdcText,
  quotedPack, rejectReasonProblem, secondsLeft, shortHash, statusLabel, statusTone, termsVersionToSend, txHashFrom,
  txHashProblem, waitingForReview,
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

// ─── "Pay with: Card / Crypto (USDC)" in the pricing pages' review box ──────────

const PRICING_PAGES = ['pages/Pricing.tsx', 'pages/PricingV2.tsx'];
/** GET /crypto/quote as the server sends it: the packs at checkout's numbers. */
const quotePack = (key, amount, credits, usdc_from, usdc_to, over = {}) => ({
  key, label: `${key} pack`, credits, bonus_credits: 0, total_credits: credits, promo: null, amount, currency: 'eur',
  usdc_from, usdc_to, ...over,
});
const QUOTE = {
  enabled: true, available: true, unavailable_text: null, network: 'Base', token: 'USDC', order_minutes: 30,
  packs: [quotePack('starter', 499, 10, '5.61', '5.69'), quotePack('builder', 1999, 50, '22.21', '22.29')],
};
/** The same packs as the pricing page holds them (card checkout's numbers). */
const shown = (key, over = {}) => {
  const p = QUOTE.packs.find((q) => q.key === key);
  return { key, amount_cents: p.amount, currency: 'eur', credits: p.credits, bonus_credits: p.bonus_credits, ...over };
};
/** What the box shows for a selection, as the hook computes it. */
const box = (chosen, kind, key, quote = QUOTE) => {
  const pack = kind === 'pack' ? quotedPack(quote, shown(key)) : null;
  const choice = cryptoChoice(quote, kind, pack);
  return { pack, choice, method: methodInForce(chosen, choice) };
};

test('the line under the packs is gone: crypto is a choice in the review box', () => {
  assert.throws(() => read('components/CryptoLink.tsx'));
  for (const page of PRICING_PAGES) {
    const src = read(page);
    assert.doesNotMatch(src, /CryptoLink|Prefer crypto|Pay with USDC on Base/, page);
    assert.equal(src.match(/<PayWithSelector /g)?.length, 1, page);
    // In the "Review your purchase" box, inside its form, above the Terms checkbox.
    const at = src.indexOf('<PayWithSelector ');
    assert.ok(at > src.indexOf('id="purchase-review"'), page);
    assert.ok(at > src.indexOf('<form className="mt-6"'), page);
    assert.ok(at < src.indexOf('id="purchase-consent"'), page);
  }
  assert.doesNotMatch(read('lib/cryptoPay.ts'), /PRICING_LINE|Prefer crypto/);
});

test('selector default: Card, with the owner\'s two options in their order', () => {
  assert.equal(DEFAULT_METHOD, 'card');
  assert.deepEqual(PAY_METHODS, ['card', 'crypto']);
  assert.equal(PAY_WITH_LABEL, 'Pay with:');
  assert.deepEqual(METHOD_LABELS, { card: 'Card', crypto: 'Crypto (USDC)' });
  // A page that was just opened: nothing chosen yet, a pack selected.
  const first = box(DEFAULT_METHOD, 'pack', 'starter');
  assert.deepEqual(first.choice, { shown: true, disabled: false, hint: null });
  assert.equal(first.method, 'card');
  assert.match(read('lib/usePayMethod.ts'), /useState<PayMethod>\(DEFAULT_METHOD\)/);
  // Radios in one group, drawn as a segmented control with large tap targets.
  const selector = read('components/PayWith.tsx');
  assert.match(selector, /<legend className="field-label">\{PAY_WITH_LABEL\}<\/legend>/);
  assert.match(selector, /<input type="radio" name="pay-method" value=\{method\} className="pay-input" checked=\{on\} disabled=\{off\}/);
  const css = read('index.css');
  assert.match(css, /\.pay-box \{[^}]*min-height: 48px;/);
  assert.match(css, /\.pay-seg \{ display: grid; grid-template-columns: repeat\(2, minmax\(0, 1fr\)\);/);
  assert.match(css, /\.pay-input:checked \+ \.pay-box/);
  assert.match(css, /\.pay-input:focus-visible \+ \.pay-box/);
});

test('Card is the Stripe checkout it was: same total, same note, same button, same call', () => {
  for (const page of PRICING_PAGES) {
    const src = read(page);
    assert.match(src, /Total: \{money\(selectedPack\.amount_cents, selectedPack\.currency\)\} · One-time payment/, page);
    assert.equal(src.match(/If you choose a local currency in Stripe, review its converted total before paying\./g)?.length, 2, page);
    assert.match(src, /\{busy \? 'Opening checkout…' : token \? 'Continue to Stripe Checkout' : 'Sign in to continue to checkout'\}/, page);
    assert.match(src, /void \(byCrypto \? payWithCrypto\(\) : checkout\(\)\)/, page);
    // The card checkout function never looks at the selector.
    const checkout = src.slice(src.indexOf('async function checkout()'), src.indexOf('window.location.href = url;'));
    assert.match(checkout, /'\/credits\/purchase'/, page);
    assert.doesNotMatch(checkout, /pay\.|crypto/i, page);
  }
});

test('no selector while the server takes no crypto payments, or before it has said so', () => {
  for (const quote of [null, { ...QUOTE, enabled: false, available: false, packs: [] }]) {
    const state = box('crypto', 'pack', 'starter', quote);
    assert.deepEqual(state.choice, { shown: false, disabled: true, hint: null });
    assert.equal(state.method, 'card');
    assert.equal(state.pack, null);
  }
  assert.match(read('components/PayWith.tsx'), /if \(!pay\.choice\.shown\) return null;/);
});

test('disabled for subscription: Crypto is visible, cannot be picked, and says why', () => {
  assert.equal(PACKS_ONLY_HINT, 'Crypto available for packs only');
  for (const chosen of ['card', 'crypto']) {
    const state = box(chosen, 'plan', null);
    assert.deepEqual(state.choice, { shown: true, disabled: true, hint: 'Crypto available for packs only' });
    assert.equal(state.method, 'card');
  }
  // Crypto was chosen and a subscription is selected: the choice itself goes back to Card…
  assert.equal(methodAfterSelect('crypto', 'plan'), 'card');
  assert.equal(methodAfterSelect('card', 'plan'), 'card');
  // …so a pack picked afterwards starts from Card again.
  assert.equal(box(methodAfterSelect(methodAfterSelect('crypto', 'plan'), 'pack'), 'pack', 'builder').method, 'card');
  // The hint is tied to the option for a screen reader, and the radio really is disabled.
  const selector = read('components/PayWith.tsx');
  assert.match(selector, /const off = disabled \|\| \(method === 'crypto' && pay\.choice\.disabled\);/);
  assert.match(selector, /aria-describedby=\{method === 'crypto' && pay\.choice\.hint \? 'pay-with-hint' : undefined\}/);
  assert.match(selector, /\{pay\.choice\.hint && <p id="pay-with-hint"/);
  for (const page of PRICING_PAGES) assert.match(read(page), /pay\.selected\(next\.kind\);/, page);
});

test('the chosen method is remembered while the user switches between packs', () => {
  assert.equal(methodAfterSelect('crypto', 'pack'), 'crypto');
  assert.equal(methodAfterSelect('card', 'pack'), 'card');
  let chosen = 'crypto';
  for (const key of ['starter', 'builder', 'starter']) {
    chosen = methodAfterSelect(chosen, 'pack');
    assert.equal(box(chosen, 'pack', key).method, 'crypto', key);
  }
});

test('total recalculates when pack changes, from the server\'s quote for that pack', () => {
  const starter = box('crypto', 'pack', 'starter');
  const builder = box('crypto', 'pack', 'builder');
  assert.equal(cryptoTotalText(starter.pack, QUOTE.network), '5.61 to 5.69 USDC on Base');
  assert.equal(cryptoTotalText(builder.pack, QUOTE.network), '22.21 to 22.29 USDC on Base');
  // Once the order exists the total is its own amount, to the cent.
  assert.equal(cryptoTotalText(starter.pack, QUOTE.network, { usdc_amount: '5.66' }), '5.66 USDC on Base');
  // A new price, rate or promo arrives as a new quote and nothing else: the page computes no amount.
  const dearer = { ...QUOTE, packs: [quotePack('starter', 1234, 10, '13.71', '13.79')] };
  assert.equal(cryptoTotalText(quotedPack(dearer, shown('starter', { amount_cents: 1234 })), 'Base'), '13.71 to 13.79 USDC on Base');
  const promo = { ...QUOTE, packs: [quotePack('builder', 1999, 50, '22.21', '22.29', { bonus_credits: 10, total_credits: 60 })] };
  assert.equal(quotedPack(promo, shown('builder', { bonus_credits: 10 })).total_credits, 60);
  const rules = read('lib/cryptoPay.ts').split('// ─── "Pay with"')[1].split('// ─── The transaction hash')[0];
  assert.ok(rules.includes('export function cryptoTotalText'));
  assert.doesNotMatch(rules + read('lib/usePayMethod.ts') + read('components/PayWith.tsx'), /Math\.|toFixed|parseFloat|Number\(/);
  // The box shows it as the Total, with the card price under it, and hides Stripe's currency note.
  const view = read('components/PayWith.tsx');
  assert.match(view, /Total: \{cryptoTotalText\(pay\.pack, pay\.network, pay\.made\)\} · One-time payment/);
  assert.match(view, /≈ \{approx\}/);
  for (const page of PRICING_PAGES) {
    assert.match(read(page), /\{byCrypto \? <CryptoTotal pay=\{pay\} approx=\{money\(selectedPack\.amount_cents, selectedPack\.currency\)\} \/> : \(\s*<>\s*<p className="text-lg font-semibold text-accent">Total: \{money\(/, page);
  }
});

test('a USDC total is never shown beside a card price it was not made from', () => {
  // The page's pack and the quote's disagree (a price or a promo changed between the two reads).
  for (const over of [{ amount_cents: 349 }, { credits: 11 }, { bonus_credits: 2 }, { currency: 'usd' }]) {
    assert.equal(quotedPack(QUOTE, shown('starter', over)), null, JSON.stringify(over));
  }
  assert.equal(quotedPack(QUOTE, { ...shown('starter'), key: 'studio' }), null);
  assert.equal(quotedPack(QUOTE, null), null);
  assert.equal(quotedPack(QUOTE, shown('starter', { currency: 'EUR' })).usdc_from, '5.61');
  // No usable rate: the option is there, disabled, in the owner's words.
  const down = { ...QUOTE, available: false, unavailable_text: UNAVAILABLE_TEXT, packs: [] };
  const state = box('crypto', 'pack', 'starter', down);
  assert.deepEqual(state.choice, { shown: true, disabled: true, hint: 'Crypto payments temporarily unavailable' });
  assert.equal(state.method, 'card');
  assert.equal(cryptoChoice(QUOTE, 'pack', null).hint, UNAVAILABLE_TEXT);
  // The quote is read again with the page's prices, and when Crypto is picked.
  const hook = read('lib/usePayMethod.ts');
  assert.match(hook, /useEffect\(refresh, \[refresh, prices\]\);/);
  assert.match(hook, /if \(next === 'crypto'\) refresh\(\);/);
  for (const page of PRICING_PAGES) assert.match(read(page), /\} : null, catalog\);/, page);
});

test('"Continue with crypto" needs the Terms box and a sign-in, makes the order, opens it in a new tab', () => {
  assert.equal(CRYPTO_CONTINUE, 'Continue with crypto');
  assert.equal(cryptoButtonLabel({ busy: false, signedIn: true }), 'Continue with crypto');
  assert.equal(cryptoButtonLabel({ busy: false, signedIn: false }), 'Sign in to continue with crypto');
  assert.equal(cryptoButtonLabel({ busy: true, signedIn: true }), 'Creating your order…');
  const view = read('components/PayWith.tsx');
  // The arrow after the owner's label; the same required checkbox gates the submit.
  assert.match(view, /\{label\}\{label === CRYPTO_CONTINUE && <> <Icon name="arrowRight" \/><\/>\}/);
  assert.match(view, /<button type="submit" disabled=\{!accepted \|\| busy \|\| !pay\.pack\}/);
  for (const page of PRICING_PAGES) {
    const src = read(page);
    assert.match(src, /<input id="purchase-consent" type="checkbox" required checked=\{accepted\}/, page);
    const fn = src.slice(src.indexOf('async function payWithCrypto()'), src.indexOf('setBusy(false);', src.indexOf('async function payWithCrypto()')));
    assert.match(fn, /!accepted/, page);
    // Not signed in: the same sign-in dialog as a card checkout, and the selection stays on the page.
    assert.match(fn, /if \(!token\) \{\s*trackEvent\('action', 'Checkout: asked to sign in'\);\s*setModalMode\('register'\);\s*return;/, page);
    assert.match(fn, /await pay\.create\((TERMS_VERSION|TERMS_VERSION_V2), REFUND_POLICY_VERSION\)/, page);
    // A failure is logged by its code, never by its text.
    assert.match(fn, /trackEvent\('error', `Crypto order failed: \$\{result\.code\}`\)/, page);
    assert.doesNotMatch(fn, /credits\/purchase|window\.location/, page);
  }
  assert.match(read('pages/Pricing.tsx'), /pay\.create\(TERMS_VERSION, REFUND_POLICY_VERSION\)/);
  assert.match(read('pages/PricingV2.tsx'), /pay\.create\(TERMS_VERSION_V2, REFUND_POLICY_VERSION\)/);
  // The order is made by the same call /pay-crypto makes, then the page opens in a new tab.
  const hook = read('lib/usePayMethod.ts');
  assert.match(hook, /await createCryptoOrder\(pack, termsVersion, refundPolicyVersion\)/);
  assert.equal(NEW_TAB_FEATURES, 'noopener,noreferrer');
  assert.match(hook, /try \{ window\.open\(PAY_CRYPTO_PATH, '_blank', NEW_TAB_FEATURES\); \} catch \{/);
  assert.ok(hook.indexOf('await createCryptoOrder') < hook.indexOf('window.open('));
  // A browser that blocks the tab says nothing: the box keeps a link to the order, and no second order is made.
  assert.match(view, /<a href=\{PAY_CRYPTO_PATH\} target="_blank" rel="noopener noreferrer" className="btn-primary btn-block btn-lg mt-4">/);
  for (const page of PRICING_PAGES) assert.match(read(page), /busy \|\| pay\.made\) return;/, page);
  // The order's amount is all the pricing page keeps of it.
  assert.match(hook, /setMade\(\{ id: order\.id, usdc_amount: order\.usdc_amount \}\);/);
});

test('the Account page leads back to the orders, only for an account that has any', () => {
  assert.equal(ordersSummary({ total: 0, pending: 0, submitted: 0 }), null);
  assert.equal(ordersSummary({ total: 2, pending: 1, submitted: 1 }), '1 waiting for your payment, 1 waiting for review.');
  assert.equal(ordersSummary({ total: 1, pending: 1, submitted: 0 }), '1 waiting for your payment.');
  assert.equal(ordersSummary({ total: 3, pending: 0, submitted: 2 }), '2 waiting for review.');
  assert.equal(ordersSummary({ total: 4, pending: 0, submitted: 0 }), 'No open orders.');
  assert.equal(ordersSummary(null), null);
  const card = read('components/CryptoOrdersCard.tsx');
  assert.match(card, /if \(!line\) return null;/);
  assert.match(card, /<Link to=\{PAY_CRYPTO_PATH\}/);
  assert.match(read('pages/Dashboard.tsx'), /<CryptoOrdersCard \/>/);
  assert.equal(PAY_CRYPTO_PATH, '/pay-crypto');
});

test('no third-party script, frame or host came with the selector', () => {
  const added = ['components/PayWith.tsx', 'components/CryptoOrdersCard.tsx', 'lib/usePayMethod.ts'];
  for (const file of added) {
    const src = read(file);
    assert.doesNotMatch(src, /https?:\/\/|<script|<iframe|import\(/, file);
    for (const from of [...src.matchAll(/from '([^']+)'/g)].map((m) => m[1])) {
      assert.ok(from.startsWith('.') || ['react', 'react-router'].includes(from), `${file} imports ${from}`);
    }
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
  const crypto = files.filter((f) => /crypto|paywith|paymethod/i.test(rel(f)));
  assert.deepEqual(crypto.map(rel).sort(), ['components/CryptoOrdersCard.tsx', 'components/PayWith.tsx',
    'components/admin/CryptoTab.tsx', 'lib/cryptoPay.ts', 'lib/cryptoPayApi.ts', 'lib/usePayMethod.ts',
    'pages/PayCrypto.tsx']);
  for (const file of files) {
    const text = readFileSync(file, 'utf8');
    const wallets = [...text.matchAll(/\b0x[0-9a-fA-F]{40}\b/g)].map((m) => m[0]);
    assert.deepEqual(wallets, [], `${rel(file)} holds a wallet address`);
  }
  for (const file of crypto) {
    const text = readFileSync(file, 'utf8');
    assert.doesNotMatch(text, /private[_ ]?key\s*[:=]|mnemonic|seed phrase|signTransaction|sendTransaction|window\.ethereum/i, rel(file));
  }
  // The only place an order's address is rendered or read: the /pay-crypto page —
  // not the pricing pages' selector, which makes the order, nor the Account card.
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
  const copy = read('lib/cryptoPay.ts') + read('pages/PayCrypto.tsx') + read('components/PayWith.tsx')
    + read('components/CryptoOrdersCard.tsx');
  const strings = [...copy.matchAll(/'([^'\n]{12,})'|>([^<>{}\n]{12,})</g)].map((m) => m[1] ?? m[2]);
  assert.ok(strings.length > 30);
  for (const s of strings) {
    assert.doesNotMatch(s, /!(?!=)/, s);
    assert.doesNotMatch(s, /hurry|last chance|act now|don't miss/i, s);
  }
});
