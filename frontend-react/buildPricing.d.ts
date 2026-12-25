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
/** `convert_credits` only on the converter's two tiers, like the server's. */
export interface BuildTier {
    label: string;
    credits: number;
    recommended: boolean;
    convert_credits?: number;
}
export interface BuildTiers {
    standard: BuildTier;
    plus: BuildTier;
    pro: BuildTier;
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
/** GET /credits/packs' `price_table` block (src/lib/catalog.ts
 *  `PriceTableStatus`): the table the prices are from and when the next one
 *  takes over, null when none is scheduled. */
export interface BuildPriceTable {
    id: string;
    valid_from: string;
    next_change_at: string | null;
}
export type BuildCatalog = Record<string, BuildPack> & {
    promo: {
        active: boolean;
        ends_at: string;
        server_now: string;
    };
    price_table: BuildPriceTable;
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
/** One entry of pricing.py's PRICE_TABLES: its prices and the moment it
 *  takes over (`validFrom`, the Sofia wall time as a UTC instant). */
export interface PriceTableSource {
    id: string;
    validFrom: string;
    packs: Record<string, {
        regular_cents: number;
        launch_cents: number;
    }>;
    /** [from credits a month, cents per credit], in order. */
    rates: [number, number][];
}
export interface PricingSource {
    currency: string;
    /** CREDIT_PACKS: what each pack is, with the first price table's prices. */
    packs: Record<string, {
        credits: number;
        regular_cents: number;
        launch_cents: number;
        label: string;
    }>;
    defaultPromoEnd: string;
    /** SUBSCRIPTION_PLAN: the slider's grid, with the first price table's rates. */
    plan: PlanSource;
    /** PRICE_TABLES, in order: the first is CREDIT_PACKS' and SUBSCRIPTION_PLAN's
     *  own prices, each later one writes its own. */
    tables: PriceTableSource[];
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
/** The UTC instant of a wall time on the Europe/Sofia clock — what Python's
 * `datetime(y, m, d, h, mi, s, tzinfo=SOFIA)` is. Throws for a time that
 * clock never shows (the hour skipped when summer time starts), which
 * pricing.py refuses too. */
export declare function sofiaInstant(y: number, mo: number, d: number, h?: number, mi?: number, s?: number): string;
/** pricing.price_table(now): the table in force — the latest whose validFrom
 * is at or before `now`; before every table, the first. */
export declare function tableAt(tables: PriceTableSource[], now: Date): PriceTableSource;
/** pricing.next_price_table(now): the first table that has not started. */
export declare function nextTable(tables: PriceTableSource[], now: Date): PriceTableSource | null;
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
/** model_tiers.py's TIERS: the label and credit price of every tier on sale,
 * which one is recommended (RECOMMENDED_TIER) and the least a conversion costs
 * on the two it runs on (CONVERT_RESOURCE_CREDITS for a whole resource). */
export declare function parseTiersPy(src: string): BuildTiers;
/** pricing.catalog(now) plus GET /credits/packs' `tiers`, for the parsed
 * sources. `launchEnd` is the LAUNCH_PROMO_ENDS_AT override, when the
 * environment has one. The prices are those of the price table in force at
 * `now` (tableAt). `server` is what the API said about the 2027 prices
 * when it was asked (serverPrices): live, the catalog quotes the server's
 * prices as the only ones — no launch price beside them, as pricing.catalog
 * has it; anything else, pricing.py's list. */
export declare function buildCatalog(source: PricingSource, now: Date, launchEnd: string | undefined, tiers: BuildTiers, server?: ServerPrices | null): BuildCatalog;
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
