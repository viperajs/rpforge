export type PackKey = 'starter' | 'builder' | 'studio';
export type Catalog = Record<PackKey, { credits: number; amount_cents: number; currency: string; label: string }>;

export function parseCatalog(value: unknown): Catalog {
  const data = value as Catalog;
  for (const key of ['starter', 'builder', 'studio'] as const) {
    const pack = data?.[key];
    if (!pack || !Number.isSafeInteger(pack.amount_cents) || pack.amount_cents <= 0
      || !Number.isSafeInteger(pack.credits) || pack.credits <= 0
      || typeof pack.currency !== 'string' || !/^[A-Za-z]{3}$/.test(pack.currency)) {
      throw new Error('Invalid credit catalog');
    }
  }
  return data;
}
