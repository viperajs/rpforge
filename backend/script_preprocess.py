"""ScriptForge prompt preprocessing.

Runs before the Claude call to squeeze more signal out of the user's free-text
description:

1. Framework detection — recognize Qbox / QBCore / ESX / Standalone from API
   calls and resource-name prefixes even when the user never names the
   framework. A detected framework overrides the dropdown value (users paste
   QBCore code with the dropdown still on ESX).
2. Resource-shape detection — does this script need an NUI? a database? Either
   inferred from explicit keywords or from the resource type (a garage needs
   vehicle persistence; a HUD doesn't).
3. Vague-prompt enrichment — descriptions under 20 words ("make me a garage
   script") get expanded with sensible defaults for the detected resource type
   so the model receives a concrete spec instead of guessing.

Pure string analysis: no model calls, no I/O, fully unit-testable.
"""

from __future__ import annotations

import re
from typing import Optional

from bg_translate import to_english

VAGUE_WORD_THRESHOLD = 20

# ─── Framework detection ──────────────────────────────────────────────────────

# Ordered strongest-signal-first; first framework with a hit wins ties by score.
# Qbox is listed before QBCore so that on a score tie the newer qbx_core stack
# wins — its signals (qbx_core, QBX.PlayerData, exports.qbx_core) are distinct
# from QBCore's qb-core object, so genuine QBCore code never trips these.
_FRAMEWORK_PATTERNS: "dict[str, list[str]]" = {
    "Qbox": [
        r"\bqbx_core\b",
        r"@qbx_core",
        r"exports\.qbx_core",
        r"exports\[['\"]qbx_core['\"]\]",
        r"\bQBX\.PlayerData\b",
        r"\bQBX\b",
        r"\bqbx\.",               # qbx.getVehiclePlate, qbx.* lib helpers
        r"\bqbox\b",
    ],
    "QBCore": [
        r"\bQBCore\.Functions\b",
        r"\bQBCore\.Commands\b",
        r"exports\[['\"]qb-core['\"]\]",
        r"\bGetCoreObject\b",
        r"\bqb-[a-z]",            # qb-target, qb-inventory, qb-garages …
        r"\bqbcore\b",
        r"\bPlayerData\.job\b",
    ],
    "ESX": [
        r"\bESX\.GetPlayerData\b",
        r"\bESX\.TriggerServerCallback\b",
        r"\bESX\.RegisterServerCallback\b",
        r"exports\[['\"]es_extended['\"]\]",
        r"\bes_extended\b",
        r"\besx_[a-z]",           # esx_garage, esx_policejob …
        r"\bxPlayer\b",
        r"\besx\b",
    ],
    "Standalone": [
        r"\bstandalone\b",
        r"\bno framework\b",
        r"\bframework[- ]?free\b",
        r"\bvanilla fivem\b",
    ],
}

_COMPILED_FRAMEWORK = {
    fw: [re.compile(p, re.IGNORECASE) for p in pats]
    for fw, pats in _FRAMEWORK_PATTERNS.items()
}


# A plan names its framework on its first line ("Framework: ESX." —
# prompt_builder_spec's UNIVERSAL_RULES; the planner's "Resource type:" line
# may come before it). That line is what the plan is written for, whatever
# other resources the rest of it mentions.
_FRAMEWORK_LINE = re.compile(r"^[\s>*_#`-]*framework[*_`\s]*:(.*)$", re.IGNORECASE)
_FRAMEWORK_NAMES = {
    "Qbox": re.compile(r"\bqbox\b|\bqbx(?:_core)?\b", re.IGNORECASE),
    "QBCore": re.compile(r"\bqb[- ]?core\b", re.IGNORECASE),
    "ESX": re.compile(r"\besx\b|\bes_extended\b", re.IGNORECASE),
    "Standalone": re.compile(r"\bstandalone\b|\bno framework\b|\bnone\b", re.IGNORECASE),
}

# A resource named as one option among others ("ox_target when it is started,
# else qb-target", "qb-inventory if present", "ox_target or qb-target") is
# something the script can work with, not the framework it is written for, so
# it does not vote. A framework core (qb-core, es_extended, qbx_core) always does.
_ADDON = r"(?:qb-(?!core\b)[a-z][\w-]*|esx_[a-z]\w*)"
_ADDON_RESOURCE = re.compile(r"\b" + _ADDON, re.IGNORECASE)
_ADDON_OR = re.compile(rf"(?<=\bor )\b{_ADDON}|\b{_ADDON}(?= or\b)", re.IGNORECASE)
_ALTERNATIVES = re.compile(
    r"\b(?:else|otherwise|fall(?:s|ing)?[- ]?back|optional(?:ly)?)\b"
    r"|\b(?:if|when)\b[^.;\n]{0,40}?\b(?:present|started|running|available|installed|found)\b",
    re.IGNORECASE,
)
# A sentence or a line ("lib.showTextUI" is no sentence end).
_CLAUSE = re.compile(r"(?:[^.!?;\n]|[.!?](?=\S))+")


def _stated_framework(text: str) -> Optional[str]:
    """The framework a "Framework: X" line among the text's first three
    non-empty lines names first; None without one."""
    head = [line for line in text.splitlines() if line.strip()][:3]
    for line in head:
        m = _FRAMEWORK_LINE.match(line)
        if not m:
            continue
        named = [(hit.start(), fw) for fw, p in _FRAMEWORK_NAMES.items() if (hit := p.search(m.group(1)))]
        if named:
            return min(named)[1]
    return None


def _without_alternatives(text: str) -> str:
    def clause(m: "re.Match") -> str:
        part = m.group(0)
        return _ADDON_RESOURCE.sub("", part) if _ALTERNATIVES.search(part) else _ADDON_OR.sub("", part)
    return _CLAUSE.sub(clause, text)


# A framework a change moves away from or rules out ("instead of QBCore", "from
# QBCore to ESX", "remove the qb-core dependency", "don't use ESX exports") is
# not the one it asks for.
_AWAY_FROM = re.compile(
    r"\b(?:instead of|rather than|than|from|away from|off|not|no|no longer|without|never|avoid|remove|drop"
    r"|replace|\w+n['’]t)\b(?:\W+\w+)?\W*$",
    re.IGNORECASE,
)


def changed_framework(text: str) -> Optional[str]:
    """The framework the newest "Requested change:" that names one asks for
    (main._build_spec appends a Plan-off change to the plan it changes): the
    change is the user's latest word, the plan's header line an older one.
    Only a framework named outright counts ("ESX", "qbx_core"), not a resource
    or API that votes for one, and a change naming two it doesn't move away
    from names none."""
    for change in reversed(_CHANGES.split(text)[1:]):
        named = set()
        for fw, pattern in _FRAMEWORK_NAMES.items():
            for hit in pattern.finditer(change):
                if hit.group(0).lower() == "none" or _AWAY_FROM.search(change, max(0, hit.start() - 40),
                                                                       hit.start()):
                    continue
                named.add(fw)
        if len(named) == 1:
            return named.pop()
    return None


def detect_framework(text: str) -> Optional[str]:
    """Return 'Qbox' | 'QBCore' | 'ESX' | 'Standalone' when the text clearly
    signals a framework, else None. The newest requested change that names a
    framework decides (until 2026-10-10 a plan's header outranked "make it
    for ESX instead"), then a "Framework: X" header line; otherwise
    most-matches wins, ties going to the stronger (earlier-listed) framework,
    and a resource named only as an alternative doesn't count."""
    if not text:
        return None
    stated = changed_framework(text) or _stated_framework(text)
    if stated:
        return stated
    text = _without_alternatives(text)
    scores = {}
    for fw, patterns in _COMPILED_FRAMEWORK.items():
        score = sum(1 for p in patterns if p.search(text))
        if score:
            scores[fw] = score
    if not scores:
        return None
    return max(scores, key=lambda fw: scores[fw])


# ─── NUI / database need detection ────────────────────────────────────────────

_NUI_NO = re.compile(
    r"\bno (nui|ui|interface|menu|html)\b|\bwithout (a |an )?(nui|ui|interface|menu)\b"
    r"|\bcommand[- ]only\b|\bchat command only\b",
    re.IGNORECASE,
)
_NUI_YES = re.compile(
    r"\bnui\b|\bhud\b|\bmenu\b|\binterface\b|\bui\b|\boverlay\b|\bhtml\b"
    r"|\bscreen\b|\bpanel\b|\bscoreboard\b|\bdashboard\b|\btablets?\b|\bmdts?\b|\bchat ?box\b|\bchat (?:ui|theme|window)\b",
    re.IGNORECASE,
)
# "screen" naming no page: where a notification shows ("on screen") and the
# game's own effects (DoScreenFadeOut, a screen shake). Read as a UI, the
# newest change "show a notification on screen" overrode "Command only, no UI".
_NOT_A_UI_SCREEN = re.compile(
    r"\bon[- ]screen\b"
    r"|\bscreen[- ]?(?:fades?|fading|effects?|fx|shakes?|shaking|flash(?:es)?|blur|tint|filters?)\b"
    r"|\bscreen (?:goes|turns|fades)\b"
    r"|\b(?:fade|flash|shake|blur|tint|blacken|darken)(?:s|d|ed|es|ing)?(?: (?:out|in))?"
    r" (?:the |your |their |a player's )?screen\b",
    re.IGNORECASE,
)
# A database ban said outright ...
_DB_NO = re.compile(
    r"\bno (database|db|sql|persistence)\b|\bwithout (a )?(database|db)\b",
    re.IGNORECASE,
)
# ... or by saying where state lives, which a plan says of one piece of state
# while it stores another in a database ("State: in memory per session; items
# persisted in oxmysql" — the planner's UTILITY template asks for that line).
_DB_NO_WEAK = re.compile(r"\bin[- ]memory\b|\bconfig[- ]only\b", re.IGNORECASE)
_DB_YES = re.compile(
    r"\bdatabase\b|\bmysql\b|\boxmysql\b|\bsql\b|\bpersist\w*\b|\bsav\w+ (to|in)\b"
    r"|\bstor\w+ (vehicles|items|data|money)\b|\bowned\b|\bacross restarts?\b"
    r"|\bbetween (server )?restarts?\b",
    re.IGNORECASE,
)
# The database named as something to use.
_DB_NAMED = re.compile(r"\b(?:database|db|sql|mysql|oxmysql|mysql-async|ghmattimysql)\b", re.IGNORECASE)
# A negation within the three words before a mention: "no database", "nothing
# persists", "instead of the database", "isn't persisted".
_NEGATED_BEFORE = re.compile(
    r"\b(?:no|not|never|nothing|nor|without|avoid|instead of|\w+n['’]t)\b(?:\W+\w+){0,3}\W*$",
    re.IGNORECASE,
)
_CLAUSE_BREAK = re.compile(r"[.!?](?=\s)|[;:\n]")

# main._build_spec appends each change the user asks for to the spec it
# changes, after this marker; the newest change is the user's latest word.
REQUESTED_CHANGE = "Requested change:"
_CHANGES = re.compile(r"\n\s*" + re.escape(REQUESTED_CHANGE) + r"\s*")


def latest_nui_need(parts) -> Optional[bool]:
    """Whether the newest of `parts` (the request, then each change to it,
    oldest first) that says anything about an on-screen UI asks for one;
    within one part an explicit "no UI" wins. None when no part says either.
    An early "no ui" once beat every later "add a menu". A screen that is no
    page (_NOT_A_UI_SCREEN) says nothing about a UI."""
    for part in reversed(list(parts)):
        if _NUI_NO.search(part):
            return False
        if _NUI_YES.search(_NOT_A_UI_SCREEN.sub(" ", part)):
            return True
    return None


def detect_needs(text: str) -> "dict[str, Optional[bool]]":
    """Infer whether the script needs an NUI and/or a database.
    True/False when the text signals it either way, None when unknown.
    Explicit negations win over positive keywords — what a ban forbids is
    forbids_database's call — except that the newest requested change that
    says anything about a UI decides."""
    needs: "dict[str, Optional[bool]]" = {"nui": None, "database": None}
    if not text:
        return needs
    needs["nui"] = latest_nui_need(_CHANGES.split(text))
    if _DB_NO.search(text) or _DB_NO_WEAK.search(text):
        needs["database"] = False
    elif _DB_YES.search(text):
        needs["database"] = True
    return needs


def _asked(text: str, pattern: "re.Pattern[str]") -> bool:
    """Whether `pattern` matches somewhere no negation in its clause precedes."""
    for match in pattern.finditer(text):
        clause = _CLAUSE_BREAK.split(text[max(0, match.start() - 60):match.start()])[-1]
        if not _NEGATED_BEFORE.search(clause):
            return True
    return False


def forbids_database(text: str) -> bool:
    """Whether the text bans a database — what the validator refuses a build
    over, and what the build prompt's "No database needed" line states.

    detect_needs lets any negation win, which a plan defeats: it says where
    each piece of state lives, and a paid build was refused for using the
    oxmysql its plan listed next to "State: in memory per session". So an
    outright ban ("no database") holds unless the same text names the
    database to use ("ground drops: no persistence … Dependencies: qb-core,
    oxmysql"), and a weak one ("in memory", "config-only") unless anything
    there asks for storage at all. The newest requested change that says
    anything about storage decides."""
    for part in reversed(_CHANGES.split(text or "")):
        strong, weak = _DB_NO.search(part), _DB_NO_WEAK.search(part)
        named = _asked(part, _DB_NAMED)
        wanted = named or _asked(part, _DB_YES)
        if (strong and not named) or (weak and not wanted):
            return True
        if strong or weak or wanted:
            return False
    return False


# ─── Resource-type defaults (used to enrich vague prompts) ────────────────────

# keyword regex → (type, needs_nui, needs_database, default feature spec)
_RESOURCE_TYPES: "list[tuple[str, str, bool, bool, str]]" = [
    (r"\bgarage", "garage", True, True,
     "Store owned vehicles per player in the database (oxmysql), NUI list of stored "
     "vehicles with retrieve/store actions, configurable garage locations in config.lua, "
     "spawn retrieved vehicles at a safe nearby spot with the saved plate."),
    (r"\bdealership|\bvehicle ?shop|\bcar ?shop", "dealership", True, True,
     "NUI vehicle catalog with categories and prices from config.lua, test-drive flow, "
     "purchase deducts bank money and inserts the vehicle into the player's owned "
     "vehicles table, configurable showroom location."),
    (r"\bbank(ing)?\b|\batm\b", "banking", True, True,
     "NUI banking interface (balance, deposit, withdraw, transfer), transactions "
     "persisted in the database, configurable bank/ATM locations."),
    (r"\bhud\b|\bspeedometer|\bspeedo\b", "hud", True, False,
     "Lightweight NUI HUD updated from a client loop with a sensible wait "
     "(200-500ms), no database, config.lua toggles for each element, hidden in "
     "pause menu and when the player is not relevant (e.g. speedometer only in vehicle)."),
    (r"\bdispatch\b|\balert", "dispatch", False, False,
     "Server-side alert broadcast to players with the configured jobs, blip + "
     "notification on the receiving client, configurable alert types and job list in "
     "config.lua, no database."),
    (r"\binventory\b", "inventory", True, True,
     "NUI grid inventory with drag/drop, items persisted per player in the database, "
     "weight system, item use/give/drop events, config.lua item definitions."),
    (r"\bphone\b", "phone", True, True,
     "NUI phone with a home screen and core apps (messages, contacts, bank), data "
     "persisted per player in the database, phone item/keybind to open."),
    (r"\bdeath ?screen|\brespawn", "deathscreen", True, False,
     "NUI death overlay with respawn timer, distress signal to configured emergency "
     "jobs, configurable respawn hospitals and timer in config.lua, no database."),
    (r"\bhous(e|ing)\b|\bapartment", "housing", True, True,
     "Property purchase/rent persisted in the database, NUI property browser, "
     "door locks limited to owner, configurable properties in config.lua."),
    (r"\bshop\b|\bstore\b|\bmarket\b", "shop", True, False,
     "NUI shop menu with items and prices from config.lua, purchases charge the "
     "player and add inventory items, configurable shop locations with blips."),
    (r"\bfishing\b|\bhunting\b|\bmining\b|\bfarming\b", "activity-job", False, False,
     "Interaction-driven gathering loop with progress feedback, configurable zones, "
     "yields and sell prices in config.lua, sell point that pays cash, no database."),
    (r"\bclothing\b|\bwardrobe|\bappearance", "clothing", True, False,
     "NUI appearance menu with component/prop sliders, outfit save slots, "
     "configurable shop locations."),
]

_COMPILED_RESOURCE_TYPES = [
    (re.compile(pat, re.IGNORECASE), rtype, nui, db, spec)
    for pat, rtype, nui, db, spec in _RESOURCE_TYPES
]


def detect_resource_type(text: str) -> Optional["tuple[str, bool, bool, str]"]:
    """Return (type, needs_nui, needs_database, default_spec) for the first
    matching resource type, else None."""
    if not text:
        return None
    for pattern, rtype, nui, db, spec in _COMPILED_RESOURCE_TYPES:
        if pattern.search(text):
            return (rtype, nui, db, spec)
    return None


def is_vague(text: str) -> bool:
    """A description under 20 words doesn't carry enough spec to generate from."""
    return len((text or "").split()) < VAGUE_WORD_THRESHOLD


# ─── Main entry point ─────────────────────────────────────────────────────────

def preprocess_description(description: str, framework: str) -> dict:
    """Analyze a script description and return the resolved framework plus
    structured-prompt hint lines.

    A Bulgarian description is translated to English **first**, and every
    detector below then runs on the English text — otherwise a Cyrillic request
    would match no framework, resource-type or NUI/database keyword at all. The
    English text is returned as `description` and is what the caller must put in
    front of the model (see the design note in `bg_translate`).

    Returns::

        {
            "framework":          resolved framework string,
            "description":        English description to prompt with,
            "original_description": what the user actually typed,
            "translated":         bool — was it translated from Bulgarian,
            "detected_framework": detection result or None,
            "resource_type":      detected type or None,
            "needs_nui":          True | False | None,
            "needs_database":     True | False | None,
            "vague":              bool,
            "hints":              [lines to append to the structured prompt],
        }
    """
    original = description
    bg = to_english(description)
    description = bg["text"]

    detected = detect_framework(description)
    resolved = detected or (framework or "QBCore")

    needs = detect_needs(description)
    type_info = detect_resource_type(description)
    resource_type = type_info[0] if type_info else None

    # Keyword signals from the user's own words beat type-table defaults.
    if type_info:
        if needs["nui"] is None:
            needs["nui"] = type_info[1]
        if needs["database"] is None:
            needs["database"] = type_info[2]

    hints: "list[str]" = []
    vague = is_vague(description)

    if detected and framework and detected != framework:
        hints.append(
            f"The description references {detected}-specific APIs, so generate for "
            f"{detected} (overriding the selected {framework})."
        )

    if needs["nui"] is True:
        hints.append(
            "This resource needs an NUI: generate html/index.html, html/style.css and "
            "html/script.js, declare ui_page and files in fxmanifest.lua."
        )
    elif needs["nui"] is False:
        hints.append("No NUI needed — do not generate html/ files or declare ui_page.")

    if needs["database"] is True:
        hints.append(
            "This resource needs persistence: use oxmysql on the server, include a "
            "ready-to-import schema file (sql/install.sql) and reference it in a "
            "comment in fxmanifest.lua."
        )
    elif needs["database"] is False and forbids_database(description):
        hints.append("No database needed — keep all state in config.lua tables and memory.")

    if vague and type_info:
        if needs["nui"] != type_info[1] or needs["database"] != type_info[2]:
            # Canned specs bundle UI and storage assumptions. Do not inject
            # them when the user's requirements override either assumption.
            hints.append(
                f"The description is brief; build a complete {type_info[0]} resource "
                "respecting the UI and storage requirements above. Choose defaults "
                "only for details the user has not specified."
            )
        else:
            hints.append(
                f"The description is brief; build a complete {type_info[0]} resource with "
                f"these defaults: {type_info[3]}"
            )
    elif vague:
        hints.append(
            "The description is brief; choose sensible defaults for a small, complete, "
            "drop-in resource (config.lua for all tunables, notifications on every "
            "player-facing action) rather than asking questions."
        )

    if bg["translated"]:
        hints.append(
            "The user wrote this request in Bulgarian; the description below is "
            "its English translation. Every concrete value they gave "
            + (f"({', '.join(bg['preserved'][:12])}) " if bg["preserved"] else "")
            + "is carried over exactly — use those values verbatim. Write the code, "
            "comments, config keys and INSTALLATION notes in English."
        )

    return {
        "framework":            resolved,
        "description":          description,
        "original_description": original,
        "translated":           bg["translated"],
        "detected_framework": detected,
        "resource_type":      resource_type,
        "needs_nui":          needs["nui"],
        "needs_database":     needs["database"],
        "vague":              vague,
        "hints":              hints,
    }
