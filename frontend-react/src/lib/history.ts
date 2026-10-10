// The Account page's history (pages/Dashboard.tsx). The list loads
// /user/generations a page at a time ("Show more"), but "Export TXT" / "Export
// JSON" write rpforge_all, "All Generations": every page, not just the ones
// the list has shown. Pure, so node's test runner can import it.

/** Every row of a paged list, read from offset 0 until a short page. A row a
 * later page repeats (one saved meanwhile shifts the offsets) is kept once. A
 * page that fails rejects the whole read: an export is never a silent subset.
 * `pageSize` must not exceed the endpoint's own cap, or a capped page reads as
 * the last one. */
export async function fetchAllPages<T extends { id: number }>(
  fetchPage: (offset: number, limit: number) => Promise<T[]>,
  pageSize: number,
): Promise<T[]> {
  const all: T[] = [];
  const seen = new Set<number>();
  for (let offset = 0; ; offset += pageSize) {
    const page = await fetchPage(offset, pageSize);
    for (const row of page) {
      if (!seen.has(row.id)) { seen.add(row.id); all.push(row); }
    }
    if (page.length < pageSize) return all;
  }
}
