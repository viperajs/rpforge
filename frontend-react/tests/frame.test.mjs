import test from 'node:test';
import assert from 'node:assert/strict';
import { frameClasses } from '../src/lib/frame.ts';

// The page frame (src/lib/frame.ts, used by components/Layout.tsx).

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
