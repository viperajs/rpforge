/** Same shape as GET /credits/packs (src/lib/catalog.ts `Catalog`). */
export interface BuildPlan {
    min_credits: number;
    max_credits: number;
    step: number;
    carry_over_pct: number;
    currency: string;
    options: {
        credits: number;
        amount_cents: number;
        cents_per_credit: number;
    }[];
}
export interface BuildTiers {
    standard: {
        label: string;
        credits: number;
    };
    advanced: {
        label: string;
        credits: number;
    };
    pro: {
        label: string;
        credits: number;
    };
}
export interface BuildPack {
    credits: number;
    bonus_credits: number;
    total_credits: number;
    promo: string | null;
    amount_cents: number;
    regular_cents: number;
    launch_cents: number | null;
    discount_pct: number | null;
    label: string;
    currency: string;
}
/** GET /credits/packs' `prices_2027` block (src/lib/catalog.ts
 *  `Prices2027Status`): what the API said when the site was built, or `off`
 *  with pricing.py's start date when it wasn't asked or didn't answer. */
export interface BuildPrices2027 {
    status: 'off' | 'scheduled' | 'live';
    active: boolean;
    starts_at: string;
    rises: boolean;
}
/** The API's answer about the 2027 prices at build time, checked against
 *  pricing.py (serverPrices): its block and, when live, what it charges. */
export interface ServerPrices {
    prices_2027: BuildPrices2027;
    /** amount_cents per pack — only when live. */
    packs: Record<string, number>;
    /** Every plan size as the server prices it — only when live. */
    options: BuildPlan['options'];
}
export type BuildCatalog = Record<string, BuildPack> & {
    promo: {
        active: boolean;
        ends_at: string;
        server_now: string;
    };
    prices_2027: BuildPrices2027;
    /** Never live at build time: only the server knows whether
     *  BLACK_FRIDAY_ENABLED is set, so the prerendered page quotes no bonus and
     *  GET /credits/packs switches it on in the browser (settleCatalog). */
    black_friday: {
        status: 'off';
        active: false;
        starts_at: string;
        ends_at: string;
        bonus: Record<string, number>;
        rollover_months: 0;
        rollover_pct: number;
        usual_rollover_pct: number;
    };
    /** Never live at build time either, like black_friday (CHRISTMAS_ENABLED). */
    christmas: {
        status: 'off';
        active: false;
        starts_at: string;
        ends_at: string;
        bonus: Record<string, number>;
    };
    subscription: BuildPlan;
    tiers: BuildTiers;
};
export interface PlanSource {
    min_credits: number;
    max_credits: number;
    step: number;
    carry_over_pct: number;
    /** [from credits a month, cents per credit], in order. */
    rates: [number, number][];
}
export interface PricingSource {
    currency: string;
    packs: Record<string, {
        credits: number;
        regular_cents: number;
        launch_cents: number;
        label: string;
    }>;
    defaultPromoEnd: string;
    plan: PlanSource;
    /** pricing.py's Black Friday window (_DEFAULT_BLACK_FRIDAY_START / _END) and
     *  BLACK_FRIDAY_BONUS, for the catalog's black_friday block. */
    blackFriday: {
        startsAt: string;
        endsAt: string;
        bonus: Record<string, number>;
        rolloverPct: number;
    };
    /** pricing.py's Christmas window (_DEFAULT_CHRISTMAS_START / _END) and
     *  CHRISTMAS_BONUS, for the catalog's christmas block and the decor's dates. */
    christmas: {
        startsAt: string;
        endsAt: string;
        bonus: Record<string, number>;
    };
    /** pricing.py's _DEFAULT_PRICES_2027_START: when the 2027 prices start if
     *  the server has them on. */
    prices2027: {
        startsAt: string;
    };
}
/** pricing.py's CURRENCY, CREDIT_PACKS and _DEFAULT_PROMO_END. Anything it
 * can't read is an error: a build must never ship prices it guessed. */
export declare function parsePricingPy(src: string): PricingSource;
/** What GET /credits/packs (`data`) says about the 2027 prices, for the build:
 * its `prices_2027` block and — only when it says they are live — the price
 * of each pack and plan size. null for an API from before the block.
 *
 * A live answer is held to pricing.py before the build quotes it, and
 * anything else throws (readBuildCatalog then keeps pricing.py's list): the
 * same packs with the same credits, one price per pack (no launch price, no
 * bonus), the plan's own grid with each size at credits × its rate, and no
 * price below pricing.py's — the 2027 prices never lower one, so a lower
 * number is another server's or a mistake. */
export declare function serverPrices(data: unknown, source: PricingSource): ServerPrices | null;
/** pricing.subscription_options(): every plan size, priced by the last bracket
 *  its credits reach (subscription_rate_cents). */
export declare function planOptions(plan: PlanSource): BuildPlan['options'];
/** model_tiers.py's TIERS: the label and credit price of every model. */
export declare function parseTiersPy(src: string): BuildTiers;
/** pricing.catalog(now) plus GET /credits/packs' `tiers`, for the parsed
 * sources. `promoEnd` is the LAUNCH_PROMO_ENDS_AT override, when the
 * environment has one. `server` is what the API said about the 2027 prices
 * when it was asked (serverPrices): live, the catalog quotes the server's
 * prices as the only ones — no launch price beside them, as pricing.catalog
 * has it; anything else, pricing.py's list. */
export declare function buildCatalog(source: PricingSource, now: Date, promoEnd: string | undefined, tiers: BuildTiers, server?: ServerPrices | null): BuildCatalog;
/** GET /credits/packs from the API the bundle will call, for the build's one
 * question — are the 2027 prices live? Never fails the build: an API that
 * can't be reached or answers an error is null, and the static text stays on
 * pricing.py's list (the page itself reads the API once it runs). A sleeping
 * server gets a second try. */
export declare function fetchServerCatalog(apiUrl: string, fetchImpl?: typeof fetch, timeoutMs?: number, attempts?: number): Promise<unknown>;
/** The catalog from ../backend/pricing.py at `now`. Throws when the file is
 * missing — on Vercel that means the build can't see outside frontend-react
 * ("Include files outside the root directory in the Build Step").
 * `serverCatalog` is fetchServerCatalog's answer on a build (null otherwise):
 * an answer that does not fit pricing.py is reported and left out. */
export declare function readBuildCatalog(root: string, env: Record<string, string | undefined>, now?: Date, serverCatalog?: unknown): BuildCatalog;
