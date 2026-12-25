"""Will a build fit in one generation? (2026-10-28)

A build that reaches its tier's output budget (model_tiers.TIERS max_tokens) is
cut off: never delivered and never charged, but Anthropic billed the whole
budget — about $2.5 on RPForge 2.0. A client's 6000-character "EMPIRE Hud"
spec did that: some 200 separate things (about 30 HUD elements, each in 17
shapes, a drag-and-drop editor with undo/redo, 13 themes, vehicle HUDs for
cars, aircraft, boats and motorcycles) asked of one generation.

`requirement_units` counts the separate things a text asks for: every list
item and sentence, and every item of an enumeration in one ("health, armor,
hunger and thirst" is four). `check_turn` turns that into the code the build
is expected to write and compares it with the code one generation on the tier
really writes (`one_pass_code_tokens`). A request that does not fit is stopped
before any credit is held or any model called, and offered in parts or as a
core first version (`split_offer`).

Until 2026-11-30 the estimate was a deliberately low one — 3000 tokens plus
550 a thing — against 85% of the tier's max_tokens, and it stopped only an
enumerated giant like EMPIRE Hud: 45 things on Standard, 192 on RPForge 2.0.
Seventeen builds of real users were cut off between 10 September and 30
November with the check silent on every one, for three reasons:

- the room was not there. The model reasons inside max_tokens, and RPForge
  2.0's tokens are small: a 35-request casino app took 112,233 of its 128,000
  output tokens for 113,595 bytes of files, a third of what 85% promised.
  Standard writes about 68 KB of code in one generation, RPForge 2.0 about
  127 KB, Advanced about 143 KB (CODE_OF_OUTPUT);
- 550 tokens a thing is what a HUD gauge takes. The things of a system cost
  more: that casino app's 35 came to 35,500 tokens of code, a 15-request
  tournament system to 23,000 (TOKENS_PER_UNIT);
- and what is asked in a word costs as much as what is listed: an on-screen
  interface is three files whether it is asked for in one word or ten
  (NUI_TOKENS), a database its tables and queries (DATABASE_TOKENS), and
  "complete", "advanced" or "ultimate" the admin side, the edge cases and the
  settings nobody listed (SCOPE_TOKENS). A car dealership asked for in one
  sentence — a catalog, test drives, a purchase, saved vehicles — took
  23,940 of Standard's 32,768 tokens.

The estimate is rough — a six-gauge HUD comes out three times what it took —
but it only has to tell what fits from what does not: of the builds it was
set on (tests/test_build_size.py) it stops the ones that were cut off and
passes the ones that were delivered. A request it passes can still be cut
off: that build is not charged, it is continued inside its cost cap
(ai_generator._stream_continued), and the same request never runs as one
generation again (`repeats`). `tools/size_calibration.py` prints the estimate
beside what every build of an export really wrote; run it before changing a
constant.

Only the user's own words are counted — a Plan-off description or change, or
for a Generate from the planner's plan the request it was written from
(main._plan_words). A plan's own lines are details of one resource, not
separate features: a 4,106-character plan for a two-item shop counts 87 and
built in about 6,000 tokens. And the planner does not refuse a spec like
EMPIRE Hud: it wrote it an 8,321-character plan keeping nearly all of it. An
update also writes the whole current resource again (ai_generator.edit_budget),
so its re-emit estimate comes on top of the change's things — and decides
alone when no words are measured: a script too big to write again is offered
as an update in parts. A fresh build from the plan, when the user asks for
one, writes the tier's own version of it, and only the words count.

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

import bg_translate
import script_preprocess
from model_tiers import (
    STAGED_MAX_CODE_TOKENS, TIERS, TOKENS_PER_LINE, resolve_tier, staged_credits, tier_credits, tier_max_tokens,
)

# Code is measured in tokens of 3.2 bytes — what Lua, JavaScript and CSS come
# to — whatever a model's own tokens are.
#
# A resource's frame — fxmanifest.lua, config.lua, the event wiring — before
# any requested thing.
BASE_TOKENS = 3000
# The code one requested thing takes in a resource big enough for the
# question to matter: about 55 lines. (35 things with an interface, 35,500
# tokens on RPForge 2.0; 15 with an interface and a database, 23,000 on
# Standard.)
TOKENS_PER_UNIT = 800
# An on-screen interface: index.html, style.css and script.js, about 430
# lines, however few words ask for it.
NUI_TOKENS = 6000
# A database: the tables, the queries and their checks.
DATABASE_TOKENS = 1500
# A request for the "complete", "advanced" or "ultimate" version of
# something: what such a build writes that nobody listed. ("Everything" is
# not one of the words: "everything in config.lua" asks for nothing more.)
SCOPE_TOKENS = 6000
_SCOPE_RE = re.compile(
    r"\b(?:complete|advanced|ultimate|comprehensive|all[- ]in[- ]one|fully?[- ]featured|feature[- ]rich)\b"
    r"|\b(?:пълн|цялостн|напреднал|ултимативн)\w{0,4}\b",
    re.IGNORECASE)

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


# The share of a tier's output budget that is code in one ordinary generation,
# in tokens of 3.2 bytes: the rest is the model's reasoning, which Standard
# (low effort) and RPForge 2.0 (medium effort) bill as output inside the same
# max_tokens, and what the model's own, smaller tokens take. Standard: 73 KB of
# files and notes in 40,043 output tokens, a correction among them
# (2026-11-30); RPForge 2.0: 113,595 bytes of files in 112,233 (on Opus 5.5);
# the retired Advanced: 51,389 bytes of files in each of two attempts' 21,900.
# Pro has no production build yet: 0.5, between the low-effort Standard and
# RPForge 2.0 at its own medium effort, is an assumption until
# benchmarks/tier_comparison.py or production measures it.
CODE_OF_OUTPUT = {"standard": 0.65, "plus": 0.5, "pro": 0.31, "advanced": 0.7}


def one_pass_code_tokens(tier: Optional[str]) -> int:
    """The code one ordinary generation on `tier` writes at most, in tokens."""
    key = resolve_tier(tier)
    return int(tier_max_tokens(key) * CODE_OF_OUTPUT[key])


def code_budget(tier: Optional[str]) -> int:
    """The code one generation on `tier` has room for (one_pass_code_tokens)."""
    return one_pass_code_tokens(tier)


def capacity_units(tier: Optional[str]) -> int:
    """The most requested things a first build on `tier` fits when it asks for
    nothing else — no interface, no database."""
    return max(0, (code_budget(tier) - BASE_TOKENS) // TOKENS_PER_UNIT)


def _larger_tiers(tier: Optional[str]) -> "list[str]":
    """Tiers on sale that write more code in one generation than `tier`,
    cheapest first (by CODE_OF_OUTPUT, not by their max_tokens alone)."""
    own = code_budget(tier)
    return sorted((k for k in TIERS if code_budget(k) > own), key=lambda k: (tier_credits(k), code_budget(k)))


def larger_tier(tier: Optional[str]) -> Optional[str]:
    """The next tier that writes more than `tier`, None on the largest."""
    larger = _larger_tiers(tier)
    return larger[0] if larger else None


class Features(NamedTuple):
    """What a request asks for beyond the things it lists."""
    nui: bool = False        # an on-screen interface
    database: bool = False   # a database
    scope: bool = False      # the "complete" / "advanced" / "ultimate" version

    @property
    def tokens(self) -> int:
        return NUI_TOKENS * self.nui + DATABASE_TOKENS * self.database + SCOPE_TOKENS * self.scope


def features(text: str) -> Features:
    """The interface, database and scope `text` asks for, by the detectors a
    build's own prompt is assembled with (script_preprocess.detect_needs: an
    explicit "no UI" or "no database" wins). Bulgarian is read as the build
    reads it, through the glossary."""
    if not (text or "").strip():
        return Features()
    english = (bg_translate.translate_bulgarian_to_english(text)
               if bg_translate.contains_cyrillic(text) else text)
    needs = script_preprocess.detect_needs(english)
    return Features(needs["nui"] is True, needs["database"] is True,
                    bool(_SCOPE_RE.search(text) or _SCOPE_RE.search(english)))


class SizeCheck(NamedTuple):
    units: int              # things the user's text asks for
    needed: int             # the code the build is expected to write, in tokens
    budget: int             # the code one generation on the tier writes (code_budget)
    capacity: int           # the things a build like this one fits on the tier
    bigger_tier: Optional[str]  # the smallest larger tier the estimate fits, if any
    code_tokens: int = 0    # the same estimate: what a build in parts is priced by
    features: Features = Features()

    @property
    def fits(self) -> bool:
        return self.needed <= self.budget


def check_turn(text: str, tier: Optional[str], existing_tokens: int = 0) -> SizeCheck:
    """Whether a build from the user's `text` fits one generation on `tier`.
    `existing_tokens`: what an update writes again of the current resource
    (ai_generator.edit_budget's estimate), 0 for a first build. An update
    counts only the things its change lists: the interface or the database it
    names is usually the one the resource has."""
    units = requirement_units(text)
    asked = Features() if existing_tokens else features(text)
    fixed = (existing_tokens or BASE_TOKENS) + asked.tokens
    needed = fixed + units * TOKENS_PER_UNIT
    key = resolve_tier(tier)
    budget = code_budget(key)
    bigger = None
    if needed > budget:
        bigger = next((k for k in _larger_tiers(key) if needed <= code_budget(k)), None)
    return SizeCheck(units, needed, budget, max(0, (budget - fixed) // TOKENS_PER_UNIT), bigger, needed, asked)


# ── A cut-off, remembered (2026-11-21; the split, 2026-11-30) ────────────────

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
    update: bool = False        # an update of a delivered build (it writes that resource again, plus a change)


class CutOff(NamedTuple):
    """A build that reached its tier's output budget."""
    generation_id: int
    at: datetime
    tier: str
    text: str                   # its spec (the generation's input `description`)
    units: int
    words: Optional[bool]       # its spec was the user's words; None on a row from before 2026-11-21
    update: bool = False        # it was an update (input_params.edit)
    in_parts: bool = False      # it was a build in parts that ran out of room (input_params.parts)


def _norm(text: str) -> str:
    return " ".join((text or "").lower().split())


def build_request(spec: str, words: bool, word_text: Optional[str] = None, update: bool = False) -> BuildRequest:
    return BuildRequest(spec or "", requirement_units(spec), words,
                        requirement_units(word_text) if word_text and not words else None, _norm(spec), update)


def repeats(new: BuildRequest, cut: CutOff) -> bool:
    """Whether `new` asks for about as much as `cut` did. A first build is
    compared with first builds and an update with updates: an update writes a
    resource that was delivered again, so whether it fits is its own size's
    question (check_turn), whatever the first build of its spec did.

    A spec that holds the whole cut-off spec is a repeat (a change appended to
    it, the same plan on another tier). Otherwise more than REPEAT_SHARE of
    its things — words measured against words and a plan against a plan: a
    plan's lines are one resource's details and count several times the
    things of the words it was written from (a two-item shop's plan counted
    87), so a plan built after cut-off words is measured by the request it
    was written from, and not at all after a revision — the planner's smaller
    first version, which the refusal sends the user to, is theirs to build."""
    if new.update != cut.update:
        return False
    cut_text = _norm(cut.text)
    if cut_text and cut_text in new.norm:
        return True
    if cut.units < REPEAT_MIN_UNITS:
        return False
    measure = new.word_units if cut.words and not new.words else new.units
    return measure is not None and measure > REPEAT_SHARE * cut.units


def repeated_cut_off(new: BuildRequest, cut_offs: "Iterable[CutOff]") -> Optional[CutOff]:
    """The first of `cut_offs` (newest first) that `new` repeats, on whatever
    tier it was cut off. Since 2026-11-30 the same request never runs as one
    generation again while the cut-off is remembered (abuse_config.CUT_OFF_HOURS):
    it is offered in parts or as a core first version instead (split_offer).
    Until then a larger tier got one more try — and between 10 September and
    30 November 2026 one account sent the same prompt seven times."""
    return next((c for c in cut_offs if repeats(new, c)), None)


# ── The split: in parts, or a core first version (2026-11-30) ────────────────

# A core first version is told to stay inside this share of what one
# generation's code can be, so it lands with room to spare.
CORE_SHARE = 0.6
# A request that was cut off needed more code than its tier writes in one
# generation; a build in parts of it is priced for at least this much more.
CUT_OFF_GROWTH = 1.5


def core_lines(tier: Optional[str]) -> int:
    """How many lines a core first version on `tier` is told to stay under."""
    return max(300, int(one_pass_code_tokens(tier) * CORE_SHARE / TOKENS_PER_LINE) // 50 * 50)


class SplitOffer(NamedTuple):
    """What a build too big for one generation is offered instead."""
    parts_credits: Optional[int]    # a build in parts: its price, None when it is not offered
    parts_tokens: int               # the code that price is for
    core_credits: Optional[int]     # a core first version at the tier's own price; None for an update
    bigger_tier: Optional[str]      # a tier that writes it in one generation, when the estimate fits one


def split_offer(size: Optional[SizeCheck], tier: Optional[str], usd_to_eur: float, update: bool = False,
                cut_off: Optional[CutOff] = None) -> SplitOffer:
    """The offer for a build that does not fit one generation on `tier` (`size`,
    None when nothing was measured) or repeats `cut_off`. In parts: priced by
    the code it is expected to write — after a cut-off at least CUT_OFF_GROWTH
    times what that tier writes in one generation, and never more than the
    tier's largest build in parts (the model is told how much fits and says
    what it left out) — but not after a build in parts of it ran out of room.
    A core first version: one generation at the tier's price; an update has
    none (its way out is a smaller change). A larger tier is named only when
    nothing of this size was cut off."""
    key = resolve_tier(tier)
    code = size.code_tokens if size is not None else 0
    if cut_off is not None:
        code = max(code, int(one_pass_code_tokens(cut_off.tier) * CUT_OFF_GROWTH))
    code = min(max(code, one_pass_code_tokens(key)), STAGED_MAX_CODE_TOKENS[key])
    in_parts = None if cut_off is not None and cut_off.in_parts else staged_credits(key, code, usd_to_eur)
    return SplitOffer(in_parts, code, None if update else tier_credits(key),
                      size.bigger_tier if size is not None and cut_off is None else None)
