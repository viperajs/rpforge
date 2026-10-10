import test from 'node:test';
import assert from 'node:assert/strict';
import { fetchAllPages } from '../src/lib/history.ts';

// The Account page's "Export TXT" / "Export JSON" (src/lib/history.ts, used by
// pages/Dashboard.tsx). The list shows /user/generations a page at a time
// ("Show more"); until 2026-10-10 the export wrote only the pages the list had
// loaded, into files named rpforge_all and headed "All Generations": with 26
// generations and no "Show more" click, 6 were silently left out.

const rows = (n) => Array.from({ length: n }, (_, i) => ({ id: n - i }));   // newest first

/** /user/generations over `all`, recording each request's offset. */
function server(all) {
  const offsets = [];
  const fetchPage = async (offset, limit) => { offsets.push(offset); return all.slice(offset, offset + limit); };
  return { fetchPage, offsets };
}

test('every generation, not just the first page', async () => {
  const all = rows(26);
  const { fetchPage, offsets } = server(all);
  assert.deepEqual(await fetchAllPages(fetchPage, 20), all);
  assert.deepEqual(offsets, [0, 20], 'the short second page is the last');
});

test('a history that fills its last page reads one empty page to know it is the end', async () => {
  const all = rows(40);
  const { fetchPage, offsets } = server(all);
  assert.deepEqual(await fetchAllPages(fetchPage, 20), all);
  assert.deepEqual(offsets, [0, 20, 40]);
});

test('no generations: one read, nothing to export', async () => {
  const { fetchPage, offsets } = server([]);
  assert.deepEqual(await fetchAllPages(fetchPage, 20), []);
  assert.deepEqual(offsets, [0]);
});

test('a generation saved during the export shifts the pages: the repeated one is kept once', async () => {
  let all = rows(30);
  const offsets = [];
  const fetchPage = async (offset, limit) => {
    offsets.push(offset);
    const page = all.slice(offset, offset + limit);
    if (offset === 0) all = [{ id: 31 }, ...all];   // lands after the first read
    return page;
  };
  const got = await fetchAllPages(fetchPage, 20);
  assert.deepEqual(got.map((g) => g.id), rows(30).map((g) => g.id));
});

test('a page that fails fails the export: never a silent subset', async () => {
  const all = rows(26);
  const fetchPage = async (offset, limit) => {
    if (offset > 0) throw new Error('HTTP 500');
    return all.slice(offset, offset + limit);
  };
  await assert.rejects(fetchAllPages(fetchPage, 20), /HTTP 500/);
});
