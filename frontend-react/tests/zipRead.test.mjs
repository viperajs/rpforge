import test from 'node:test';
import assert from 'node:assert/strict';
import JSZip from 'jszip';
import { EntryTooLarge, readEntry } from '../src/lib/zipRead.ts';
import { CONVERT_ENTRY_MAX_BYTES, MAX_CONVERT_CHARS, resourceRootPrefix, zipToBlocks } from '../src/lib/chat.ts';
import { FIX_ENTRY_MAX_BYTES, FixInputError, readFixZip } from '../src/lib/fix.ts';

// Zips are unpacked in the browser (Convert: lib/chat.ts, Fix: lib/fix.ts).
// An entry is read through readEntry, which stops at a cap: `entry.async()`
// inflated the whole entry first, so a few kilobytes of zip that unpack to
// gigabytes killed the tab.

async function zipOf(entries) {
  const zip = new JSZip();
  for (const [name, data] of Object.entries(entries)) zip.file(name, data);
  return new Blob([await zip.generateAsync({ type: 'uint8array', compression: 'DEFLATE' })]);
}

const MANIFEST = "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n";

test('readEntry returns the bytes of an entry under its cap', async () => {
  const zip = await JSZip.loadAsync(await (await zipOf({ 'a.lua': 'print(1)\n' })).arrayBuffer());
  assert.equal(new TextDecoder().decode(await readEntry(zip.file('a.lua'), 100)), 'print(1)\n');
});

test('readEntry stops at the cap instead of unpacking the whole entry', async () => {
  const bomb = await zipOf({ 'a.lua': new Uint8Array(64 * 1024 * 1024) });
  assert.ok(bomb.size < 200_000, `the zip itself is small (${bomb.size} bytes)`);
  const zip = await JSZip.loadAsync(await bomb.arrayBuffer());
  await assert.rejects(readEntry(zip.file('a.lua'), 1000), (e) => e instanceof EntryTooLarge && e.entryName === 'a.lua');
});

test('Convert: a resource zip becomes === file === text, manifest first, wrapper folder stripped', async () => {
  const out = await zipToBlocks(await zipOf({
    'qb-shop/server.lua': 'print(2)\n', 'qb-shop/fxmanifest.lua': MANIFEST, 'qb-shop/logo.png': new Uint8Array(10),
    '__MACOSX/qb-shop/._server.lua': 'x',
  }));
  assert.equal(out.tooLarge, false);
  assert.equal(out.count, 2);
  assert.equal(out.code, `=== fxmanifest.lua ===\n${MANIFEST}\n\n=== server.lua ===\nprint(2)\n`);
});

test('Convert: a file that unpacks past its cap, or text over the limit, is too large — never read whole', async () => {
  const bomb = await zipToBlocks(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': new Uint8Array(CONVERT_ENTRY_MAX_BYTES * 8) }));
  assert.equal(bomb.tooLarge, true);
  assert.equal(bomb.code, '');
  const many = {};
  for (let i = 0; i < 6; i += 1) many[`f${i}.lua`] = 'x'.repeat(MAX_CONVERT_CHARS / 5);
  assert.equal((await zipToBlocks(await zipOf(many))).tooLarge, true);
});

test('Convert: a BOM survives', async () => {
  const out = await zipToBlocks(await zipOf({ 'client.lua': '﻿print(1)\n' }));
  assert.equal(out.code, '=== client.lua ===\n﻿print(1)\n');
});

test('Fix: a code file that unpacks past the per-file cap is refused in words', async () => {
  const zip = await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': new Uint8Array(FIX_ENTRY_MAX_BYTES + 1).fill(97) });
  await assert.rejects(readFixZip(zip, 'x.zip'),
    (e) => e instanceof FixInputError && e.code === 'too_large' && /client\.lua unpacks to more than 8\.0 MB/.test(e.message));
});

test('the wrapper folder rule', () => {
  assert.equal(resourceRootPrefix(['qb-lab/fxmanifest.lua', 'qb-lab/client.lua']), 'qb-lab/');
  assert.equal(resourceRootPrefix(['fxmanifest.lua', 'html/index.html']), '');
});
