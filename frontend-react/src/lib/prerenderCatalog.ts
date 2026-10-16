import { createContext } from 'react';
import type { Catalog } from './catalog';

/** The build-time catalog (lib/buildCatalog.ts) while src/prerender.tsx
 * renders a page, so the static HTML of Pricing and Home carries prices. null
 * in the browser: there both pages start empty and read GET /credits/packs,
 * as before. */
export const PrerenderCatalog = createContext<Catalog | null>(null);
