import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { tabTarget } from '../src/lib/dialog.ts';

// A modal dialog keeps Tab inside it (src/lib/dialog.ts; the hook that also
// closes on Escape and gives focus back is src/lib/useDialog.ts).

test('Tab wraps at the ends and comes in from outside', () => {
  assert.equal(tabTarget(3, 2, false), 0);     // last → first
  assert.equal(tabTarget(3, 0, true), 2);      // Shift+Tab on the first → last
  assert.equal(tabTarget(3, -1, false), 0);    // focus is on the box or behind the overlay
  assert.equal(tabTarget(3, -1, true), 2);
});

test('inside the dialog the browser moves focus itself', () => {
  assert.equal(tabTarget(3, 0, false), null);
  assert.equal(tabTarget(3, 1, true), null);
  assert.equal(tabTarget(0, -1, false), null);  // nothing to focus
});

test('every modal dialog uses the hook', () => {
  for (const file of ['components/AuthModal.tsx', 'components/UpgradeModal.tsx', 'components/PairedServers.tsx',
    'components/admin/UsersTab.tsx', 'components/admin/AdminGate.tsx']) {
    const source = readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
    assert.match(source, /useDialog</, file);
    assert.match(source, /ref=\{boxRef\}/, file);
  }
});
