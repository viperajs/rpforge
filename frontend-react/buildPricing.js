/** The credit catalog as backend/pricing.py (and the tier costs as
 * backend/model_tiers.py) set it, read when the site is
 * built (vite.config.ts) — for the text that has to exist before any request
 * reaches the API: the prerendered Pricing and Home pages, the Pricing meta
 * description and the JSON-LD offers. What the browser shows once the page
 * runs, and what checkout charges, still come from GET /credits/packs.
 *
 * pricing.py stays the one place a price is written: this parses its
 * CREDIT_PACKS, PRICE_TABLES and _DEFAULT_PROMO_END and applies the same rules
 * as pricing.catalog() at build time — the price table in force (the latest
 * whose valid_from, on the Sofia clock, has come), and its launch prices
 * before LAUNCH_PROMO_ENDS_AT, regular after. A build after a deadline or a
 * table's start (or after a price change in pricing.py) is what updates the
 * static text; the build environment's own LAUNCH_PROMO_ENDS_AT, if set,
 * overrides the default exactly as the backend's does. The catalog carries
 * the table's id and when the next one takes over (`price_table`) and never
 * the next table's prices: past that moment the page waits for the API
 * instead of painting this build's prices (src/lib/priceTable.ts).
 *
 * The 2027 prices (pricing.py PRICES_2027*) are the one thing this file does
 * not work out for itself: whether they are on is the server's decision
 * (PRICES_2027_ENABLED, its cost basis, its VAT_RATE, its clock), so the build
 * asks GET /credits/packs (fetchServerCatalog) and quotes the server's own
 * prices only when it says they are live (serverPrices). An API that can't be
 * read leaves the static text on pricing.py's list, and the page still takes
 * its prices from the API once it runs.
 *
 * Pure apart from readBuildCatalog and fetchServerCatalog —
 * tests/buildPricing.test.mjs loads it straight in node. */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
/** pricing.py's CURRENCY, CREDIT_PACKS and _DEFAULT_PROMO_END. Anything it
 * can't read is an error: a build must never ship prices it guessed. */
export function parsePricingPy(src) {
    const currency = /^CURRENCY\s*=\s*"([a-z]{3})"/m.exec(src)?.[1];
    const defaultPromoEnd = /^_DEFAULT_PROMO_END\s*=\s*"([^"]+)"/m.exec(src)?.[1];
    const block = /^CREDIT_PACKS\s*:\s*dict\s*=\s*\{([\s\S]*?)^\}/m.exec(src)?.[1];
    if (!currency || !defaultPromoEnd || !block)
        throw new Error('buildPricing: pricing.py has no CURRENCY, _DEFAULT_PROMO_END or CREDIT_PACKS');
    const packs = {};
    for (const line of block.split('\n')) {
        if (!line.trim())
            continue;
        const m = /^\s*"(\w+)"\s*:\s*\{(.*)\},?\s*$/.exec(line);
        if (!m)
            throw new Error(`buildPricing: unreadable CREDIT_PACKS line: ${line.trim()}`);
        const field = (name) => new RegExp(`"${name}"\\s*:\\s*(\\d+|"[^"]*")`).exec(m[2])?.[1];
        const credits = Number(field('credits'));
        const regular = Number(field('regular_cents'));
        const launch = Number(field('launch_cents'));
        const label = field('label');
        if (![credits, regular, launch].every((n) => Number.isSafeInteger(n) && n > 0) || !label?.startsWith('"')) {
            throw new Error(`buildPricing: pack "${m[1]}" lacks credits, regular_cents, launch_cents or label`);
        }
        packs[m[1]] = { credits, regular_cents: regular, launch_cents: launch, label: label.slice(1, -1) };
    }
    if (!Object.keys(packs).length)
        throw new Error('buildPricing: CREDIT_PACKS is empty');
    if (Number.isNaN(Date.parse(defaultPromoEnd)))
        throw new Error(`buildPricing: _DEFAULT_PROMO_END is not a date: ${defaultPromoEnd}`);
    const prices2027Start = /^_DEFAULT_PRICES_2027_START\s*=\s*"([^"]+)"/m.exec(src)?.[1];
    if (!prices2027Start || Number.isNaN(Date.parse(prices2027Start))) {
        throw new Error('buildPricing: pricing.py has no _DEFAULT_PRICES_2027_START');
    }
    const plan = parsePlan(src);
    return {
        currency, packs, defaultPromoEnd, plan, tables: parsePriceTables(src, packs, plan),
        blackFriday: parseBlackFriday(src, Object.keys(packs)), christmas: parseChristmas(src, Object.keys(packs)),
        prices2027: { startsAt: prices2027Start },
    };
}
/** The UTC instant of a wall time on the Europe/Sofia clock — what Python's
 * `datetime(y, m, d, h, mi, s, tzinfo=SOFIA)` is. Throws for a time that
 * clock never shows (the hour skipped when summer time starts), which
 * pricing.py refuses too. */
export function sofiaInstant(y, mo, d, h = 0, mi = 0, s = 0) {
    const wall = Date.UTC(y, mo - 1, d, h, mi, s);
    const fmt = new Intl.DateTimeFormat('en-US', {
        timeZone: 'Europe/Sofia', hourCycle: 'h23',
        year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric',
    });
    // What the Sofia clock shows at instant `ms`, read as if it were UTC.
    const shown = (ms) => {
        const p = Object.fromEntries(fmt.formatToParts(new Date(ms)).map((x) => [x.type, Number(x.value)]));
        return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
    };
    // Sofia is UTC+3 (summer) or +2: keep the one whose clock reads the wall
    // time — the earlier instant for the hour shown twice in autumn, as Python
    // takes it (fold=0).
    for (const offset of [3, 2]) {
        const ms = wall - offset * 3_600_000;
        if (shown(ms) === wall)
            return new Date(ms).toISOString().replace('.000Z', 'Z');
    }
    throw new Error(`buildPricing: ${y}-${mo}-${d} ${h}:${mi} does not exist on the Sofia clock`);
}
/** pricing.py's PRICE_TABLES. The first entry writes no prices — it is
 * CREDIT_PACKS and SUBSCRIPTION_PLAN["rates"] as they stand — and every later
 * one writes a price for each pack on sale and its own plan rates. Held to
 * what pricing._check_price_tables holds them to; anything unreadable throws. */
function parsePriceTables(src, packs, plan) {
    const raw = /^PRICE_TABLES\s*:\s*tuple\s*=\s*\(\n([\s\S]*?)^\)/m.exec(src)?.[1];
    if (raw === undefined)
        throw new Error('buildPricing: pricing.py has no PRICE_TABLES');
    const block = raw.replace(/#[^\n]*/g, ''); // comments say nothing about a price
    const starts = [...block.matchAll(/"id"\s*:\s*"([^"]*)"/g)];
    if (!starts.length)
        throw new Error('buildPricing: PRICE_TABLES is empty');
    const tables = [];
    starts.forEach((m, i) => {
        const id = m[1];
        const text = block.slice(m.index, starts[i + 1]?.index ?? block.length);
        const at = /"valid_from"\s*:\s*datetime\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)((?:\s*,\s*\d+){0,3})\s*,\s*tzinfo\s*=\s*SOFIA\s*\)/.exec(text);
        if (!id || !at)
            throw new Error(`buildPricing: price table "${id}" has no id or no valid_from on the Sofia clock`);
        const [h = 0, mi = 0, s = 0] = [...at[4].matchAll(/\d+/g)].map((x) => Number(x[0]));
        const validFrom = sofiaInstant(Number(at[1]), Number(at[2]), Number(at[3]), h, mi, s);
        const hasPacks = /"packs"\s*:/.test(text);
        const hasRates = /"subscription_rates"\s*:/.test(text);
        let tablePacks;
        let rates;
        if (i === 0) {
            if (hasPacks || hasRates)
                throw new Error('buildPricing: the first price table writes prices of its own — it is CREDIT_PACKS and SUBSCRIPTION_PLAN');
            tablePacks = Object.fromEntries(Object.entries(packs).map(([key, p]) => [key, { regular_cents: p.regular_cents, launch_cents: p.launch_cents }]));
            rates = plan.rates;
        }
        else {
            const packsText = /"packs"\s*:\s*\{((?:[^{}]|\{[^{}]*\})*)\}/.exec(text)?.[1];
            if (packsText === undefined)
                throw new Error(`buildPricing: price table "${id}" has no packs`);
            tablePacks = {};
            for (const pm of packsText.matchAll(/"(\w+)"\s*:\s*\{([^{}]*)\}/g)) {
                const cents = (name) => Number(new RegExp(`"${name}"\\s*:\\s*(\\d+)\\s*(?:,|$)`).exec(pm[2].trim())?.[1]);
                const regular = cents('regular_cents');
                const launch = cents('launch_cents');
                if (![regular, launch].every((n) => Number.isSafeInteger(n) && n > 0) || launch > regular) {
                    throw new Error(`buildPricing: price table "${id}" lacks a regular_cents or launch_cents for "${pm[1]}"`);
                }
                tablePacks[pm[1]] = { regular_cents: regular, launch_cents: launch };
            }
            const keys = Object.keys(packs);
            if (Object.keys(tablePacks).length !== keys.length || !keys.every((key) => tablePacks[key])) {
                throw new Error(`buildPricing: price table "${id}" does not price exactly the packs on sale`);
            }
            const ratesText = /"subscription_rates"\s*:\s*\(((?:\s*\(\s*\d+\s*,\s*\d+\s*\)\s*,?)+)\s*\)/.exec(text)?.[1];
            rates = [...(ratesText ?? '').matchAll(/\((\d+)\s*,\s*(\d+)\)/g)].map((r) => [Number(r[1]), Number(r[2])]);
            if (!rates.length || rates[0][0] !== plan.min_credits || rates.some(([, c]) => c <= 0)
                || rates.some(([from], n) => n > 0 && from <= rates[n - 1][0])) {
                throw new Error(`buildPricing: price table "${id}" has no subscription_rates from ${plan.min_credits} credits up`);
            }
        }
        if (tables.some((t) => t.id === id))
            throw new Error(`buildPricing: two price tables are called "${id}"`);
        if (tables.length && Date.parse(validFrom) <= Date.parse(tables[tables.length - 1].validFrom)) {
            throw new Error(`buildPricing: price table "${id}" does not start after the one before it`);
        }
        tables.push({ id, validFrom, packs: tablePacks, rates });
    });
    return tables;
}
/** pricing.price_table(now): the table in force — the latest whose validFrom
 * is at or before `now`; before every table, the first. */
export function tableAt(tables, now) {
    let current = tables[0];
    for (const table of tables)
        if (Date.parse(table.validFrom) <= now.getTime())
            current = table;
    return current;
}
/** pricing.next_price_table(now): the first table that has not started. */
export function nextTable(tables, now) {
    return tables.find((table) => Date.parse(table.validFrom) > now.getTime()) ?? null;
}
/** pricing._promo_end: a pack promo ends at its own end or when the price
 * table it opened under is replaced, whichever comes first. */
function promoEnd(tables, startsAt, endsAt) {
    const start = Date.parse(startsAt);
    const end = Date.parse(endsAt);
    const cut = tables.map((t) => Date.parse(t.validFrom)).find((at) => at > start && at < end);
    return isoUtc(cut === undefined ? endsAt : new Date(cut).toISOString());
}
const PRICES_2027_STATUSES = ['off', 'scheduled', 'live'];
const isAmount = (v) => Number.isSafeInteger(v) && v > 0;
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
export function serverPrices(data, source) {
    const block = data?.prices_2027;
    if (block === undefined)
        return null;
    if (!block || !PRICES_2027_STATUSES.includes(block.status) || block.active !== (block.status === 'live')
        || typeof block.rises !== 'boolean' || typeof block.starts_at !== 'string' || Number.isNaN(Date.parse(block.starts_at))) {
        throw new Error('buildPricing: the API\'s prices_2027 block is unreadable');
    }
    const prices_2027 = {
        status: block.status, active: block.active, starts_at: isoUtc(block.starts_at), rises: block.rises,
    };
    if (!block.active)
        return { prices_2027, packs: {}, options: [] };
    const catalog = data;
    const packs = {};
    for (const [key, p] of Object.entries(source.packs)) {
        const pack = catalog[key];
        if (!pack || pack.credits !== p.credits || !isAmount(pack.amount_cents) || pack.regular_cents !== pack.amount_cents
            || pack.launch_cents !== null || pack.bonus_credits !== 0 || pack.currency !== source.currency
            || pack.amount_cents < p.regular_cents) {
            throw new Error(`buildPricing: the API's live 2027 price for "${key}" does not fit pricing.py`);
        }
        packs[key] = pack.amount_cents;
    }
    const today = planOptions(source.plan);
    const sent = catalog.subscription?.options;
    if (!Array.isArray(sent) || sent.length !== today.length) {
        throw new Error('buildPricing: the API\'s live 2027 plan does not fit pricing.py\'s grid');
    }
    const options = sent.map((o, i) => {
        if (!o || o.credits !== today[i].credits || !isAmount(o.cents_per_credit)
            || o.amount_cents !== o.credits * o.cents_per_credit || o.amount_cents < today[i].amount_cents) {
            throw new Error(`buildPricing: the API's live 2027 price for ${today[i].credits} credits a month does not fit pricing.py`);
        }
        return { credits: o.credits, amount_cents: o.amount_cents, cents_per_credit: o.cents_per_credit };
    });
    return { prices_2027, packs, options };
}
/** pricing.py's _DEFAULT_CHRISTMAS_START / _END and CHRISTMAS_BONUS. */
function parseChristmas(src, packKeys) {
    const startsAt = /^_DEFAULT_CHRISTMAS_START\s*=\s*"([^"]+)"/m.exec(src)?.[1];
    const endsAt = /^_DEFAULT_CHRISTMAS_END\s*=\s*"([^"]+)"/m.exec(src)?.[1];
    const bonusLine = /^CHRISTMAS_BONUS\s*:\s*dict\s*=\s*\{([^}]*)\}/m.exec(src)?.[1];
    if (!startsAt || !endsAt || bonusLine === undefined)
        throw new Error('buildPricing: pricing.py has no Christmas window or bonus');
    for (const raw of [startsAt, endsAt]) {
        if (Number.isNaN(Date.parse(raw)))
            throw new Error(`buildPricing: not a date: ${raw}`);
    }
    if (Date.parse(startsAt) >= Date.parse(endsAt))
        throw new Error('buildPricing: the Christmas window ends before it starts');
    const bonus = {};
    for (const m of bonusLine.matchAll(/"(\w+)"\s*:\s*(\d+)/g))
        bonus[m[1]] = Number(m[2]);
    for (const key of packKeys) {
        if (!Number.isSafeInteger(bonus[key]))
            throw new Error(`buildPricing: CHRISTMAS_BONUS has no "${key}"`);
    }
    return { startsAt, endsAt, bonus };
}
/** pricing.py's _DEFAULT_BLACK_FRIDAY_START / _END and BLACK_FRIDAY_BONUS. */
function parseBlackFriday(src, packKeys) {
    const startsAt = /^_DEFAULT_BLACK_FRIDAY_START\s*=\s*"([^"]+)"/m.exec(src)?.[1];
    const endsAt = /^_DEFAULT_BLACK_FRIDAY_END\s*=\s*"([^"]+)"/m.exec(src)?.[1];
    const bonusLine = /^BLACK_FRIDAY_BONUS\s*:\s*dict\s*=\s*\{([^}]*)\}/m.exec(src)?.[1];
    const rolloverPct = Number(/^BLACK_FRIDAY_ROLLOVER_PCT\s*=\s*(\d+)/m.exec(src)?.[1]);
    if (!startsAt || !endsAt || bonusLine === undefined)
        throw new Error('buildPricing: pricing.py has no Black Friday window or bonus');
    if (!Number.isSafeInteger(rolloverPct) || rolloverPct <= 0)
        throw new Error('buildPricing: pricing.py has no BLACK_FRIDAY_ROLLOVER_PCT');
    for (const raw of [startsAt, endsAt]) {
        if (Number.isNaN(Date.parse(raw)))
            throw new Error(`buildPricing: not a date: ${raw}`);
    }
    if (Date.parse(startsAt) >= Date.parse(endsAt))
        throw new Error('buildPricing: the Black Friday window ends before it starts');
    const bonus = {};
    for (const m of bonusLine.matchAll(/"(\w+)"\s*:\s*(\d+)/g))
        bonus[m[1]] = Number(m[2]);
    for (const key of packKeys) {
        if (!Number.isSafeInteger(bonus[key]))
            throw new Error(`buildPricing: BLACK_FRIDAY_BONUS has no "${key}"`);
    }
    return { startsAt, endsAt, bonus, rolloverPct };
}
/** pricing.py's SUBSCRIPTION_PLAN: the slider's grid and the rate brackets. */
function parsePlan(src) {
    const block = /^SUBSCRIPTION_PLAN\s*:\s*dict\s*=\s*\{([\s\S]*?)^\}/m.exec(src)?.[1];
    if (!block)
        throw new Error('buildPricing: pricing.py has no SUBSCRIPTION_PLAN');
    const int = (name) => {
        const v = Number(new RegExp(`"${name}"\\s*:\\s*(\\d+)`).exec(block)?.[1]);
        if (!Number.isSafeInteger(v) || v <= 0)
            throw new Error(`buildPricing: SUBSCRIPTION_PLAN lacks ${name}`);
        return v;
    };
    const ratesText = /"rates"\s*:\s*\(([^\n]*)\)\s*,?\s*$/m.exec(block)?.[1] ?? '';
    const rates = [...ratesText.matchAll(/\((\d+)\s*,\s*(\d+)\)/g)].map((m) => [Number(m[1]), Number(m[2])]);
    if (!rates.length)
        throw new Error('buildPricing: SUBSCRIPTION_PLAN has no rates');
    return { min_credits: int('min_credits'), max_credits: int('max_credits'), step: int('step'),
        carry_over_pct: int('carry_over_pct'), rates };
}
/** pricing.subscription_options(): every plan size, priced by the last bracket
 *  its credits reach (subscription_rate_cents). */
export function planOptions(plan) {
    const out = [];
    for (let c = plan.min_credits; c <= plan.max_credits; c += plan.step) {
        let rate = 0;
        for (const [from, cents] of plan.rates)
            if (c >= from)
                rate = cents;
        out.push({ credits: c, amount_cents: c * rate, cents_per_credit: rate });
    }
    return out;
}
/** model_tiers.py's TIERS: the label and credit price of every tier on sale,
 * which one is recommended (RECOMMENDED_TIER) and the least a conversion costs
 * on the two it runs on (CONVERT_RESOURCE_CREDITS for a whole resource). */
export function parseTiersPy(src) {
    const recommended = /^RECOMMENDED_TIER\s*=\s*"(\w+)"/m.exec(src)?.[1];
    const resource = Number(/^CONVERT_RESOURCE_CREDITS\s*=\s*(\d+)/m.exec(src)?.[1]);
    if (!recommended || !Number.isSafeInteger(resource) || resource <= 0) {
        throw new Error('buildPricing: model_tiers.py lacks RECOMMENDED_TIER or CONVERT_RESOURCE_CREDITS');
    }
    const tier = (key) => {
        const line = new RegExp(`^\\s*"${key}"\\s*:\\s*\\{([^\\n]*)\\}`, 'm').exec(src)?.[1] ?? '';
        const credits = Number(/"credits"\s*:\s*(\d+)/.exec(line)?.[1]);
        const label = /"label"\s*:\s*"([^"]+)"/.exec(line)?.[1];
        if (!Number.isSafeInteger(credits) || credits <= 0 || !label)
            throw new Error(`buildPricing: model_tiers.py TIERS lacks ${key}`);
        return { label, credits, recommended: key === recommended };
    };
    const standard = tier('standard');
    return { standard: { ...standard, convert_credits: standard.credits }, plus: { ...tier('plus'), convert_credits: resource },
        pro: tier('pro') };
}
/** "2026-10-02T12:00:00Z" — the backend's isoformat() with +00:00 as Z. A
 * naive value is UTC, as pricing._parse_iso takes it. */
function isoUtc(value) {
    const v = value.trim();
    const ms = Date.parse(/(?:[zZ]|[+-]\d\d:?\d\d)$/.test(v) ? v : `${v}Z`);
    if (Number.isNaN(ms))
        throw new Error(`buildPricing: not a date: ${value}`);
    return new Date(ms).toISOString().replace('.000Z', 'Z');
}
/** Python's round(): halves go to the even neighbour (pricing.discount_pct). */
function pyRound(x) {
    const r = Math.round(x);
    return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}
/** pricing.catalog(now) plus GET /credits/packs' `tiers`, for the parsed
 * sources. `launchEnd` is the LAUNCH_PROMO_ENDS_AT override, when the
 * environment has one. The prices are those of the price table in force at
 * `now` (tableAt). `server` is what the API said about the 2027 prices
 * when it was asked (serverPrices): live, the catalog quotes the server's
 * prices as the only ones — no launch price beside them, as pricing.catalog
 * has it; anything else, pricing.py's list. */
export function buildCatalog(source, now, launchEnd, tiers, server = null) {
    const endsAt = isoUtc(launchEnd || source.defaultPromoEnd);
    const live = server?.prices_2027.active === true;
    const active = !live && now.getTime() < Date.parse(endsAt);
    const table = tableAt(source.tables, now);
    const next = nextTable(source.tables, now);
    const out = {};
    for (const [key, p] of Object.entries(source.packs)) {
        const price = table.packs[key];
        const regular = live ? server.packs[key] : price.regular_cents;
        out[key] = {
            credits: p.credits,
            bonus_credits: 0,
            total_credits: p.credits,
            promo: null,
            amount_cents: active ? price.launch_cents : regular,
            regular_cents: regular,
            launch_cents: active ? price.launch_cents : null,
            discount_pct: active ? pyRound(((price.regular_cents - price.launch_cents) * 100) / price.regular_cents) : null,
            label: p.label,
            currency: source.currency,
        };
    }
    out.subscription = {
        min_credits: source.plan.min_credits,
        max_credits: source.plan.max_credits,
        step: source.plan.step,
        carry_over_pct: source.plan.carry_over_pct,
        currency: source.currency,
        options: live ? server.options : planOptions({ ...source.plan, rates: table.rates }),
    };
    out.tiers = tiers;
    out.promo = { active, ends_at: endsAt, server_now: now.toISOString() };
    out.price_table = { id: table.id, valid_from: table.validFrom, next_change_at: next?.validFrom ?? null };
    out.prices_2027 = server?.prices_2027
        ?? { status: 'off', active: false, starts_at: isoUtc(source.prices2027.startsAt), rises: false };
    out.black_friday = {
        status: 'off', active: false,
        starts_at: isoUtc(source.blackFriday.startsAt),
        ends_at: promoEnd(source.tables, source.blackFriday.startsAt, source.blackFriday.endsAt),
        bonus: { ...source.blackFriday.bonus },
        rollover_months: 0, rollover_pct: source.blackFriday.rolloverPct, usual_rollover_pct: source.plan.carry_over_pct,
    };
    out.christmas = {
        status: 'off', active: false,
        starts_at: isoUtc(source.christmas.startsAt),
        ends_at: promoEnd(source.tables, source.christmas.startsAt, source.christmas.endsAt),
        bonus: { ...source.christmas.bonus },
    };
    return out;
}
/** GET /credits/packs from the API the bundle will call, for the build's one
 * question — are the 2027 prices live? Never fails the build: an API that
 * can't be reached or answers an error is null, and the static text stays on
 * pricing.py's list (the page itself reads the API once it runs). A sleeping
 * server gets a second try. */
export async function fetchServerCatalog(apiUrl, fetchImpl = fetch, timeoutMs = 45_000, attempts = 2) {
    const url = `${apiUrl.replace(/\/+$/, '')}/credits/packs`;
    let why = '';
    for (let i = 0; i < attempts; i += 1) {
        try {
            const res = await fetchImpl(url, { signal: AbortSignal.timeout(timeoutMs) });
            if (!res.ok)
                throw new Error(`HTTP ${res.status}`);
            return await res.json();
        }
        catch (err) {
            why = err.message;
        }
    }
    console.warn(`[prices-2027] ${url}: ${why} — the static pages quote pricing.py's prices; if the 2027 prices are live, build again`);
    return null;
}
/** The catalog from ../backend/pricing.py at `now`. Throws when the file is
 * missing — on Vercel that means the build can't see outside frontend-react
 * ("Include files outside the root directory in the Build Step").
 * `serverCatalog` is fetchServerCatalog's answer on a build (null otherwise):
 * an answer that does not fit pricing.py is reported and left out. */
export function readBuildCatalog(root, env, now = new Date(), serverCatalog = null) {
    const read = (name) => {
        const file = resolve(root, `../backend/${name}`);
        try {
            return readFileSync(file, 'utf8');
        }
        catch {
            throw new Error(`buildPricing: cannot read ${file} — the prerendered prices come from it`);
        }
    };
    const source = parsePricingPy(read('pricing.py'));
    let server = null;
    if (serverCatalog != null) {
        try {
            server = serverPrices(serverCatalog, source);
        }
        catch (err) {
            console.warn(`[prices-2027] ${err.message} — the static pages quote pricing.py's prices`);
        }
        if (server?.prices_2027.active)
            console.log('[prices-2027] the API says the 2027 prices are live: the static pages quote them');
        else if (server?.prices_2027.status === 'scheduled')
            console.log(`[prices-2027] the API has the 2027 prices scheduled for ${server.prices_2027.starts_at}: build again after that`);
    }
    return buildCatalog(source, now, env.LAUNCH_PROMO_ENDS_AT, parseTiersPy(read('model_tiers.py')), server);
}
