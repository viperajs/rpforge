"""What one charged credit really costs — the cost basis behind the 2027 prices.

Pure math over admin_metrics.GenFact rows (no I/O, no DB session), the same
rows GET /admin/costs prices: every generation that called Anthropic, priced
from its recorded token usage (model_tiers.usage_cost_usd) and converted at
USD_TO_EUR. tools/cost_basis_report.py queries the rows and renders the report
(docs/pricing/2027-cost-basis.md); pricing.PRICES_2027 holds the figures the
owner approved from it.

How a credit's cost is counted, per tier (the model that ran — a tier's
builds, updates, converts, fixes, screenshot builds, handling tunes and UI
Preview jobs together, since a credit pays for any of them):

  own cost      a delivered, charged run's API cost plus the free plan calls
                that led to it (admin_metrics._attribute_plans);
  failed cost   runs of the tier that delivered nothing (never charged) and
                delivered runs that charged nothing (a free UI edit, a hold
                lost to the sweeper) — Anthropic billed them all;
  overhead      free plans no build followed and the old Prompt Builder's
                calls, spread over every credit charged in the window.

`avg_per_credit_eur` is /admin/costs' own average: (delivered + failed cost of
the tier) / credits charged. The loaded figures add the attributed plans and
the overhead share: `loaded_avg_per_credit_eur` is every euro the tier caused
over its credits. Percentiles are over the delivered, charged runs — each
run's own cost per credit it was charged — plus the same per-credit loading
(failed + overhead), so `cost_p90_per_credit_eur` reads: nine charged runs in
ten cost at most this much a credit, failures and free plans paid for.
Percentiles are nearest-rank (the smallest value with at least p% of the runs
at or below it): no interpolation, so a small sample errs upward.
"""
from __future__ import annotations

import json
from math import ceil
from typing import Dict, Iterable, List, Optional

from admin_metrics import GenFact, USD_TO_EUR, _attribute_plans, generation_kind
from model_tiers import RETIRED_TIERS, TIERS, tier_config, tier_for_model, tier_label, usage_cost_usd

PERCENTILES = (50, 90)
# Below this many delivered runs a p90 is one or two runs' cost: the report
# says so next to the figure.
SMALL_SAMPLE = 30


def percentile(values: Iterable[float], pct: float) -> Optional[float]:
    """Nearest-rank percentile; None for no values."""
    ordered = sorted(values)
    if not ordered:
        return None
    return ordered[max(1, ceil(pct / 100 * len(ordered))) - 1]


def _stats(values: List[float]) -> dict:
    return {
        "n": len(values),
        "avg": (sum(values) / len(values)) if values else None,
        **{f"p{p}": percentile(values, p) for p in PERCENTILES},
        "max": max(values) if values else None,
    }


def _shift(stats: dict, by: float) -> dict:
    return {k: (v if k == "n" or v is None else v + by) for k, v in stats.items()}


def measure(generations: Iterable[GenFact], usd_to_eur: float = USD_TO_EUR,
            plan_type: str = "chat_plan") -> dict:
    """The cost basis of `generations` (already limited to the window and to
    rows with a model). All money in EUR."""
    gens = [g for g in generations if g.model]
    cost = {g.id: usage_cost_usd(g.model, g.usage) * usd_to_eur for g in gens}
    attributed, plan_calls, plan_cost, plans_used = _attribute_plans(gens, cost, plan_type)
    kinds = {g.id: generation_kind(g.type, g.image_count, plan_type) for g in gens}

    def tier_of(g: GenFact) -> str:
        if kinds[g.id] in ("plan", "prompt"):
            return kinds[g.id]
        return tier_for_model(g.model) or "other"

    def charged(g: GenFact) -> bool:
        return not g.failed and (g.credits_charged or 0) > 0

    total_cost = sum(cost.values())
    total_credits = sum(g.credits_charged or 0 for g in gens if charged(g))
    prompt_runs = [g for g in gens if kinds[g.id] == "prompt"]
    # Plans no delivered build took, and every old Prompt Builder call's cost
    # (its delivered ones charged a credit, which is in total_credits).
    overhead_cost = (plan_cost - sum(attributed.values())) + sum(cost[g.id] for g in prompt_runs)
    overhead_load = overhead_cost / total_credits if total_credits else None

    tiers: Dict[str, dict] = {}
    # A retired tier, like "other", only when the window has runs of it.
    keys = list(TIERS) + [k for k in (*RETIRED_TIERS, "other") if any(tier_of(g) == k for g in gens)]
    for key in keys:
        runs = [g for g in gens if tier_of(g) == key]
        paid = [g for g in runs if charged(g)]
        failed = [g for g in runs if g.failed]
        free = [g for g in runs if not g.failed and not charged(g)]
        credits = sum(g.credits_charged for g in paid)
        own = sum(cost[g.id] for g in paid)
        plans = sum(attributed.get(g.id, 0.0) for g in paid)
        failed_cost = sum(cost[g.id] for g in failed)
        free_cost = sum(cost[g.id] + attributed.get(g.id, 0.0) for g in free)
        failed_load = (failed_cost + free_cost) / credits if credits else None
        load = (failed_load or 0.0) + (overhead_load or 0.0)
        per_credit = _stats([(cost[g.id] + attributed.get(g.id, 0.0)) / g.credits_charged for g in paid])
        per_gen = _stats([cost[g.id] + attributed.get(g.id, 0.0) for g in paid])
        loaded_gen = _stats([cost[g.id] + attributed.get(g.id, 0.0) + load * g.credits_charged for g in paid])
        loaded_credit = _shift(per_credit, load)
        by_kind: Dict[str, dict] = {}
        for g in runs:
            b = by_kind.setdefault(kinds[g.id], {"delivered": 0, "failed": 0, "credits_charged": 0, "cost_eur": 0.0})
            b["failed" if g.failed else "delivered"] += 1
            b["credits_charged"] += (g.credits_charged or 0) if charged(g) else 0
            b["cost_eur"] += cost[g.id]
        for b in by_kind.values():
            # /admin/costs' own average for the row: its whole cost over its credits.
            b["avg_per_credit_eur"] = b["cost_eur"] / b["credits_charged"] if b["credits_charged"] else None
        tiers[key] = {
            "label": tier_label(key, "Other models"),
            "credits_per_build": tier_config(key)["credits"] if tier_label(key) else None,
            "runs": len(runs),
            "delivered": len(paid),
            "delivered_uncharged": len(free),
            "failed": len(failed),
            "failure_rate": len(failed) / len(runs) if runs else None,
            "credits_charged": credits,
            "delivered_cost_eur": own,
            "attributed_plan_cost_eur": plans,
            "failed_cost_eur": failed_cost,
            "uncharged_cost_eur": free_cost,
            # As GET /admin/costs has it (plans are a row of their own there).
            "avg_per_credit_eur": (own + failed_cost + free_cost - sum(attributed.get(g.id, 0.0) for g in free))
            / credits if credits else None,
            "failed_load_per_credit_eur": failed_load,
            "overhead_load_per_credit_eur": overhead_load if credits else None,
            "loaded_avg_per_credit_eur": (own + plans) / credits + load if credits else None,
            "per_credit": per_credit,
            "loaded_per_credit": loaded_credit,
            "per_generation": per_gen,
            "loaded_per_generation": loaded_gen,
            # The two figures the 2027 formula and its tests read.
            "cost_avg_per_credit_eur": (own + plans) / credits + load if credits else None,
            "cost_p90_per_credit_eur": loaded_credit["p90"],
            "small_sample": len(paid) < SMALL_SAMPLE,
            "kinds": by_kind,
        }

    return {
        "usd_to_eur": usd_to_eur,
        "runs": len(gens),
        "total_cost_eur": total_cost,
        "credits_charged": total_credits,
        # Every euro Anthropic billed in the window over every credit charged.
        "blended_per_credit_eur": total_cost / total_credits if total_credits else None,
        "overhead": {
            "plan_calls": plan_calls,
            "plan_cost_eur": plan_cost,
            "plans_attributed": plans_used,
            "plans_unattributed": plan_calls - plans_used,
            "unattributed_plan_cost_eur": plan_cost - sum(attributed.values()),
            "prompt_builder_calls": len(prompt_runs),
            "prompt_builder_cost_eur": sum(cost[g.id] for g in prompt_runs),
            "prompt_builder_credits": sum(g.credits_charged or 0 for g in prompt_runs if charged(g)),
            "cost_eur": overhead_cost,
            "per_charged_credit_eur": overhead_load,
        },
        "tiers": tiers,
    }


def free_credit_cost(generations: Iterable[GenFact], free_user_ids: Iterable[int], bonuses_granted: int,
                     credits_sold: int, usd_to_eur: float = USD_TO_EUR, plan_type: str = "chat_plan") -> dict:
    """What the free signup credit costs: the API spend of accounts that have
    never paid, hold no tester trial and got no admin grant (`free_user_ids`),
    so every credit they were charged is the signup bonus. Their free plans
    and failed runs are part of it — a free account costs what it calls, not
    only what it is charged. `bonuses_granted` are the signup bonuses granted
    in the window, `credits_sold` the pack and plan credits paid for in it."""
    free = set(free_user_ids)
    gens = [g for g in generations if g.model and g.user_id in free]
    cost = {g.id: usage_cost_usd(g.model, g.usage) * usd_to_eur for g in gens}
    spent = [g for g in gens if not g.failed and (g.credits_charged or 0) > 0]
    credits = sum(g.credits_charged for g in spent)
    total = sum(cost.values())
    return {
        "accounts_with_runs": len({g.user_id for g in gens}),
        "bonuses_granted": bonuses_granted,
        "credits_spent": credits,
        "runs": len(gens),
        "plan_calls": sum(1 for g in gens if g.type == plan_type),
        "failed_runs": sum(1 for g in gens if g.failed and g.type != plan_type),
        "cost_eur": total,
        "delivered_cost_eur": sum(cost[g.id] for g in spent),
        "per_bonus_granted_eur": total / bonuses_granted if bonuses_granted else None,
        "per_credit_spent_eur": total / credits if credits else None,
        "credits_sold": credits_sold,
        # The free credit as a cost of each credit sold in the same window.
        "per_credit_sold_eur": total / credits_sold if credits_sold else None,
    }


MEASUREMENTS = ("all_accounts", "customers_only")


def figures_from_report(report: str, measurement: str = "all_accounts") -> dict:
    """The four figures pricing.PRICES_2027 takes, read back from the JSON
    block at the end of the cost-basis report (tools/cost_basis_report.py):
    Standard's loaded average and p90 cost per charged credit, and RPForge
    2.0's per delivered generation. `measurement` is the report's
    "all_accounts" (what /admin/costs shows) or "customers_only". A figure
    the window had no run for is None."""
    if measurement not in MEASUREMENTS:
        raise ValueError(f"measurement must be one of {MEASUREMENTS}, not {measurement!r}")
    block = report.rsplit("```json", 1)[1].split("```", 1)[0]
    tiers = json.loads(block)[measurement]["tiers"]
    return {
        "cost_avg": tiers["standard"]["cost_avg_per_credit_eur"],
        "cost_p90": tiers["standard"]["cost_p90_per_credit_eur"],
        "pro_generation_avg": tiers["pro"]["cost_avg_per_generation_eur"],
        "pro_generation_p90": tiers["pro"]["cost_p90_per_generation_eur"],
    }
