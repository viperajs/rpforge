/// <reference types="vite/client" />

/** backend/pricing.py's catalog when the bundle was built (vite.config.ts). */
declare const __BUILD_CATALOG__: import('./lib/catalog').Catalog;

/** Whether the first-purchase bonus had slots when the bundle was built (vite.config.ts). */
declare const __BUILD_LAUNCH_BONUS__: boolean;
