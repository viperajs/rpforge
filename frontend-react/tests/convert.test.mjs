import test from 'node:test';
import assert from 'node:assert/strict';
import { convertTier, countFileBlocks } from '../src/lib/convertBlocks.ts';

// The converter's price (src/lib/convertBlocks.ts) counts the same file headers
// as the server (backend ai_generator._CONVERT_HEADER_RE): a disagreement is a
// 409 price_changed instead of a conversion.

test('one file with its own section comments is a single file', () => {
  const code = "local QBCore = exports['qb-core']:GetCoreObject()\n"
    + "-- === Config ===\nConfig = {}\n-- === Events ===\nprint(1)\n";
  assert.equal(countFileBlocks(code), 0);
  assert.equal(convertTier(code), 'standard');
});

test('a resource of named files is a whole resource', () => {
  const code = "=== fxmanifest.lua ===\nfx_version 'cerulean'\n\n=== client.lua ===\nprint(1)\n-- === Config ===\n";
  assert.equal(countFileBlocks(code), 2);
  assert.equal(convertTier(code), 'advanced');
});

test('a header in a comment still names a file', () => {
  const code = "-- === fxmanifest.lua ===\nfx_version 'cerulean'\n\n<!-- === html/index.html === -->\n<p>\n";
  assert.equal(countFileBlocks(code), 2);
});

test('counting stays fast on a long run of spaces', () => {
  const start = performance.now();
  countFileBlocks('=== ' + ' '.repeat(20000) + 'x\n');
  countFileBlocks('=== ' + 'a '.repeat(10000) + '\n');
  assert.ok(performance.now() - start < 200);
});
