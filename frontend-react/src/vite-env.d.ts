/// <reference types="vite/client" />

/** backend/pricing.py's catalog when the bundle was built (vite.config.ts). */
declare const __BUILD_CATALOG__: import('./lib/catalog').Catalog;

/** Whether the first-purchase bonus had slots when the bundle was built (vite.config.ts). */
declare const __BUILD_LAUNCH_BONUS__: boolean;

/** GET /credits/packs when the bundle was built, if the server was live on
 * credits v2 then; else null (buildCreditsV2.ts, vite.config.ts). */
declare const __BUILD_CATALOG_V2__: unknown | null;
