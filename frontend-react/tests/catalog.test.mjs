import test from 'node:test';
import assert from 'node:assert/strict';
import { parseCatalog } from '../src/lib/catalog.ts';
const valid = () => Object.fromEntries(['starter', 'builder', 'studio'].map(key => [key, { credits: 10, amount_cents: 500, currency: 'EUR', label: key }]));
test('accepts a complete catalog', () => assert.equal(parseCatalog(valid()).starter.currency, 'EUR'));
test('rejects old backend catalog without currency', () => {
  const data = valid(); delete data.starter.currency;
  assert.throws(() => parseCatalog(data));
});
test('rejects missing packs, invalid currency, and invalid amounts', () => {
  for (const data of [null, {}, { ...valid(), studio: null }]) assert.throws(() => parseCatalog(data));
  for (const [field, values] of Object.entries({ currency: ['', null, 'EURO'], credits: [0, -1, 1.5, '10'], amount_cents: [0, -1, NaN, '500'] })) {
    for (const value of values) {
      const data = valid(); data.starter[field] = value;
      assert.throws(() => parseCatalog(data));
    }
  }
});
