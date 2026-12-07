import test from 'node:test';
import assert from 'node:assert/strict';
import JSZip from 'jszip';
import { readFileSync } from 'node:fs';
import {
  ESCROW_MESSAGE, FIX_CODE_ACCEPT, FIX_ENTRY_MAX_BYTES, FIX_MAX_CODE_BYTES, FIX_MAX_ZIP_BYTES, FIX_PICK_ACCEPT,
  FIX_SOURCE_NAME_MAX_CHARS, FixInputError, assembleFixedZip, binaryProblem,
  UI_KIT_MARKER, classifyPath, codeOnlyZip, decodeText, detectFramework, encodeText, filesLabel, fixAttachKind,
  fixErrorToast, fixPrice, isUiKit, parsePastedFiles, readFixFiles, readFixZip, shownLines, sizeText,
  staleFixedFiles,
} from '../src/lib/fix.ts';

// Fix my script, the browser half (src/lib/fix.ts): reading the zip, what is
// sent, Asset Escrow, the framework, the price, and rebuilding the fixed zip
// byte for byte. The server applies the same rules (backend fix_input.py).

const MANIFEST = "fx_version 'cerulean'\ngame 'gta5'\n\nclient_script 'client.lua'\nserver_script 'server.lua'\ndependency 'qb-core'\n";
const YTD = new Uint8Array([0x52, 0x53, 0x43, 0x37, 0x00, 0xff, 0x10, 0x00, 0x80, 0x9d]);
const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13, 0x49, 0x48, 0x44, 0x52]);

async function zipOf(entries, folder = 'qb-shop/') {
  const zip = new JSZip();
  for (const [name, data] of Object.entries(entries)) zip.file(folder + name, data, { binary: typeof data !== 'string' });
  return new Blob([await zip.generateAsync({ type: 'uint8array', compression: 'DEFLATE' })]);
}

const reject = (promise, code) => assert.rejects(promise, (e) => e instanceof FixInputError && e.code === code);

// RP Forge's own stylesheet in a resource it built (backend ui_kit.py): the
// same 60 KB in every such resource and never where a bug is. Sent, it alone
// would fill the first price bracket.
const KIT = `${UI_KIT_MARKER} 1 - the base look of this resource's UI: themes, icons and components. */\n`
  + ':root { --accent: #2d7dff; }\n'.repeat(2500);

test('the UI kit of a resource RP Forge built stays in the zip', async () => {
  assert.ok(KIT.length > 60_000);
  assert.equal(isUiKit('html/kit.css', KIT), true);
  assert.equal(isUiKit('ui/KIT.css', `\uFEFF\n${KIT}`), true);
  assert.equal(isUiKit('html/kit.css', 'body { margin: 0 }'), false);      // the user's own file of that name
  assert.equal(isUiKit('html/style.css', KIT), false);
  assert.equal(isUiKit('html/kit.css'), false);
  assert.equal(classifyPath('html/kit.css', KIT), 'other');
  assert.equal(classifyPath('html/kit.css', 'body { margin: 0 }'), 'code');

  const source = await readFixZip(await zipOf({
    'fxmanifest.lua': MANIFEST, 'client.lua': 'print(1)\n', 'server.lua': 'print(2)\n',
    'html/index.html': '<link rel="stylesheet" href="kit.css">', 'html/kit.css': KIT, 'html/style.css': 'b{}',
  }), 'qb-shop.zip');
  assert.deepEqual(source.files.map((f) => f.name).filter((n) => n.endsWith('.css')), ['html/style.css']);
  assert.ok(source.otherFiles.includes('html/kit.css'));
  assert.ok(source.codeBytes < 1000);                                      // priced without it

  const pasted = parsePastedFiles(`=== client.lua ===\nprint(1)\n\n=== html/kit.css ===\n${KIT}`);
  assert.deepEqual(pasted.files.map((f) => f.name), ['client.lua']);
  assert.deepEqual(pasted.otherFiles, ['html/kit.css']);
});

test('only source code is sent; assets, SQL, node_modules and bundles stay', () => {
  for (const name of ['fxmanifest.lua', 'client/main.lua', 'html/index.html', 'html/app.js', 'html/style.css', 'locales/en.json']) {
    assert.equal(classifyPath(name, 'x'), 'code', name);
  }
  for (const name of ['stream/car.ytd', 'stream/x.lua', 'html/img/logo.png', 'sounds/a.ogg', 'install.sql', 'README.md',
    'node_modules/a/index.js', 'html/vendor.min.js', 'html/app.min.css', 'web/src/App.tsx']) {
    assert.equal(classifyPath(name, 'x'), 'other', name);
  }
  assert.equal(classifyPath('html/assets/index.js', 'var a=1;'.repeat(500)), 'other');   // one 4000-char line
  assert.equal(classifyPath('config.lua', 'Config = {' + '1,'.repeat(2000) + '}'), 'code');
});

test('a zip is read: wrapper folder stripped, code sent, everything else listed', async () => {
  const src = await readFixZip(await zipOf({
    'fxmanifest.lua': MANIFEST, 'client.lua': "local QBCore = exports['qb-core']:GetCoreObject()\n",
    'server.lua': 'print(1)\r\n', 'stream/shop.ytd': YTD, 'html/logo.png': PNG, 'install.sql': 'CREATE TABLE x (id INT);',
  }), 'qb-shop.zip');
  assert.equal(src.kind, 'zip');
  assert.equal(src.rootPrefix, 'qb-shop/');
  assert.deepEqual(src.files.map((f) => f.name), ['fxmanifest.lua', 'client.lua', 'server.lua']);
  assert.deepEqual(src.otherFiles, ['html/logo.png', 'install.sql', 'stream/shop.ytd']);
  assert.equal(src.files.find((f) => f.name === 'server.lua').content, 'print(1)\r\n');   // CRLF kept for the server
  const bytes = src.files.reduce((n, f) => n + new TextEncoder().encode(f.content).length, 0);
  assert.equal(src.codeBytes, bytes);
  assert.deepEqual(detectFramework(src.files).framework, 'QBCore');
});

test('a zip over 20 MB is refused before it is read', async () => {
  assert.equal(FIX_MAX_ZIP_BYTES, 20 * 1024 * 1024);
  await reject(readFixZip(new Blob([new Uint8Array(FIX_MAX_ZIP_BYTES + 1)]), 'big.zip'), 'zip_too_large');
  await reject(readFixZip(new Blob([new Uint8Array([1, 2, 3])]), 'x.zip'), 'bad_zip');
});

test('code over 250 KB is refused and the biggest files are named', async () => {
  assert.equal(FIX_MAX_CODE_BYTES, 250_000);
  const big = 'x'.repeat(200_000);
  await assert.rejects(readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': big, 'server.lua': big }), 'x.zip'),
    (e) => e.code === 'too_large' && /client\.lua \(200 KB\)/.test(e.message) && /250 KB/.test(e.message));
  const exact = 'y'.repeat(FIX_MAX_CODE_BYTES - new TextEncoder().encode(MANIFEST).length);
  const ok = await readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': exact }), 'x.zip');
  assert.equal(ok.codeBytes, FIX_MAX_CODE_BYTES);
});

test('a size over a limit never reads as the limit', async () => {
  // Rounded to the nearest KB, 250 001..250 499 B read "has 250 KB of code.
  // Fix takes up to 250 KB": a refusal that gave no reason.
  const over = 'y'.repeat(FIX_MAX_CODE_BYTES + 1 - new TextEncoder().encode(MANIFEST).length);
  await assert.rejects(readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': over }), 'x.zip'),
    (e) => e.code === 'too_large' && /has 251 KB of code\. Fix takes up to 250 KB/.test(e.message));
  // The composer's "code files sent (… KB)" sits next to the price, whose
  // brackets end at 60 KB and 250 KB.
  assert.equal(sizeText(60_000), '60 KB');
  assert.equal(sizeText(60_001), '61 KB');
  assert.equal(sizeText(812), '812 B');
});

test('Asset Escrow is refused with its message, whatever form it takes', async () => {
  for (const extra of [{ '.fxap': new Uint8Array([1, 2, 3]) },
    { 'client.lua': new Uint8Array([0x46, 0x58, 0x41, 0x50, 0x01, 0x02, 0xff]) },          // 'FXAP' + binary
    { 'client.lua': new Uint8Array([0xef, 0xbb, 0xbf, 0x46, 0x58, 0x41, 0x50, 0x00]) },    // BOM + 'FXAP'
    { 'server.lua': new Uint8Array([0x6c, 0x6f, 0x63, 0x00, 0x00]) }]) {                    // binary
    await assert.rejects(readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, ...extra }), 'x.zip'),
      (e) => e.code === 'escrow' && e.message === ESCROW_MESSAGE);
  }
  assert.equal(ESCROW_MESSAGE, 'This resource is encrypted (Asset Escrow). Only its author can edit it.');
  assert.equal(binaryProblem(new Uint8Array([0x1b, 0x4c, 0x75, 0x61, 0x54, 0x00])), 'bytecode');
  await reject(readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': new Uint8Array([0x1b, 0x4c, 0x75, 0x61]) }), 'x.zip'), 'bytecode');
  assert.equal(binaryProblem(new TextEncoder().encode("print('FXAP')")), null);
});

test('a zip without code is refused', async () => {
  await reject(readFixZip(await zipOf({ 'stream/a.ytd': YTD, 'img.png': PNG }), 'x.zip'), 'no_files');
});

test('windows-1252 files round-trip byte for byte', () => {
  const latin = new Uint8Array([0x2d, 0x2d, 0x20, 0x63, 0x61, 0x66, 0xe9, 0x20, 0x80, 0x93, 0x81, 0x0a]);   // "-- café €“\x81\n"
  const { text, encoding } = decodeText(latin);
  assert.equal(encoding, 'windows-1252');
  assert.deepEqual(encodeText(text, encoding), latin);
  assert.equal(decodeText(new TextEncoder().encode('ž')).encoding, 'utf-8');
  const bom = new Uint8Array([0xef, 0xbb, 0xbf, 0x61]);
  assert.deepEqual(encodeText(decodeText(bom).text, 'utf-8'), bom);                        // the BOM is kept
  assert.deepEqual(encodeText('Привет', 'windows-1252'), new TextEncoder().encode('Привет'));  // can't: UTF-8
});

test('pasted code: blocks, or one file named after the error', () => {
  const blocks = parsePastedFiles("=== fxmanifest.lua ===\nfx_version 'cerulean'\n\n=== client/main.lua ===\nprint(1)\n");
  assert.deepEqual(blocks.files.map((f) => f.name), ['fxmanifest.lua', 'client/main.lua']);
  assert.equal(blocks.files[1].content, 'print(1)\n');
  const one = parsePastedFiles('print(QBCore)', 'SCRIPT ERROR: @my-res/client/main.lua:3: attempt to index a nil value');
  assert.deepEqual(one.files.map((f) => f.name), ['client/main.lua']);
  assert.equal(parsePastedFiles('print(1)', 'boom').files[0].name, 'script.lua');
  assert.equal(parsePastedFiles('x', 'nui://my-res/html/app.js:12').files[0].name, 'html/app.js');
  assert.throws(() => parsePastedFiles('FXAP\u0001'), (e) => e.code === 'escrow');
  assert.throws(() => parsePastedFiles('=== stream/car.ytd ===\nabc\n'), (e) => e.code === 'not_code');
});

test('framework detection mirrors the server', () => {
  const det = (manifest, code = '') => detectFramework([
    { name: 'fxmanifest.lua', content: manifest }, { name: 'client.lua', content: code }]).framework;
  assert.equal(det("dependency 'qb-core'"), 'QBCore');
  assert.equal(det("shared_script '@es_extended/imports.lua'"), 'ESX');
  assert.equal(det("dependencies { 'qb-core', 'qbx_core' }"), 'Qbox');
  assert.equal(det('', 'local xPlayer = ESX.GetPlayerFromId(source)'), 'ESX');
  assert.equal(det('', 'local p = exports.qbx_core:GetPlayer(source)'), 'Qbox');
  assert.equal(det('', "print('hi')"), 'Standalone');
});

test('the price comes from the tier catalog', () => {
  const tiers = { standard: { fix: [{ max_bytes: 60_000, credits: 1 }, { max_bytes: 250_000, credits: 2 }] },
    advanced: { fix: null }, pro: { fix: [{ max_bytes: 60_000, credits: 4 }, { max_bytes: 250_000, credits: 6 }] } };
  assert.equal(fixPrice(tiers, 'standard', 60_000), 1);
  assert.equal(fixPrice(tiers, 'standard', 60_001), 2);
  assert.equal(fixPrice(tiers, 'pro', 250_000), 6);
  assert.equal(fixPrice(tiers, 'pro', 250_001), null);
  assert.equal(fixPrice(tiers, 'advanced', 10), null);
  assert.equal(fixPrice(null, 'standard', 10), null);
});

test('the fixed zip copies every untouched entry byte for byte', async () => {
  const latin = new Uint8Array([0x2d, 0x2d, 0x20, 0xe9, 0x0a, 0x70, 0x72, 0x69, 0x6e, 0x74, 0x28, 0x31, 0x29, 0x0a]);
  const original = await zipOf({
    'fxmanifest.lua': MANIFEST, 'client.lua': 'print(1)\r\n', 'server.lua': 'local x = GetCoreObjects()\n',
    'config.lua': latin, 'stream/shop.ytd': YTD, 'html/logo.png': PNG,
  });
  const src = await readFixZip(original, 'qb-shop.zip');
  const result = {
    files: [
      ...src.files.map((f) => (f.name === 'server.lua' ? { ...f, content: 'local x = GetCoreObject()\n' } : f)),
      { name: 'shared/new.lua', content: 'Shared = {}\n', encoding: 'utf-8' },
      { name: 'RPFORGE_FIX.md', content: '# Fix\n', encoding: 'utf-8' },
    ],
    changes: [{ name: 'server.lua', status: 'modified', added: 1, removed: 1,
      diff: '--- a/server.lua\n+++ b/server.lua\n@@ -1 +1 @@\n-local x = GetCoreObjects()\n+local x = GetCoreObject()' },
      { name: 'shared/new.lua', status: 'added', diff: '', added: 1, removed: 0 }],
    notes_file: 'RPFORGE_FIX.md',
  };
  // The config.lua the server returns unchanged is windows-1252 text; it must come back as its own bytes.
  assert.equal(src.files.find((f) => f.name === 'config.lua').encoding, 'windows-1252');
  const fixed = await JSZip.loadAsync(await (await assembleFixedZip(src, result)).arrayBuffer());
  const before = await JSZip.loadAsync(await original.arrayBuffer());
  for (const name of ['qb-shop/fxmanifest.lua', 'qb-shop/client.lua', 'qb-shop/config.lua', 'qb-shop/stream/shop.ytd', 'qb-shop/html/logo.png']) {
    assert.deepEqual(await fixed.file(name).async('uint8array'), await before.file(name).async('uint8array'), name);
  }
  assert.equal(await fixed.file('qb-shop/server.lua').async('string'), 'local x = GetCoreObject()\n');
  assert.equal(await fixed.file('qb-shop/shared/new.lua').async('string'), 'Shared = {}\n');
  assert.equal(await fixed.file('qb-shop/RPFORGE_FIX.md').async('string'), '# Fix\n');
});

test('a changed windows-1252 file is written back in windows-1252', async () => {
  const latin = new Uint8Array([0x2d, 0x2d, 0x20, 0xe9, 0x0a]);                 // "-- é\n"
  const src = await readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': latin }), 'x.zip');
  const file = src.files.find((f) => f.name === 'client.lua');
  const result = { files: [{ ...file, content: `${file.content}print(1)\n` }],
    changes: [{ name: 'client.lua', status: 'modified', added: 1, removed: 0,
      diff: '--- a/client.lua\n+++ b/client.lua\n@@ -1 +1,2 @@\n -- \u00e9\n+print(1)' }], notes_file: null };
  const fixed = await JSZip.loadAsync(await (await assembleFixedZip(src, result)).arrayBuffer());
  assert.deepEqual(await fixed.file('qb-shop/client.lua').async('uint8array'),
    new Uint8Array([...latin, 0x70, 0x72, 0x69, 0x6e, 0x74, 0x28, 0x31, 0x29, 0x0a]));
});

test('a zip two folders deep without a manifest: the fix lands in the right file', async () => {
  // The page takes the first folder off, the server the second one (to give
  // the fixer a root-level resource) and puts it back on every name it returns.
  const original = await zipOf({ 'b/x.lua': 'print(1)\n', 'b/y.lua': 'print(2)\n' }, 'a/');
  const src = await readFixZip(original, 'a.zip');
  assert.equal(src.rootPrefix, 'a/');
  assert.deepEqual(src.files.map((f) => f.name), ['b/x.lua', 'b/y.lua']);
  const result = {
    files: [{ name: 'b/x.lua', content: 'print(10)\n', encoding: 'utf-8' }, { name: 'b/y.lua', content: 'print(2)\n', encoding: 'utf-8' },
      { name: 'b/RPFORGE_FIX.md', content: '# Fix\n', encoding: 'utf-8' }],
    changes: [{ name: 'b/x.lua', status: 'modified', added: 1, removed: 1,
      diff: '--- a/b/x.lua\n+++ b/b/x.lua\n@@ -1 +1 @@\n-print(1)\n+print(10)' }],
    notes_file: 'b/RPFORGE_FIX.md',
  };
  const fixed = await JSZip.loadAsync(await (await assembleFixedZip(src, result)).arrayBuffer());
  assert.equal(await fixed.file('a/b/x.lua').async('string'), 'print(10)\n');
  assert.equal(await fixed.file('a/b/RPFORGE_FIX.md').async('string'), '# Fix\n');
});

test('a fix that does not line up with the zip is never downloaded without it', async () => {
  const src = await readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': 'print(1)\n',
    'html/app.js': 'x'.repeat(4000) }), 'qb-shop.zip');
  assert.deepEqual(src.otherFiles, ['html/app.js']);                     // a minified bundle: not sent
  const missing = { files: [{ name: 'x.lua', content: 'print(10)\n' }], notes_file: null,
    changes: [{ name: 'x.lua', status: 'modified', diff: '', added: 1, removed: 1 }] };
  await reject(assembleFixedZip(src, missing), 'zip_mismatch');
  const taken = { files: [{ name: 'html/app.js', content: 'rebuilt()\n' }], notes_file: null,
    changes: [{ name: 'html/app.js', status: 'added', diff: '', added: 1, removed: 0 }] };
  await reject(assembleFixedZip(src, taken), 'zip_mismatch');
});

test('a zip whose fixed file is not the one that was fixed is refused, not mixed into the download', async () => {
  // After a reload the card asks for the zip again, and the full download
  // replaces each fixed file whole. Until 2026-10-10 any zip with the same
  // file names passed: another resource got this one's manifest, and the
  // resource edited since lost the edits in the fixed file.
  const files = { 'fxmanifest.lua': MANIFEST, 'client.lua': 'print(1)\n',
    'server.lua': '\ufeff-- shop\r\nlocal a = 1\r\nprint(a)\r\n' };
  const result = { notes_file: null,
    files: [
      { name: 'fxmanifest.lua', content: MANIFEST.replace("game 'gta5'\n", "game 'gta5'\nlua54 'yes'\n"), encoding: 'utf-8' },
      { name: 'client.lua', content: 'print(1)\n', encoding: 'utf-8' },
      { name: 'server.lua', content: '\ufeff-- shop\r\nlocal a = 1\r\nlocal b = 2\r\nprint(a)\r\n', encoding: 'utf-8' }],
    // As the server sends them (fix_edits.unified_diffs): LF text, no BOM.
    changes: [
      { name: 'fxmanifest.lua', status: 'modified', added: 1, removed: 0,
        diff: "--- a/fxmanifest.lua\n+++ b/fxmanifest.lua\n@@ -1,5 +1,6 @@\n fx_version 'cerulean'\n game 'gta5'\n+lua54 'yes'\n \n client_script 'client.lua'\n server_script 'server.lua'" },
      { name: 'server.lua', status: 'modified', added: 1, removed: 0,
        diff: '--- a/server.lua\n+++ b/server.lua\n@@ -1,3 +1,4 @@\n -- shop\n local a = 1\n+local b = 2\n print(a)' }],
  };
  const fixedZip = async (entries, folder) => assembleFixedZip(await readFixZip(await zipOf(entries, folder), 'x.zip'), result);
  const same = await JSZip.loadAsync(await (await fixedZip(files)).arrayBuffer());
  assert.match(await same.file('qb-shop/fxmanifest.lua').async('string'), /lua54 'yes'/);
  // Another resource with the same file names.
  await reject(fixedZip({ ...files, 'fxmanifest.lua': "-- garage\nfx_version 'cerulean'\ngame 'gta5'\n" }, 'garage/'),
    'zip_mismatch');
  // This resource edited since, below the lines the fix touched.
  await reject(fixedZip({ ...files, 'fxmanifest.lua': `${MANIFEST}dependency 'ox_lib'\n` }), 'zip_mismatch');
  // Edited only in a file the fix didn't change: that file is the zip's.
  const elsewhere = await JSZip.loadAsync(await (await fixedZip({ ...files, 'client.lua': 'print(2)\n' })).arrayBuffer());
  assert.equal(await elsewhere.file('qb-shop/client.lua').async('string'), 'print(2)\n');
});

test("the card's re-attach check reads lines as the server's diff does, and never refuses the zip that was fixed", async () => {
  // FixCard refuses such a zip when it is added (staleFixedFiles) instead of
  // saying the download now has the whole resource. The server numbers diff
  // lines with Python's splitlines(): U+2028 and a form feed end a line too.
  const nui = "local s = 'a\u2028b'\n-- page\fbreak\nprint(s)\n";
  const change = { name: 'nui.lua', status: 'modified', added: 1, removed: 0,
    diff: '--- a/nui.lua\n+++ b/nui.lua\n@@ -3,3 +3,4 @@\n -- page\n break\n print(s)\n+print(1)' };
  const result = { notes_file: null, changes: [change],
    files: [{ name: 'fxmanifest.lua', content: MANIFEST }, { name: 'nui.lua', content: `${nui}print(1)\n` }] };
  const src = await readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'nui.lua': nui }), 'qb-nui.zip');
  assert.deepEqual(staleFixedFiles(src, result), []);
  const edited = await readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'nui.lua': `-- v2\n${nui}` }), 'qb-nui.zip');
  assert.deepEqual(staleFixedFiles(edited, result), ['nui.lua']);
  // A diff the server cut short can't be read back; the zip that was fixed still passes.
  const cut = { ...result, changes: [{ ...change, diff: `${change.diff.slice(0, change.diff.indexOf('\n print(s)'))}\n… (diff cut here)` }] };
  assert.deepEqual(staleFixedFiles(src, cut), []);
});

test('a file saved as UTF-16 is not called encrypted', async () => {
  const utf16le = (text) => new Uint8Array([...text].flatMap((c) => [c.charCodeAt(0), 0]));
  const body = utf16le('local x = 1\nprint(x)\n');
  assert.equal(binaryProblem(body), 'utf16');
  assert.equal(binaryProblem(new Uint8Array([0xff, 0xfe, ...body])), 'utf16');
  const noise = new Uint8Array(1500).map((_, i) => ((i * 7919) % 251) + 1);
  noise[700] = 0;
  noise[701] = 0;
  assert.equal(binaryProblem(noise), 'escrow');
  assert.equal(binaryProblem(new TextEncoder().encode('print(1)')), null);
  await reject(readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': body }), 'x.zip'), 'utf16');
});

test("an error toast names the user's files; the visit journey logs only the error's code", async () => {
  // Every error toast is logged to the admin visit journey (toast.tsx →
  // trackEvent): fixed labels and our own messages, never user content. Until
  // 2026-10-09 a Fix zip's refusal logged "client/HEIST_ADMIN.lua is in the
  // resource twice." with the user's file name in it.
  const secret = 'client/heist_admin.lua';
  const caught = async (promise) => promise.then(() => assert.fail('not refused'), (e) => e);
  const errors = [
    await caught(readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, [secret]: 'print(1)\n',
      [secret.toUpperCase()]: 'print(2)\n' }), 'x.zip')),
    await caught(readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, [secret]: new Uint8Array([0x1b, 0x4c, 0x75, 0x61]) }), 'x.zip')),
    await caught(readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST,
      [secret]: new Uint8Array([...'print(1)\n'].flatMap((c) => [c.charCodeAt(0), 0])) }), 'x.zip')),
    await caught(readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, [secret]: 'x'.repeat(FIX_MAX_CODE_BYTES) }), 'x.zip')),
    await caught(Promise.resolve().then(() => parsePastedFiles(`=== ${secret.replace('.lua', '.ytd')} ===\nabc\n`))),
    await caught(assembleFixedZip(await readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': 'print(1)\n' }), 'x.zip'),
      { files: [{ name: secret, content: 'print(10)\n' }], notes_file: null,
        changes: [{ name: secret, status: 'modified', diff: '', added: 1, removed: 1 }] })),
  ];
  assert.deepEqual(errors.map((e) => e.code), ['duplicate', 'bytecode', 'utf16', 'too_large', 'not_code', 'zip_mismatch']);
  for (const e of errors) {
    const { message, log } = fixErrorToast(e, "Couldn't read that zip.");
    assert.equal(message, e.message);
    assert.match(message, /heist_admin/i, e.code);                     // the user is told which file
    assert.equal(log, `Fix zip: ${e.code}`);
  }
  assert.deepEqual(fixErrorToast(new Error('JSZip internals'), "Couldn't read that zip."),
    { message: "Couldn't read that zip.", log: "Couldn't read that zip." });
});

test('without the original zip, the code files and the notes in a folder', async () => {
  const zip = await JSZip.loadAsync(await (await codeOnlyZip({
    files: [{ name: 'client.lua', content: 'print(1)\n' }, { name: 'RPFORGE_FIX.md', content: '# Fix\n' }],
    changes: [], notes_file: 'RPFORGE_FIX.md' }, 'qb-shop')).arrayBuffer());
  assert.deepEqual(Object.keys(zip.files).filter((n) => !zip.files[n].dir).sort(), ['qb-shop/RPFORGE_FIX.md', 'qb-shop/client.lua']);
});

test('the code cap from /limits is the one the page holds a fix to, zip or paste', async () => {
  // The env can lower CAP_FIX_CODE_BYTES under 250 KB; past twice it the server
  // records a strike, so the page must refuse at the cap in force.
  const body = 'y'.repeat(120_000);
  const zip = () => zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': body });
  assert.ok((await readFixZip(await zip(), 'x.zip')).codeBytes > 120_000);   // under the default 250 KB
  await assert.rejects(readFixZip(await zip(), 'x.zip', 100_000),
    (e) => e instanceof FixInputError && e.code === 'too_large' && /Fix takes up to 100 KB/.test(e.message));
  const paste = `=== fxmanifest.lua ===\n${MANIFEST}\n=== client.lua ===\n${body}\n`;
  assert.ok(parsePastedFiles(paste, '').codeBytes > 120_000);
  assert.throws(() => parsePastedFiles(paste, '', 100_000),
    (e) => e instanceof FixInputError && e.code === 'too_large' && /Fix takes up to 100 KB/.test(e.message));
});

// ─── Files attached on their own (readFixFiles) ─────────────────────────────

const file = (name, body) => new File([body], name);
const utf16 = (text) => new Uint8Array([0xff, 0xfe, ...[...text].flatMap((c) => [c.charCodeAt(0), 0])]);

test('the composer takes one .zip, or code files — never both, never two zips', () => {
  assert.equal(fixAttachKind(['qb-shop.zip']), 'zip');
  assert.equal(fixAttachKind(['qb-shop.ZIP']), 'zip');
  assert.equal(fixAttachKind(['config.lua']), 'files');
  assert.equal(fixAttachKind(['config.lua', 'client.lua', 'html/index.html']), 'files');
  assert.equal(fixAttachKind(['server.lua'], true), 'files');
  for (const [names, adding] of [[['a.zip', 'b.zip'], false], [['a.zip', 'config.lua'], false], [['a.zip'], true]]) {
    assert.throws(() => fixAttachKind(names, adding), (e) => e instanceof FixInputError && e.code === 'mixed_attachment'
      && e.message === 'Attach one .zip on its own, or code files without a zip.');
  }
  // The pickers offer what Fix reads: every code type, and a zip on the first one only.
  assert.equal(FIX_CODE_ACCEPT, '.lua,.js,.html,.htm,.css,.json');
  assert.equal(FIX_PICK_ACCEPT, `.zip,application/zip,${FIX_CODE_ACCEPT}`);
});

test('one file: sent as it is, named by itself, with no folder', async () => {
  const src = await readFixFiles([file('config.lua', 'Config = {}\nConfig.Price = 5\n')]);
  assert.equal(src.kind, 'files');
  assert.equal(src.label, 'config.lua');
  assert.deepEqual(src.files, [{ name: 'config.lua', content: 'Config = {}\nConfig.Price = 5\n', encoding: 'utf-8' }]);
  assert.deepEqual([src.otherFiles, src.rootPrefix, src.zip], [[], '', null]);
  assert.equal(src.codeBytes, 29);
  assert.deepEqual(detectFramework(src.files).framework, 'Standalone');
});

test('several files: the manifest first, the label "<first> + N more"', async () => {
  const src = await readFixFiles([file('server.lua', 'print(2)\n'), file('fxmanifest.lua', MANIFEST),
    file('client.lua', 'print(1)\n')]);
  assert.deepEqual(src.files.map((f) => f.name), ['fxmanifest.lua', 'client.lua', 'server.lua']);
  assert.equal(src.label, 'fxmanifest.lua + 2 more');
  assert.equal(detectFramework(src.files).framework, 'QBCore');
});

test('"Add files" adds to the files attached; the same file picked again is taken once', async () => {
  const first = await readFixFiles([file('client.lua', 'print(1)\n')]);
  const both = await readFixFiles([file('server.lua', 'print(2)\n')], FIX_MAX_CODE_BYTES, first);
  assert.deepEqual(both.files.map((f) => f.name), ['client.lua', 'server.lua']);
  assert.equal(both.label, 'client.lua + 1 more');
  assert.equal(both.codeBytes, first.codeBytes + 9);
  const again = await readFixFiles([file('client.lua', 'print(1)\n')], FIX_MAX_CODE_BYTES, both);
  assert.deepEqual(again.files, both.files);
  // A zip is never added to: `existing` is loose files only.
  const zip = await readFixZip(await zipOf({ 'fxmanifest.lua': MANIFEST, 'client.lua': 'print(1)\n' }), 'x.zip');
  assert.deepEqual((await readFixFiles([file('server.lua', 'print(2)\n')], FIX_MAX_CODE_BYTES, zip)).files.map((f) => f.name),
    ['server.lua']);
});

test('two files of the same name are refused: without a folder only the zip tells them apart', async () => {
  const client = await readFixFiles([file('main.lua', 'print("client")\n')]);
  await assert.rejects(readFixFiles([file('main.lua', 'print("server")\n')], FIX_MAX_CODE_BYTES, client),
    (e) => e instanceof FixInputError && e.code === 'duplicate' && /Attach the resource as a \.zip instead\./.test(e.message)
      && /two named main\.lua/.test(e.message));
  await reject(readFixFiles([file('main.lua', 'a\n'), file('MAIN.lua', 'b\n')]), 'duplicate');
});

test('loose files are refused for what a zip is: escrow, bytecode, UTF-16, not code, minified', async () => {
  await reject(readFixFiles([file('client.lua', 'FXAP\x00\x01\x02')]), 'escrow');
  await reject(readFixFiles([file('client.lua', 'print(1)\n'), file('server.fxap', 'x')]), 'escrow');
  await reject(readFixFiles([file('client.lua', new Uint8Array([0x1b, 0x4c, 0x75, 0x61, 0x54]))]), 'bytecode');
  await assert.rejects(readFixFiles([file('client.lua', utf16('print(1)\n'))]),
    (e) => e.code === 'utf16' && /saved as UTF-16/.test(e.message));
  for (const name of ['shop_sign.ytd', 'install.sql', 'logo.png', 'README.md', 'notes']) {
    await assert.rejects(readFixFiles([file(name, 'x')]), (e) => e.code === 'not_code' && e.message.startsWith(name), name);
  }
  await assert.rejects(readFixFiles([file('app.min.js', 'x')]), (e) => e.code === 'not_code' && /minified/.test(e.message));
  await assert.rejects(readFixFiles([file('app.js', `var a=${'1+'.repeat(2000)}1;`)]),
    (e) => e.code === 'not_code' && /app\.js is minified/.test(e.message));
  // Names the server would refuse (fix_input / zip_extract._is_safe_member_name).
  for (const name of ['a===b.lua', 'a\tb.lua', `${'x'.repeat(300)}.lua`]) await reject(readFixFiles([file(name, 'x')]), 'bad_path');
});

test('windows-1252 is kept; a file over the read limit is refused before it is read', async () => {
  const src = await readFixFiles([file('client.lua', new Uint8Array([...encodeText("print('caf\u00e9')\n", 'windows-1252')]))]);
  assert.equal(src.files[0].encoding, 'windows-1252');
  assert.equal(src.files[0].content, "print('caf\u00e9')\n");
  const huge = { name: 'client.lua', size: FIX_ENTRY_MAX_BYTES + 1, arrayBuffer: () => assert.fail('read') };
  await reject(readFixFiles([huge]), 'too_large');
});

test("RP Forge's own kit.css is left out, not refused; alone, there is nothing to fix", async () => {
  const src = await readFixFiles([file('kit.css', KIT), file('app.js', 'console.log(1)\n')]);
  assert.deepEqual(src.files.map((f) => f.name), ['app.js']);
  assert.deepEqual(src.otherFiles, ['kit.css']);
  assert.equal(src.label, 'app.js + 1 more');
  assert.deepEqual((await readFixFiles([file('kit.css', KIT)], FIX_MAX_CODE_BYTES, src)).otherFiles, ['kit.css']);
  await reject(readFixFiles([file('kit.css', KIT)]), 'no_files');
  assert.equal(classifyPath('kit.css', 'body { margin: 0 }'), 'code');   // the user's own kit.css is sent
});

test('loose files are held to the code cap from /limits and to 300 files', async () => {
  const body = 'y'.repeat(120_000);
  assert.ok((await readFixFiles([file('client.lua', body)])).codeBytes === 120_000);
  await assert.rejects(readFixFiles([file('client.lua', body)], 100_000),
    (e) => e.code === 'too_large' && /Fix takes up to 100 KB/.test(e.message));
  const many = Array.from({ length: 301 }, (_, i) => file(`f${i}.lua`, 'x\n'));
  await reject(readFixFiles(many), 'too_many_files');
});

test('the label is at most what the server takes as a source name', () => {
  assert.equal(filesLabel(['config.lua']), 'config.lua');
  assert.equal(filesLabel(['a.lua', 'b.lua', 'c.lua']), 'a.lua + 2 more');
  const long = `${'n'.repeat(280)}.lua`;
  const one = filesLabel([long]);
  const many = filesLabel([long, 'b.lua']);
  assert.equal(one.length, FIX_SOURCE_NAME_MAX_CHARS);
  assert.equal(many.length, FIX_SOURCE_NAME_MAX_CHARS);
  assert.ok(one.endsWith('…') && many.endsWith('… + 1 more'));
});

// ─── The line count shown before the quote ──────────────────────────────────

// backend/tests/fixtures/shown_lines.json: the sets and the counts, checked
// against Python itself by backend tests/test_size_quote.py.
const SHOWN = JSON.parse(readFileSync(new URL('../../backend/tests/fixtures/shown_lines.json', import.meta.url), 'utf-8'));

test('shownLines counts as the server does: every case of the shared fixture', () => {
  assert.ok(SHOWN.cases.length >= 10);
  for (const c of SHOWN.cases) assert.equal(shownLines(c.files), c.lines, c.why);
});

test("shownLines strips what Python's rstrip strips and breaks where splitlines breaks — no other character", () => {
  const breaks = new Set(SHOWN.line_breaks);
  const space = new Set(SHOWN.whitespace);
  for (let code = 0; code <= 0xffff; code += 1) {
    if (code >= 0xd800 && code <= 0xdfff) continue;
    const c = String.fromCharCode(code);
    const one = [{ name: 'a.lua', content: `x\n${c}` }];
    assert.equal(shownLines(one), space.has(c) ? 1 : 2, `U+${code.toString(16)} at the end`);
    const two = [{ name: 'a.lua', content: `x${c}y` }];
    assert.equal(shownLines(two), breaks.has(c) ? 2 : 1, `U+${code.toString(16)} between`);
  }
  assert.equal(shownLines([{ name: 'a.lua', content: 'x\r\ny' }]), 2);   // CRLF is one break
  assert.equal(shownLines([{ name: 'a.css', content: 'x\ny' }, { name: 'a.json', content: '{\n}' }]), 0);
});
