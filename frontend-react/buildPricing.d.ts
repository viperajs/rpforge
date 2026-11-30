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
export type BuildCatalog = Record<string, BuildPack> & {
    promo: {
        active: boolean;
        ends_at: string;
        server_now: string;
    };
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
}
/** pricing.py's CURRENCY, CREDIT_PACKS and _DEFAULT_PROMO_END. Anything it
 * can't read is an error: a build must never ship prices it guessed. */
export declare function parsePricingPy(src: string): PricingSource;
/** pricing.subscription_options(): every plan size, priced by the last bracket
 *  its credits reach (subscription_rate_cents). */
export declare function planOptions(plan: PlanSource): BuildPlan['options'];
/** model_tiers.py's TIERS: the label and credit price of every model. */
export declare function parseTiersPy(src: string): BuildTiers;
/** pricing.catalog(now) plus GET /credits/packs' `tiers`, for the parsed
 * sources. `promoEnd` is the LAUNCH_PROMO_ENDS_AT override, when the
 * environment has one. */
export declare function buildCatalog(source: PricingSource, now: Date, promoEnd: string | undefined, tiers: BuildTiers): BuildCatalog;
/** The catalog from ../backend/pricing.py at `now`. Throws when the file is
 * missing — on Vercel that means the build can't see outside frontend-react
 * ("Include files outside the root directory in the Build Step"). */
export declare function readBuildCatalog(root: string, env: Record<string, string | undefined>, now?: Date): BuildCatalog;
