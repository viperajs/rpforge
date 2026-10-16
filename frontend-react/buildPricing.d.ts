/** Same shape as GET /credits/packs (src/lib/catalog.ts `Catalog`). */
export interface BuildPack {
    credits: number;
    amount_cents: number;
    regular_cents: number;
    launch_cents: number | null;
    discount_pct: number | null;
    label: string;
    currency: string;
}
export type BuildCatalog = Record<string, BuildPack> & {
    promo: {
        active: boolean;
        ends_at: string;
        server_now: string;
    };
};
export interface PricingSource {
    currency: string;
    packs: Record<string, {
        credits: number;
        regular_cents: number;
        launch_cents: number;
        label: string;
    }>;
    defaultPromoEnd: string;
}
/** pricing.py's CURRENCY, CREDIT_PACKS and _DEFAULT_PROMO_END. Anything it
 * can't read is an error: a build must never ship prices it guessed. */
export declare function parsePricingPy(src: string): PricingSource;
/** pricing.catalog(now) for the parsed source. `promoEnd` is the
 * LAUNCH_PROMO_ENDS_AT override, when the environment has one. */
export declare function buildCatalog(source: PricingSource, now: Date, promoEnd?: string): BuildCatalog;
/** The catalog from ../backend/pricing.py at `now`. Throws when the file is
 * missing — on Vercel that means the build can't see outside frontend-react
 * ("Include files outside the root directory in the Build Step"). */
export declare function readBuildCatalog(root: string, env: Record<string, string | undefined>, now?: Date): BuildCatalog;
