import test from 'node:test';
import assert from 'node:assert/strict';
import { frameClasses, toastStackClasses } from '../src/lib/frame.ts';

// The page frame (src/lib/frame.ts, used by components/Layout.tsx) and the
// toast stack beside it (used by lib/toast.tsx).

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
