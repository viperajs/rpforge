export type PackKey = 'starter' | 'builder' | 'studio';
export const PACK_KEYS = ['starter', 'builder', 'studio'] as const;

export interface CatalogPack {
  credits: number;
  /** What checkout charges right now — the server decides launch vs regular. */
  amount_cents: number;
  regular_cents: number;
  /** null once the launch promo has ended. */
  launch_cents: number | null;
  discount_pct: number | null;
  currency: string;
  label: string;
}

export interface PromoStatus {
  active: boolean;
  ends_at: string;
  server_now: string;
}

export type Catalog = Record<PackKey, CatalogPack> & { promo: PromoStatus };

const isCents = (v: unknown): v is number => Number.isSafeInteger(v) && (v as number) > 0;

export function parseCatalog(value: unknown): Catalog {
  const data = value as Catalog;
  for (const key of PACK_KEYS) {
    const pack = data?.[key];
    if (!pack || !isCents(pack.amount_cents) || !isCents(pack.regular_cents)
      || !isCents(pack.credits)
      || (pack.launch_cents !== null && !isCents(pack.launch_cents))
      || typeof pack.currency !== 'string' || !/^[A-Za-z]{3}$/.test(pack.currency)) {
      throw new Error('Invalid credit catalog');
    }
  }
  const promo = data.promo;
  if (!promo || typeof promo.active !== 'boolean'
    || Number.isNaN(Date.parse(promo.ends_at)) || Number.isNaN(Date.parse(promo.server_now))) {
    throw new Error('Invalid credit catalog');
  }
  return data;
}
