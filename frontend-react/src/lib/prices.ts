import { useCallback, useEffect, useState } from 'react';
import { apiFetch } from './api';
import { BUILD_V2 } from './buildCatalogV2';
import { parsePrices, type Prices } from './creditsV2';

/** GET /credits/prices, read once per page load and shared: whether the
 * server is on credits v2, what the Handling Tuner and Design mode cost, and
 * which actions are charged by real usage (lib/creditsV2.ts). null until it
 * answers and when it can't be read — the page then says nothing new and
 * keeps the prices it has. `reload` asks again (a `price_changed` refusal:
 * the server switched while the page was open). */
let shared: Promise<Prices | null> | null = null;
const listeners = new Set<(p: Prices | null) => void>();

function read(): Promise<Prices | null> {
  shared ??= apiFetch<unknown>('/credits/prices').then(parsePrices).catch(() => null);
  return shared;
}

export function usePrices(): { prices: Prices | null; reload: () => void } {
  const [prices, setPrices] = useState<Prices | null>(null);
  useEffect(() => {
    let live = true;
    const set = (p: Prices | null) => { if (live) setPrices(p); };
    listeners.add(set);
    read().then(set);
    return () => { live = false; listeners.delete(set); };
  }, []);
  const reload = useCallback(() => {
    shared = null;
    read().then((p) => listeners.forEach((set) => set(p)));
  }, []);
  return { prices, reload };
}

/** Whether the site speaks credits v2: the server's own answer once it has
 * one, the build's until then (lib/buildCatalogV2.ts) — so the prerendered
 * HTML and the first paint agree, and a page built before the switch follows
 * the server a moment after it loads. */
export function useV2(): boolean {
  const { prices } = usePrices();
  return prices ? prices.credits_v2 : BUILD_V2;
}
