import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { ACCOUNT_EMAILS_HINT, ACCOUNT_EMAILS_LABEL } from '../src/lib/accountEmails.ts';

const PY = readFileSync(new URL('../../backend/lifecycle_emails.py', import.meta.url), 'utf8');

test('the Account switch says what the server sends and how often', () => {
  assert.equal(ACCOUNT_EMAILS_LABEL, 'Emails about my account');
  assert.match(PY, /^GAP = timedelta\(hours=72\)$/m);
  assert.match(ACCOUNT_EMAILS_HINT, /Never more than one every 3 days\./);
  assert.match(PY, /^INACTIVE_AFTER = timedelta\(days=21\)$/m);
  assert.match(ACCOUNT_EMAILS_HINT, /after 3 weeks away/);
});
