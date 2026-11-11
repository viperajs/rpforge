import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import JSZip from 'jszip';
import { SHOWCASE_FILES, totalLines } from '../src/lib/showcaseFiles.ts';

// The home page lists the files of the two resources it shows and offers their
// zips (src/lib/showcaseFiles.ts, public/showcase/*.zip). The list is what the
// zip holds: every text file with its line count, nothing the zip lacks, and no
// operating-system leftovers in the download.

const TEXT = /\.(lua|js|html|css|sql|md)$/;

for (const [key, res] of Object.entries(SHOWCASE_FILES)) {
  test(`${key}: the listed files are the zip's own`, async () => {
    const zip = await JSZip.loadAsync(readFileSync(new URL(`../public${res.zip}`, import.meta.url)));
    const entries = Object.values(zip.files).filter((f) => !f.dir);
    for (const e of entries) {
      assert.ok(e.name.startsWith(`${res.folder}/`), `${e.name} is outside ${res.folder}/`);
      assert.doesNotMatch(e.name, /\.DS_Store|__MACOSX/, 'no macOS leftovers');
    }
    const text = entries.filter((e) => TEXT.test(e.name)).map((e) => e.name.slice(res.folder.length + 1)).sort();
    assert.deepEqual(res.files.map((f) => f.name).sort(), text);
    for (const f of res.files) {
      const content = await zip.file(`${res.folder}/${f.name}`).async('string');
      assert.equal(content.replace(/\n+$/, '').split('\n').length, f.lines, `${f.name} line count`);
    }
    assert.equal(res.files[0].name, 'fxmanifest.lua');
    assert.equal(res.files.at(-1).name, 'README.md');
    assert.equal(!!res.extra, entries.length > res.files.length, 'the note says whether the zip holds more');
    assert.equal(totalLines(res), res.files.reduce((n, f) => n + f.lines, 0));
  });
}
