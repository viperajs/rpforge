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

A build that is cut off anyway is remembered (2026-11-21, `repeats`): one
account had RPForge 2.0, then Standard, then RPForge 2.0 again in a new chat cut
the same tournament system off within 31 minutes — €4.79 of API spend, nothing
charged. main._chat_build reads the account's cut-off builds and refuses one
that asks for about as much again (`repeated_cut_off`) on a tier that writes no
more (409 `cut_off_before`) — on every tier when the cut-off build had been
sent past the size warning with "Build anyway" (`CutOff.anyway`): the warning
said it could not be written, and it was not — and too_big_to_write names a
larger tier only past the largest one already cut it off (`largest_tried`).

Pure: no I/O, no model calls.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Iterable, NamedTuple, Optional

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


# ── A cut-off, remembered (2026-11-21) ───────────────────────────────────────

# A build repeats a cut-off one when its spec asks for more than this share of
# the cut-off spec's things (the owner's rule): a reworded copy is caught, a
# script half the size is another script.
REPEAT_SHARE = 0.6
# Under this many things a spec's size says nothing: one sentence is one thing
# however much it asks for ("A complete server economy"). Such a cut-off is
# repeated only by a spec that holds its text — else every script after it,
# a /carry command included, would be a repeat.
REPEAT_MIN_UNITS = 10


class BuildRequest(NamedTuple):
    """What a build asks for, as a cut-off is compared with it."""
    text: str                   # the spec it is built from
    units: int                  # requirement_units(text)
    words: bool                 # the spec is the user's own words (Plan off), not a plan
    word_units: Optional[int]   # a plan's: the one request it was written from; None after a revision or an edit
    norm: str                   # the spec in lower case with its spacing folded, for the text check


class CutOff(NamedTuple):
    """A build that reached its tier's output budget."""
    generation_id: int
    at: datetime
    tier: str
    text: str                   # its spec (the generation's input `description`)
    units: int
    words: Optional[bool]       # its spec was the user's words; None on a row from before 2026-11-21
    anyway: bool = False        # sent past the size warning with "Build anyway" (input_params.confirm_large)


def _norm(text: str) -> str:
    return " ".join((text or "").lower().split())


def build_request(spec: str, words: bool, word_text: Optional[str] = None) -> BuildRequest:
    return BuildRequest(spec or "", requirement_units(spec), words,
                        requirement_units(word_text) if word_text and not words else None, _norm(spec))


def repeats(new: BuildRequest, cut: CutOff) -> bool:
    """Whether `new` asks for about as much as `cut` did. A spec that holds
    the whole cut-off spec does (a change appended to it, the same plan on
    another tier). Otherwise more than REPEAT_SHARE of its things — words
    measured against words and a plan against a plan: a plan's lines are one
    resource's details and count several times the things of the words it
    was written from (a two-item shop's plan counted 87), so a plan built
    after cut-off words is measured by the request it was written from, and
    not at all after a revision — the planner's smaller first version, which
    the refusal sends the user to, is theirs to build."""
    cut_text = _norm(cut.text)
    if cut_text and cut_text in new.norm:
        return True
    if cut.units < REPEAT_MIN_UNITS:
        return False
    measure = new.word_units if cut.words and not new.words else new.units
    return measure is not None and measure > REPEAT_SHARE * cut.units


def _writes(tier: str) -> int:
    return TIERS[resolve_tier(tier)]["max_tokens"]


def repeated_cut_off(new: BuildRequest, tier: str, cut_offs: "Iterable[CutOff]") -> Optional[CutOff]:
    """The first of `cut_offs` (newest first) that `new` repeats on a tier
    writing no more than the one that cut it off — RPForge 2.0 and then
    Standard can never fit — or on any tier when that build was sent with
    "Build anyway": the size warning said it could not be written, so nothing
    writes it now. None when `tier` writes more than each, and none was."""
    own = _writes(tier)
    return next((c for c in cut_offs if (c.anyway or own <= _writes(c.tier)) and repeats(new, c)), None)


def largest_tried(new: BuildRequest, cut_offs: "Iterable[CutOff]") -> Optional[str]:
    """The tier writing the most among the cut-offs `new` repeats, if any."""
    return max((c.tier for c in cut_offs if repeats(new, c)), key=_writes, default=None)


def larger_to_offer(new: BuildRequest, cut_offs: "Iterable[CutOff]", recent: "Iterable[CutOff]") -> Optional[str]:
    """The tier a refusal of `new` may offer: one that writes more than every
    tier that cut it off (`cut_offs`, any age) — none while a cut-off of it
    in the window (`recent`) was sent with "Build anyway", which closes every
    tier (repeated_cut_off)."""
    if any(c.anyway and repeats(new, c) for c in recent):
        return None
    tried = largest_tried(new, cut_offs)
    return larger_tier(tried) if tried else None
