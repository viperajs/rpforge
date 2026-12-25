"""Size-based quotes and per-generation margin (2026-12-07).

A flow that takes the user's own files — Convert, Fix my script, a build sent
with screenshots — is priced before it runs from what it is expected to cost:
the request counted exactly by Anthropic's count_tokens endpoint
(ai_generator.count_request_tokens), the output estimated from it, both at
the model's prices in model_tiers.PRICING. The numbers the formula reads are
all in pricing.py (CREDIT_FLOOR_EUR, QUOTE_TARGET_MARGIN, OUTPUT_RATIO, …),
the least a run costs in model_tiers.py; this module is the arithmetic.

It also holds what a generation's row records about its money (margin) and
the two admin tables read from those rows (margin_table, ratio_suggestions).

Pure: no I/O, no model calls, no database.
"""
from __future__ import annotations

from math import ceil
from statistics import median
from typing import Iterable, NamedTuple, Optional

import pricing
from model_tiers import (
    CONVERT_CODE_EXTENSIONS, FIX_TIERS, PRICING, convert_min_credits, fix_credits, fix_max_tokens, resolve_tier,
    tier_credits, tier_for_model, tier_label, tier_max_tokens, tier_model, usage_cost_usd,
)

# The lines the user is shown ("142 files · 2,380 lines · 12 credits"): Lua,
# JavaScript and HTML. Only for display — the price is made of tokens.
SHOWN_LINE_EXTENSIONS = (".lua", ".js", ".html", ".htm")

# Bytes a token when the count_tokens endpoint cannot be reached (no key, an
# outage): the cautious end for code, so a fallback quote errs upward. Such a
# quote says `exact: False`.
FALLBACK_BYTES_PER_TOKEN = 3.0


def shown_lines(files: "Iterable[dict]") -> int:
    """Lines of Lua, JavaScript and HTML in `files` ([{name, content}])."""
    total = 0
    for f in files:
        if (f.get("name") or "").lower().endswith(SHOWN_LINE_EXTENSIONS):
            # Blank lines at a file's end are not counted: a file reads the
            # same whether it was pasted last or before another.
            total += len((f.get("content") or "").rstrip().splitlines())
    return total


def fallback_tokens(text_bytes: int) -> int:
    return ceil(max(0, text_bytes) / FALLBACK_BYTES_PER_TOKEN)


class Quote(NamedTuple):
    flow: str               # convert | fix | screenshot
    tier: str
    model: str
    input_tokens: int       # the whole request: system prompt + the user's content (see steps_input)
    content_tokens: int     # the user's content alone (what OUTPUT_RATIO multiplies)
    output_tokens: int      # estimated output, the correction pass included
    est_cost_eur: float
    credits: int
    min_credits: int
    cap_eur: float          # the run's budget
    files: int
    lines: int
    exact: bool = True      # False: count_tokens was not reachable, tokens estimated from bytes

    @property
    def over_min(self) -> bool:
        return self.credits > self.min_credits

    def public(self) -> dict:
        """What the user is shown: files, lines and credits. Never a cost."""
        return {"flow": self.flow, "tier": self.tier, "files": self.files, "lines": self.lines,
                "credits": self.credits, "min_credits": self.min_credits, "needs_confirm": self.over_min,
                "exact": self.exact}

    def record(self) -> dict:
        """What the generation's row keeps of the estimate (main._save_generation)."""
        return {"flow": self.flow, "input_tokens": self.input_tokens, "content_tokens": self.content_tokens,
                "output_tokens": self.output_tokens, "cost_eur": self.est_cost_eur, "cap_eur": self.cap_eur}


def summary(quote: Quote) -> str:
    """"142 files · 2,380 lines · 12 credits" — the line a quote is shown as
    (lib/quote.ts quoteLine writes the same in the page). A screenshot build
    has no lines of the user's to count."""
    def count(n: int, word: str) -> str:
        return f"{n:,} {word}{'' if n == 1 else 's'}"
    if quote.flow == "screenshot":
        return f"{count(quote.files, 'screenshot')} · {count(quote.credits, 'credit')}"
    return f"{count(quote.files, 'file')} · {count(quote.lines, 'line')} · {count(quote.credits, 'credit')}"


def min_credits(flow: str, tier: Optional[str], code_bytes: int = 0) -> int:
    """What a run of `flow` on `tier` costs at least — today's price: the
    tier's for a screenshot build, a conversion's by its kind
    (model_tiers.convert_min_credits), its size bracket's for a fix
    (ValueError as model_tiers.fix_credits: no fixes on the tier, or code
    over the limit)."""
    if flow == "fix":
        return fix_credits(tier, code_bytes)
    return convert_min_credits(tier) if flow == "convert" else tier_credits(tier)


def output_limit(flow: str, tier: Optional[str]) -> Optional[int]:
    """The most one run of `flow` can write on `tier` — its output budget,
    which the correction shares — or None where a run goes on past one call
    (a conversion is continued, or written file by file)."""
    if flow == "fix":
        return fix_max_tokens(tier)
    if flow == "screenshot":
        return tier_max_tokens(tier)
    return None


def first_pass_output(flow: str, content_tokens: int) -> int:
    """What the first pass is expected to write: the user's content × the
    flow's OUTPUT_RATIO."""
    return ceil(max(0, content_tokens) * pricing.OUTPUT_RATIO[flow])


def estimate_output(flow: str, tier: Optional[str], content_tokens: int,
                    run_output: Optional[int] = None) -> int:
    """Estimated output tokens of one run, the correction pass included: the
    first pass (first_pass_output) plus QUOTE_CORRECTION_SHARE of it — or
    `run_output`, the caller's own estimate of the whole run (a screenshot
    build: build_size's, whose share of code in the output was measured with
    the reasoning and a correction in it). Never more than the run's output
    budget."""
    if run_output is None:
        run_output = ceil(first_pass_output(flow, content_tokens) * (1 + pricing.QUOTE_CORRECTION_SHARE))
    limit = output_limit(flow, tier)
    return max(0, int(run_output)) if limit is None else min(max(0, int(run_output)), limit)


def steps_input(model: str, system_tokens: int, content_tokens: int, first_pass: int, steps: int) -> int:
    """Input tokens a resource converted file by file is billed like
    (ai_generator.stream_convert_in_parts), in tokens at the model's plain
    input price: every step sends the system prompt and the whole source —
    written to the prompt cache by the first step and read from it by the
    others, at the cache prices model_tiers.PRICING lists — and the files
    converted so far, about half of the output on average. One call
    (`steps` 1) is the request as it is."""
    request = max(0, system_tokens) + max(0, content_tokens)
    if steps <= 1:
        return request
    price = PRICING[model]
    cached = request * (price["cache_write"] + (steps - 1) * price["cache_read"]) / price["input"]
    return ceil(cached + (steps - 1) * max(0, first_pass) / 2)


def cost_eur(model: str, input_tokens: int, output_tokens: int, usd_to_eur: float) -> float:
    """Those tokens at the model's list prices (model_tiers.PRICING), in EUR."""
    usd = usage_cost_usd(model, {"input_tokens": max(0, input_tokens), "output_tokens": max(0, output_tokens)})
    return round(usd * usd_to_eur, 6)


def make(flow: str, tier: Optional[str], system_tokens: int, content_tokens: int, usd_to_eur: float, *,
         files: int = 0, lines: int = 0, code_bytes: int = 0, run_output: Optional[int] = None,
         steps: int = 1, written_share: float = 1.0, exact: bool = True) -> Quote:
    """The quote of one run. `system_tokens` and `content_tokens`: the system
    prompt and the user's content as count_tokens counted them.
    `code_bytes`: a fix's code, for its minimum. `run_output`: the caller's
    own estimate of everything the run writes (a screenshot build). `steps`:
    the calls of a resource converted file by file. `written_share`: the
    share of the content the model writes back — all of it, except in a
    conversion file by file, where SQL, HTML, CSS and JSON are read but come
    back as they were sent; the output ratio applies to that part only, and
    it is what the quote records as its content (the ratio's base)."""
    if flow not in pricing.SIZE_QUOTE_FLOWS:
        raise ValueError(f"no size quote for {flow!r}")
    key = (tier or "").strip().lower()
    key = key if flow == "fix" and key in FIX_TIERS else resolve_tier(tier)
    model = tier_model(key)
    written = ceil(max(0, content_tokens) * min(1.0, max(0.0, written_share)))
    output = estimate_output(flow, key, written, run_output)
    first = first_pass_output(flow, written) if flow in pricing.OUTPUT_RATIO else output
    input_tokens = steps_input(model, system_tokens, content_tokens, first, steps)
    est = cost_eur(model, input_tokens, output, usd_to_eur)
    least = min_credits(flow, key, code_bytes)
    credits = pricing.quote_credits(est, least)
    return Quote(flow, key, model, input_tokens, written, output, est, credits, least,
                 pricing.quote_cap_eur(est, credits, least), files, lines, exact)


# ── Convert in parts ─────────────────────────────────────────────────────────

ROOT_PART = "root files"


def part_groups(files: "list[dict]") -> "list[tuple[str, list[dict]]]":
    """A resource's files as the parts it can be converted in: one per
    top-level folder (client/, server/, shared/, html/ …) and one for the
    files beside them (fxmanifest.lua, config.lua). In the order the folders
    first appear, the root's files first. A folder with no Lua or JavaScript
    in it (SQL to import, a page's HTML and CSS, JSON) is nothing to convert
    on its own: its files go with the root's. A resource with no folders is
    one part, which is no offer (parts_offered)."""
    def top(f):
        name = (f.get("name") or "").replace("\\", "/").lstrip("/")
        return name.split("/", 1)[0] + "/" if "/" in name else ROOT_PART
    code = {top(f) for f in files if (f.get("name") or "").lower().endswith(CONVERT_CODE_EXTENSIONS)}
    groups: "dict[str, list[dict]]" = {}
    for f in files:
        groups.setdefault(top(f) if top(f) in code else ROOT_PART, []).append(f)
    ordered = sorted(groups.items(), key=lambda item: item[0] != ROOT_PART)
    return ordered


def parts_offered(quote: Quote, groups: "list") -> bool:
    """Whether "convert in parts" is offered next to the quote: it is over
    QUOTE_PARTS_OVER_CREDITS and the resource has more than one part."""
    return quote.flow == "convert" and quote.credits > pricing.QUOTE_PARTS_OVER_CREDITS and len(groups) > 1


# ── What a generation brought in and what it cost ────────────────────────────

class Paid(NamedTuple):
    """What a customer paid for the credits of one source: the money that
    reached the account after fees (EUR cents) and the credits it bought,
    bonuses included."""
    net_cents: float
    credits: int

    @property
    def per_credit(self) -> Optional[float]:
        if self.credits <= 0 or self.net_cents <= 0:
            return None
        return self.net_cents / 100 / self.credits


SOURCE_PACK, SOURCE_PLAN, SOURCE_FLOOR, SOURCE_MIXED = "pack", "subscription", "floor", "mixed"


def net_per_credit(parts: Optional[dict], pack: Optional[Paid] = None, plan: Optional[Paid] = None,
                   floor: Optional[float] = None) -> "tuple[float, str]":
    """(EUR one credit of this hold brought in, where the figure is from).
    `parts`: the credits the hold took from each bucket — `paid` (pack
    credits), `fresh` and `carry` (the monthly plan's), `trial`. A pack credit
    is worth what the buyer's packs netted per credit, a plan credit what
    their plan's month did; a credit nobody is known to have paid for — a
    trial's, the signup credit of an account that never bought, an admin's
    grant, a hold with no record — counts at CREDIT_FLOOR_EUR, the lowest a
    credit nets. A hold across buckets is their weighted average ("mixed")."""
    floor = pricing.CREDIT_FLOOR_EUR if floor is None else floor
    parts = {k: int(v or 0) for k, v in (parts or {}).items()}
    rates = {
        "paid": (pack.per_credit if pack else None, SOURCE_PACK),
        "fresh": (plan.per_credit if plan else None, SOURCE_PLAN),
        "carry": (plan.per_credit if plan else None, SOURCE_PLAN),
        "trial": (None, SOURCE_FLOOR),
    }
    total = sum(n for k, n in parts.items() if k in rates and n > 0)
    if total <= 0:
        return round(floor, 6), SOURCE_FLOOR
    money, sources = 0.0, set()
    for bucket, (rate, source) in rates.items():
        n = parts.get(bucket, 0)
        if n <= 0:
            continue
        if rate is None:
            rate, source = floor, SOURCE_FLOOR
        money += n * rate
        sources.add(source)
    return round(money / total, 6), sources.pop() if len(sources) == 1 else SOURCE_MIXED


class Margin(NamedTuple):
    revenue_eur: float
    margin_eur: float
    margin_pct: Optional[float]   # None when nothing was charged


def margin(credits_charged: int, per_credit_eur: float, actual_cost_eur: float) -> Margin:
    """A generation's money: what its charged credits brought in, minus what
    its model calls cost. A failed run is charged nothing, so its revenue is 0
    and its margin is the whole cost, negative — the loss a failure really is."""
    revenue = round(max(0, credits_charged or 0) * per_credit_eur, 6)
    cost = max(0.0, actual_cost_eur or 0.0)
    left = round(revenue - cost, 6)
    return Margin(revenue, left, round(left / revenue * 100, 2) if revenue > 0 else None)


# ── Admin: margin per flow × tier, estimate accuracy, calibration ────────────

class Run(NamedTuple):
    """One generation row, reduced to what the tables read."""
    id: int
    flow: str
    tier: Optional[str]
    failed: bool
    credits_charged: int
    revenue_eur: float
    actual_cost_eur: float
    margin_eur: float
    margin_pct: Optional[float]
    est_cost_eur: Optional[float] = None
    content_tokens: Optional[int] = None     # the estimate's user-content tokens
    output_tokens: Optional[int] = None      # what the run was really billed
    created_at: object = None


def _p90(values: "list[float]") -> Optional[float]:
    """Nearest rank: the smallest value with at least 90% of them at or below it."""
    ordered = sorted(values)
    if not ordered:
        return None
    return ordered[max(1, ceil(0.9 * len(ordered))) - 1]


def _r(value: Optional[float], places: int = 4) -> Optional[float]:
    return None if value is None else round(value, places)


def margin_table(runs: "Iterable[Run]") -> "list[dict]":
    """Per flow × tier: runs, how many failed, the average margin % of the
    delivered ones, the margin of all of them together (the failed runs'
    cost included — the real figure), the worst single run, and how the
    estimate held: actual cost / estimated cost of the delivered runs that
    had a quote, average and p90."""
    groups: "dict[tuple[str, str], list[Run]]" = {}
    for run in runs:
        groups.setdefault((run.flow, run.tier or "-"), []).append(run)
    table = []
    for (flow, tier), rows in sorted(groups.items()):
        delivered = [r for r in rows if not r.failed]
        pcts = [r.margin_pct for r in delivered if r.margin_pct is not None]
        revenue = sum(r.revenue_eur or 0.0 for r in rows)
        cost = sum(r.actual_cost_eur or 0.0 for r in rows)
        worst = min(rows, key=lambda r: r.margin_eur if r.margin_eur is not None else 0.0)
        accuracy = [r.actual_cost_eur / r.est_cost_eur for r in delivered
                    if r.est_cost_eur and r.est_cost_eur > 0 and r.actual_cost_eur is not None]
        table.append({
            "flow": flow, "tier": tier, "tier_label": tier_label(tier),
            "runs": len(rows), "delivered": len(delivered), "failed": len(rows) - len(delivered),
            "credits_charged": sum(r.credits_charged or 0 for r in rows),
            "revenue_eur": _r(revenue), "cost_eur": _r(cost), "margin_eur": _r(revenue - cost),
            "failed_cost_eur": _r(sum(r.actual_cost_eur or 0.0 for r in rows if r.failed)),
            "avg_margin_pct": _r(sum(pcts) / len(pcts), 2) if pcts else None,
            "net_margin_pct": _r((revenue - cost) / revenue * 100, 2) if revenue > 0 else None,
            "worst_margin_eur": _r(worst.margin_eur), "worst_margin_pct": _r(worst.margin_pct, 2),
            "worst_id": worst.id,
            "quoted_runs": len(accuracy),
            "accuracy_avg": _r(sum(accuracy) / len(accuracy), 3) if accuracy else None,
            "accuracy_p90": _r(_p90(accuracy), 3),
        })
    return table


# The suggested OUTPUT_RATIO reads this many of a flow's newest delivered runs,
# and says nothing with fewer than RATIO_MIN_RUNS of them.
RATIO_LAST_RUNS = 30
RATIO_MIN_RUNS = 10


def ratio_suggestions(runs: "Iterable[Run]") -> "list[dict]":
    """Per flow with an OUTPUT_RATIO: the median of actual output tokens over
    the user's content tokens across its last RATIO_LAST_RUNS delivered runs
    that had a quote — None until there are RATIO_MIN_RUNS. For the owner to
    read next to the configured ratio; nothing here changes a price."""
    by_flow: "dict[str, list[Run]]" = {}
    for run in runs:
        if (not run.failed and run.flow in pricing.OUTPUT_RATIO and run.content_tokens
                and run.content_tokens > 0 and run.output_tokens):
            by_flow.setdefault(run.flow, []).append(run)
    out = []
    for flow in sorted(pricing.OUTPUT_RATIO):
        rows = sorted(by_flow.get(flow, []), key=lambda r: r.id, reverse=True)
        newest = rows[:RATIO_LAST_RUNS]
        ratios = [r.output_tokens / r.content_tokens for r in newest]
        enough = len(ratios) >= RATIO_MIN_RUNS
        out.append({"flow": flow, "configured": pricing.OUTPUT_RATIO[flow], "runs": len(ratios),
                    "min_runs": RATIO_MIN_RUNS, "last_runs": RATIO_LAST_RUNS,
                    "suggested": round(median(ratios), 3) if enough else None})
    return out


def flow_tier(model: Optional[str], planner: bool = False) -> Optional[str]:
    """The tier a generation's model belongs to, None for a planner call or a
    generator that called no Claude model."""
    return None if planner or not model else tier_for_model(model)
