import { useEffect, useRef, useState } from 'react';
import { adminFetch } from '../../lib/admin';
import type { Page } from '../../lib/admin';

/** A newest-first admin list fetched a page at a time. `path(offset)` builds
 * the request; the list reloads from the top whenever `key` changes (the
 * search and filters). A slow answer to an old search never overwrites a newer one. */
export function usePagedList<T>(path: (offset: number) => string, key: string) {
  const [items, setItems] = useState<T[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const seq = useRef(0);

  async function load(reset: boolean, offset: number) {
    const mine = ++seq.current;
    setLoading(true);
    try {
      const page = await adminFetch<Page<T>>(path(offset));
      if (mine !== seq.current) return;
      setItems((prev) => (reset ? page.items : [...prev, ...page.items]));
      setHasMore(page.has_more);
      setError(null);
    } catch (e: any) {
      if (mine === seq.current) setError(e?.message || 'Could not load this list.');
    } finally {
      if (mine === seq.current) setLoading(false);
    }
  }

  useEffect(() => { void load(true, 0); }, [key]);

  return {
    items, hasMore, loading, error,
    loadMore: () => load(false, items.length),
    reload: () => load(true, 0),
  };
}

/** `value` once it has stopped changing for `ms` — so typing a search sends
 * one request, not one per key. */
export function useDebounced<T>(value: T, ms = 300): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return settled;
}
