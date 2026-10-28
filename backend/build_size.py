"""Will a build fit in one generation? (2026-10-28)

A build that reaches its tier's output budget (model_tiers.TIERS max_tokens) is
cut off: never delivered and never charged, but Anthropic billed the whole
budget — about $2.5 on RPForge 2.0. A client's 6000-character "EMPIRE Hud"
spec did that: some 200 separate things (about 30 HUD elements, each in 17
shapes, a drag-and-drop editor with undo/redo, 13 themes, vehicle HUDs for
cars, aircraft, boats and motorcycles) asked of one generation.

`requirement_units` counts the separate things a text asks for: every list
item and sentence, and every item of an enumeration in one ("health, armor,
hunger and thirst" is four). `check_turn` turns that into a deliberately LOW
estimate of the code they need — BASE_TOKENS for a resource's frame plus
TOKENS_PER_UNIT for each thing, about 45 lines — and compares it with the
share of the tier's budget code can use (the rest is the model's reasoning).
On the builds of 2026-10-28 the estimate stayed under what was really written
(a /carry command: 4,100 estimated, 4,938 written; a six-gauge HUD 6,300 /
6,653; a car dealership 5,200 / 23,940), and EMPIRE Hud's 230 things come to
129,500, more than RPForge 2.0's code can use (108,800) — where it was cut off.
The rate sits between the two: a HUD gauge took about 600 tokens, and EMPIRE
Hud's things at least 465 each, or they would have fit. Only a request that does not fit even at that rate is stopped,
before any credit is held or any model called, with "Build anyway" a click
away (ChatSendRequest.confirm_large).

Only the user's own words are counted — a Plan-off description or change, or
for a Generate from the planner's plan the request it was written from
(main._plan_words). A plan's own lines are details of one resource, not
separate features: a 4,106-character plan for a two-item shop counts 87 and
built in about 6,000 tokens. And the planner does not refuse a spec like
EMPIRE Hud: it wrote it an 8,321-character plan keeping nearly all of it. An update
also writes the whole current resource again (ai_generator.edit_budget), so its
re-emit estimate comes on top of the change; a fresh build from the plan (asked
for, or replacing an update too big to re-emit) writes the tier's own version
of it, and only the words count.

Pure: no I/O, no model calls.
"""
from __future__ import annotations

import re
from typing import NamedTuple, Optional

from model_tiers import TIERS, resolve_tier

# A resource's frame — fxmanifest.lua, config.lua, the event wiring — before
# any requested thing.
BASE_TOKENS = 3000
# The least code one requested thing needs: about 45 lines of Lua, JS or CSS.
TOKENS_PER_UNIT = 550
# The share of a tier's output budget a build's code can use. The model reasons
# inside the same budget (Standard and RPForge 2.0 think by default).
CODE_SHARE = 0.85

_FENCE_RE = re.compile(r"```.*?(?:```|\Z)", re.DOTALL)
_CODE_SPAN_RE = re.compile(r"`[^`\n]*`")
_PARENS_RE = re.compile(r"\([^()\n]*\)")
_EMPHASIS_RE = re.compile(r"\*\*|__|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)")
_HEADING_RE = re.compile(r"^\s*(?:#{1,6}\s|[-=*_]{3,}\s*$)")
_LIST_MARKER_RE = re.compile(r"^\s*(?:[-*•+]|\d{1,3}[.)])\s+")
# A statement ends at . ! ? or ; followed by a space or the end of the line
# (so "2.0" and "file.lua" stay whole).
_STATEMENT_END_RE = re.compile(r"(?<=[.!?;])\s+")
# Two items joined inside the last part of an enumeration ("…, thirst and
# fuel"); after a serial comma ("…, and fuel") the part is one item.
_JOINED_LAST_RE = re.compile(r"\w\W*\s(?:and|or|и|или)\s", re.IGNORECASE)


def _statements(text: str) -> "list[str]":
    text = _FENCE_RE.sub(" ", text or "")
    out: "list[str]" = []
    for line in text.splitlines():
        if not line.strip() or _HEADING_RE.match(line):
            continue
        line = _LIST_MARKER_RE.sub("", line, count=1)
        line = _PARENS_RE.sub(" ", _CODE_SPAN_RE.sub(" x ", _EMPHASIS_RE.sub("", line)))
        out.extend(s.strip() for s in _STATEMENT_END_RE.split(line) if re.search(r"\w", s))
    return out


def _items(statement: str) -> int:
    """How many things one statement asks for: the items of its enumeration
    ("a, b and c" is three), else one."""
    parts = [p for p in statement.split(",") if re.search(r"\w", p)]
    if len(parts) < 2:
        return 1
    joined = 1 if _JOINED_LAST_RE.search(parts[-1]) else 0
    return len(parts) + joined if len(parts) + joined >= 3 else 1


def requirement_units(text: str) -> int:
    """The separate things `text` asks for (see the module docstring)."""
    return sum(_items(s) for s in _statements(text))


def _larger_tiers(tier: Optional[str]) -> "list[str]":
    """Tiers whose output budget is larger than `tier`'s, smallest first."""
    own = TIERS[resolve_tier(tier)]["max_tokens"]
    return sorted((k for k in TIERS if TIERS[k]["max_tokens"] > own), key=lambda k: TIERS[k]["max_tokens"])


def larger_tier(tier: Optional[str]) -> Optional[str]:
    """The next tier that writes more than `tier`, None on the largest."""
    larger = _larger_tiers(tier)
    return larger[0] if larger else None


def code_budget(tier: Optional[str]) -> int:
    """The output tokens a build's code can use on `tier`."""
    return int(TIERS[resolve_tier(tier)]["max_tokens"] * CODE_SHARE)


def capacity_units(tier: Optional[str]) -> int:
    """The most requested things a first build on `tier` fits at the low rate."""
    return max(0, (code_budget(tier) - BASE_TOKENS) // TOKENS_PER_UNIT)


class SizeCheck(NamedTuple):
    units: int              # things the user's text asks for
    needed: int             # low estimate of the output tokens the build needs
    budget: int             # what the tier's code can use (code_budget)
    capacity: int           # requested things a first build on the tier fits
    bigger_tier: Optional[str]  # the smallest larger tier the estimate fits, if any

    @property
    def fits(self) -> bool:
        return self.needed <= self.budget


def check_turn(text: str, tier: Optional[str], existing_tokens: int = 0) -> SizeCheck:
    """Whether a build from the user's `text` fits one generation on `tier`.
    `existing_tokens`: what an update writes again of the current resource
    (ai_generator.edit_budget's estimate), 0 for a first build."""
    units = requirement_units(text)
    needed = (existing_tokens or BASE_TOKENS) + units * TOKENS_PER_UNIT
    key = resolve_tier(tier)
    budget = code_budget(key)
    bigger = None
    if needed > budget:
        bigger = next((k for k in _larger_tiers(key) if needed <= code_budget(k)), None)
    return SizeCheck(units, needed, budget, capacity_units(key), bigger)
