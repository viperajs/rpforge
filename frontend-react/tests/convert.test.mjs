import test from 'node:test';
import assert from 'node:assert/strict';
import { convertTier, countFileBlocks, convertLines, convertLinePrice, convertNeedsConfirm } from '../src/lib/convertBlocks.ts';
import { convertPrice } from '../src/lib/creditsV2.ts';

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

// A conversion is priced by its lines of Lua and JavaScript (2026-12-06):
// the same count as backend ai_generator.convert_lines, or the button shows a
// price the server refuses (price_changed). These are the backend's own cases
// (tests/test_convert_parts.py LineCountTest).
const RULE = { included: 800, step: 800, step_credits: 2 };

test('convertLines: a whole resource counts its .lua and .js files, never blank lines', () => {
  const code = "=== fxmanifest.lua ===\nfx_version 'cerulean'\n\ngame 'gta5'\n\n"
    + '=== server/main.lua ===\nlocal a = 1\n   \n\tprint(a)\n\n'
    + '=== html/app.js ===\nlet a = 1;\n\nlet b = 2;\n\n'
    + '=== html/style.css ===\na{}\nb{}\n\n=== README.md ===\n# Shop\n';
  assert.equal(convertLines(code), 2 + 2 + 2);
});

test('convertLines: a single file counts every line that holds something', () => {
  assert.equal(convertLines('local a = 1\n\n   \n\t\nprint(a)\n'), 2);
  assert.equal(convertLines('ESX = nil\n-- a comment\nprint(1)'), 3);
  assert.equal(convertLines("-- === Config ===\nConfig = {}\n-- === Events ===\nprint(1)\n"), 4);
  assert.equal(convertLines(''), 0);
});

test('convertLinePrice: the tier\'s price up to 800 lines, then 2 more each further 800 or part', () => {
  assert.equal(convertLinePrice(4, 0, RULE), 4);
  assert.equal(convertLinePrice(4, 800, RULE), 4);
  assert.equal(convertLinePrice(4, 801, RULE), 6);
  assert.equal(convertLinePrice(4, 1600, RULE), 6);
  assert.equal(convertLinePrice(4, 1601, RULE), 8);
  assert.equal(convertLinePrice(1, 2500, RULE), 7);
  assert.equal(convertNeedsConfirm(800, RULE), false);
  assert.equal(convertNeedsConfirm(801, RULE), true);
  assert.equal(convertNeedsConfirm(5000, null), false);
});

test('convertPrice: by its lines before credits v2, by its size after, the tier\'s price without either', () => {
  assert.equal(convertPrice({ credits: 4, convert_lines: RULE }, 90_000, 2000), 8);
  assert.equal(convertPrice({ credits: 4 }, 90_000, 2000), 4);
  assert.equal(convertPrice({ credits: 4, convert: [{ max_chars: 40_000, credits: 5 }, { max_chars: 250_000, credits: 9 }],
    convert_lines: RULE }, 90_000, 2000), 9);
});
