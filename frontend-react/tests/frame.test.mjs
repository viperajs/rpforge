import test from 'node:test';
import assert from 'node:assert/strict';
import { createMemoryRouter, createPath } from 'react-router';
import { NAV_LINKS, accountLinks, frameClasses, navMenuKey, toastStackClasses } from '../src/lib/frame.ts';
import { CHECKER_PATH } from '../src/lib/scriptChecker.ts';
import { HANDLING_PATH } from '../src/lib/handling.ts';
import { PUBLIC_PATHS } from '../src/lib/routes.ts';

// The page frame (src/lib/frame.ts, used by components/Layout.tsx), the
// toast stack beside it (used by lib/toast.tsx), what closes the navbar's
// menus and the account entries they list (components/Navbar.tsx).

// Tailwind classes that make an element a stacking context.
const stacking = (classes) => classes.split(/\s+/)
  .filter((c) => /^(-?z-|isolate$|transform|opacity-|blur|backdrop-|filter|drop-shadow|will-change-|contain-)/.test(c));

test('main is never a stacking context: the drawer and modals a page opens cover the navbar', () => {
  // The navbar is sticky at z-50. A z-index on main capped every fixed layer
  // inside the page under it: at 375 px the chat's history drawer (z 60) slid
  // in under the navbar, which hid its New chat and Close buttons.
  for (const path of ['/scriptforge', '/dashboard', '/pricing', '/']) {
    assert.deepEqual(stacking(frameClasses(path).main), [], path);
  }
});

test('the chat is one viewport tall and has no footer; every other page keeps its footer', () => {
  const chat = frameClasses('/scriptforge');
  assert.match(chat.frame, /\bh-dvh\b/);
  assert.match(chat.frame, /\boverflow-hidden\b/);
  assert.match(chat.main, /\bmin-h-0\b/);
  assert.equal(chat.footer, false);
  for (const path of ['/dashboard', '/pricing', '/']) {
    assert.equal(frameClasses(path).footer, true, path);
    assert.match(frameClasses(path).frame, /\bmin-h-screen\b/, path);
  }
});

// Where a toast whose text wraps (as wide as the stack lets it be) sits at a
// viewport width: the stack is position: fixed, so with no left inset it grows
// leftwards from its right inset until max-width stops it. Reads only the
// classes that place it, and refuses one it does not know.
function longToastGaps(classes, width) {
  let left = null, right = null, max = Infinity;
  for (const raw of classes.split(/\s+/)) {
    const sm = raw.startsWith('sm:');
    if (sm && width < 640) continue;
    const c = sm ? raw.slice(3) : raw;
    let m;
    if ((m = /^(left|right)-(\d+|auto)$/.exec(c))) {
      const v = m[2] === 'auto' ? null : Number(m[2]) * 4;
      if (m[1] === 'left') left = v; else right = v;
    } else if ((m = /^inset-x-(\d+)$/.exec(c))) left = right = Number(m[1]) * 4;
    else if (c === 'max-w-sm') max = 384;
    else if (c === 'max-w-none') max = Infinity;
    else if ((m = /^max-w-\[calc\(100%-(\d+)rem\)\]$/.exec(c))) max = width - Number(m[1]) * 16;
    else if (/^(inset|left|right|max-w|w|min-w|mx|ml|mr)-/.test(c)) throw new Error(`unknown placement class ${raw}`);
  }
  assert.notEqual(right, null, 'the stack sits at the right edge');
  const w = Math.min(width - (left ?? 0) - right, max);
  const x = left ?? width - right - w;
  return { left: x, right: width - x - w, width: w };
}

test('a long toast keeps the 16 px gutter on both sides on a phone', () => {
  // At 375 px a wrapping toast (Fix's "too large", Asset Escrow) grew to
  // 351 px from right-6 and sat flush against the left edge.
  for (const width of [320, 375, 390, 414]) {
    const gaps = longToastGaps(toastStackClasses, width);
    assert.ok(gaps.left >= 16, `${width}: left ${gaps.left}`);
    assert.ok(gaps.right >= 16, `${width}: right ${gaps.right}`);
  }
});

test('from sm up the toast stack is where it was: 24 px from the right, at most 384 px wide', () => {
  for (const width of [640, 768, 1280]) {
    const gaps = longToastGaps(toastStackClasses, width);
    assert.equal(gaps.right, 24, `${width}`);
    assert.equal(gaps.width, 384, `${width}`);
  }
});

// A click on <Link to={to}> as react-router 7 makes it (useLinkClickHandler):
// a replace when the link points at the URL already shown, else a push. Run
// on the library's own memory router, whose locations get their keys the way
// BrowserRouter's do.
async function click(from, to) {
  const router = createMemoryRouter([{ path: '*', element: null }], { initialEntries: [from] });
  const before = router.state.location;
  await router.navigate(to, { replace: createPath(before) === to });
  const after = router.state.location;
  router.dispose();
  return [before, after];
}

test('picking a navbar item closes the account menu and the phone drawer, also on the page already shown', async () => {
  // Keyed on the pathname they stayed open over the page: My scripts from
  // /dashboard covered the history's Export buttons, Convert on the chat its
  // composer.
  const picks = [
    ['/pricing', '/dashboard#history'],                // to another page: always closed
    ['/dashboard', '/dashboard#history'],              // My scripts from Account
    ['/dashboard#history', '/dashboard'],              // Account from My scripts
    ['/dashboard', '/dashboard'],                      // Account on Account (a replace)
    ['/scriptforge', '/scriptforge?mode=convert'],     // Convert from ScriptForge
    ['/scriptforge?mode=convert', '/scriptforge?mode=fix'],
    ['/', '/'],                                        // Home on Home
    ['/admin?tab=users', '/admin'],                    // Admin on an admin tab
  ];
  for (const [from, to] of picks) {
    const [before, after] = await click(from, to);
    assert.equal(createPath(after), to, `${from} → ${to}: the router went there`);
    assert.notEqual(navMenuKey(after), navMenuKey(before), `${from} → ${to}`);
  }
});

test('the menus stay open while the location does not change', async () => {
  const [, after] = await click('/dashboard', '/dashboard#history');
  assert.equal(navMenuKey({ ...after }), navMenuKey(after));
});

test('the account menu and the phone drawer list the same entries: Account, My scripts, then Admin for admins', () => {
  // The drawer had its own list and never got My scripts when the menu did:
  // on a phone the history was only reachable by scrolling down the Account page.
  const entries = (isAdmin) => accountLinks(isAdmin).map((l) => [l.label, l.to]);
  assert.deepEqual(entries(false), [['Account', '/dashboard'], ['My scripts', '/dashboard#history']]);
  assert.deepEqual(entries(true), [['Account', '/dashboard'], ['My scripts', '/dashboard#history'], ['Admin', '/admin']]);
});

test('the drawer highlights one account entry at most: Account and My scripts share /dashboard', () => {
  const lit = (pathname, hash) => accountLinks(true).filter((l) => l.active(pathname, hash)).map((l) => l.label);
  assert.deepEqual(lit('/dashboard', ''), ['Account']);
  assert.deepEqual(lit('/dashboard', '#servers'), ['Account']);
  assert.deepEqual(lit('/dashboard', '#history'), ['My scripts']);
  assert.deepEqual(lit('/admin', ''), ['Admin']);
  assert.deepEqual(lit('/pricing', ''), []);
  assert.deepEqual(lit('/scriptforge', '#history'), []);
});

test('the navbar lists the Script Checker and the Handling Tuner with the tools, before Pricing', () => {
  // Signed in or out: the desktop bar and the phone drawer both render NAV_LINKS.
  assert.deepEqual(NAV_LINKS.map((l) => l.label),
    ['Home', 'ScriptForge', 'Convert', 'Fix', 'Script Checker', 'Handling', 'Pricing']);
  const handling = NAV_LINKS.find((l) => l.label === 'Handling');
  assert.equal(handling.to, HANDLING_PATH);
  assert.ok(PUBLIC_PATHS.includes(handling.to), 'the link opens a public page');
  assert.equal(handling.badge, undefined);   // its check is free, a tune is not
  const checker = NAV_LINKS.find((l) => l.label === 'Script Checker');
  assert.equal(checker.to, CHECKER_PATH);
  assert.equal(checker.badge, 'Free');
  assert.ok(PUBLIC_PATHS.includes(checker.to), 'the link opens a public page');
  // The only badge on the bar: nothing else is free.
  assert.deepEqual(NAV_LINKS.filter((l) => l.badge).map((l) => l.label), ['Script Checker']);
});

test('the navbar highlights exactly one link on every page it links to, and none elsewhere', () => {
  const lit = (pathname, search = '') => NAV_LINKS.filter((l) => l.active(pathname, search)).map((l) => l.label);
  assert.deepEqual(lit('/fivem-script-checker'), ['Script Checker']);
  assert.deepEqual(lit('/fivem-script-checker', '?utm_source=x'), ['Script Checker']);
  assert.deepEqual(lit('/'), ['Home']);
  assert.deepEqual(lit('/scriptforge'), ['ScriptForge']);
  assert.deepEqual(lit('/scriptforge', '?c=12'), ['ScriptForge']);
  assert.deepEqual(lit('/scriptforge', '?mode=convert'), ['Convert']);
  assert.deepEqual(lit('/scriptforge', '?mode=fix'), ['Fix']);
  assert.deepEqual(lit('/pricing'), ['Pricing']);
  assert.deepEqual(lit('/dashboard'), []);
  assert.deepEqual(lit('/fivem-script-checker/'), []);
  assert.deepEqual(lit('/fivem-handling-tuner'), ['Handling']);
  assert.deepEqual(lit('/fivem-handling-tuner', '?tune=12'), ['Handling']);
});
