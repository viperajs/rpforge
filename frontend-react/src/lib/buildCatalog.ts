import type { Catalog } from './catalog';

/** The credit catalog backend/pricing.py set when this bundle was built
 * (buildPricing.ts → vite.config.ts `define`): launch prices if the build ran
 * before LAUNCH_PROMO_ENDS_AT, regular after. Only for text that must exist
 * before any request — the prerendered pages, the Pricing meta description,
 * the JSON-LD offers. What a visitor sees once the page runs and what checkout
 * charges still come from GET /credits/packs. */
export const BUILD_CATALOG: Catalog = __BUILD_CATALOG__;
