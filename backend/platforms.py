"""Which game a build is for, and what the model reads for it.

One build = one platform (ai/platforms/platforms.json). The user picks it, code
resolves it, and the model gets that platform's files only: a GTA VI build never
sees the FiveM prompts and a GTA V build never sees SixM's. Words in the request
never switch the platform; they can only stop the build with a mismatch, so the
user decides before anything is charged.

Pure: reads files under ai/, no model calls, no other I/O.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable, Optional

ROOT = Path(__file__).resolve().parent.parent
_DIR = ROOT / "ai" / "platforms"

GTA5 = "gta5-fivem"
GTA6 = "gta6-sixm"


class PlatformMismatch(ValueError):
    """The request or its files belong to another platform than the picked one."""

    def __init__(self, picked: str, found: str, why: str):
        self.picked, self.found, self.why = picked, found, why
        super().__init__(f"{why} is for {label(found)}, but {label(picked)} is selected. "
                         f"Switch the game or change the request. Nothing was charged.")


@lru_cache(maxsize=1)
def registry() -> dict:
    return json.loads((_DIR / "platforms.json").read_text(encoding="utf-8"))


def label(platform: str) -> str:
    return registry()["platforms"][platform]["label"]


def is_enabled(platform: str) -> bool:
    """On in the registry, or switched on by its environment flag."""
    entry = registry()["platforms"].get(platform)
    if entry is None:
        return False
    return bool(entry["enabled"]) or os.environ.get(entry.get("enabled_env") or "", "").strip() == "1"


def canonical(value: Optional[str], available: "Optional[Callable[[str], bool]]" = None) -> str:
    """The picked platform's key; empty = the default, so an old page keeps
    building for GTA V. Unknown or switched-off platforms are refused.
    `available(key)`: whether this caller may use a platform — is_enabled,
    which knows only the flag, unless the caller also knows the account
    (main._available_platforms: GTA VI is for admins)."""
    key = (value or "").strip().lower() or registry()["default"]
    if key not in registry()["platforms"]:
        raise ValueError("Unknown platform")
    if not (available or is_enabled)(key):
        raise ValueError(f"{label(key)} is not available")
    return key


# What names a platform outright. A framework is FiveM's by definition; "GTA 6
# style HUD" is a look, not a platform.
_GTA6_WORDS = re.compile(
    r"\bsix[- ]?m\b|\bmsix\b|\bresource\.toml\b|\b(?:gta|grand theft auto)[ -]?(?:6|vi)\b"
    r"(?![ -]*(?:style|styled|look|looking|inspired|like|themed?|vibes?)\b)", re.IGNORECASE)
_GTA5_WORDS = re.compile(
    r"\bfive[- ]?m\b|\bfxmanifest(?:\.lua)?\b|\bqb[- ]?core\b|\bqbox\b|\bqbx(?:_core)?\b|\bes_extended\b"
    r"|\bESX\b|\box_(?:lib|inventory|target)\b|\boxmysql\b|\b(?:gta|grand theft auto)[ -]?(?:5|v)\b",
    re.IGNORECASE)
# "port my ESX garage to SixM": the platform named after to/for/into wins.
_TARGET = r"\b(?:to|for|into)\s+(?:a\s+|the\s+|my\s+|our\s+)?"


# "a HUD like in GTA 6", "the car from GTA 5": a reference, not a platform.
_REFERENCE = re.compile(
    r"\b(?:like|as|from|inspired by|similar to|reminds? (?:me )?of)\s+(?:in\s+|the\s+|one\s+)*"
    r"(?:gta|grand theft auto)[ -]?(?:5|6|v|vi)\b", re.IGNORECASE)


def named_in(text: str) -> Optional[str]:
    """The one platform the words name, or None when they name none or both."""
    text = _REFERENCE.sub(" ", text or "")
    six, five = _GTA6_WORDS.search(text), _GTA5_WORDS.search(text)
    if six and five:
        to_six = re.search(_TARGET + f"(?:{_GTA6_WORDS.pattern})", text, re.IGNORECASE)
        to_five = re.search(_TARGET + f"(?:{_GTA5_WORDS.pattern})", text, re.IGNORECASE)
        if bool(to_six) == bool(to_five):
            return None
        return GTA6 if to_six else GTA5
    return GTA6 if six else GTA5 if five else None


_FIVEM_CODE = re.compile(
    r"\b(?:RegisterNetEvent|RegisterServerEvent|TriggerServerEvent|TriggerClientEvent|CreateThread|"
    r"SendNUIMessage|RegisterNUICallback|GetPlayerPed|PlayerPedId)\s*\(|\bexports\s*[\[.]")
_SIXM_CODE = re.compile(r"\bmsix\.[a-z_]+")


def of_files(files: "Iterable[dict]") -> Optional[str]:
    """The platform of uploaded or stored files: the manifest decides, then the code."""
    five = six = 0
    for f in files or []:
        name = (f.get("name") or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
        if name == "resource.toml":
            return GTA6
        if name in ("fxmanifest.lua", "__resource.lua"):
            return GTA5
        if name.endswith(".lua"):
            five += len(_FIVEM_CODE.findall(f.get("content") or ""))
            six += len(_SIXM_CODE.findall(f.get("content") or ""))
    return None if five == six else GTA6 if six > five else GTA5


def resolve(picked: Optional[str], text: str = "", files: "Iterable[dict]" = (),
            stored: Optional[str] = None, available: "Optional[Callable[[str], bool]]" = None) -> str:
    """The platform of this build. Call it before the hold.

    `stored`: the platform the conversation already has. It never changes inside
    a conversation, so an update can not mix two games. `available`: as in
    canonical()."""
    available = available or is_enabled
    platform = canonical(picked if (picked or "").strip() else stored, available)
    if stored and platform != stored:
        raise PlatformMismatch(platform, stored, "This chat")
    # A platform that is switched off — for everyone, or for this account — is
    # never suggested: every GTA V build then goes through exactly as it did
    # before this module, "GTA 6" in its words or not.
    if not any(available(key) for key in registry()["platforms"] if key != platform):
        return platform
    found = of_files(files)
    if found and found != platform and available(found):
        raise PlatformMismatch(platform, found, "This resource")
    named = named_in(text)
    if named and named != platform and available(named):
        raise PlatformMismatch(platform, named, "Your description")
    return platform


# What a GTA VI request is about -> the namespaces whose full entries it gets.
# The one-line index of every function is always there; this adds the argument
# types, the notes and an example for the ones the request will need.
_TOPICS = (
    (r"shop|store|sell|buy|market|kiosk|vendor", ("msix.shops", "msix.inventory", "msix.economy")),
    (r"money|cash|bank|pay|salar|wage|fine|fee|reward|price|cost|atm|tax|bet|casino|rob|heist|drug|deal",
     ("msix.economy",)),
    (r"item|inventor|craft|loot|use(?:able)?|stash|trunk", ("msix.inventory",)),
    (r"job|dut(?:y|ies)|deliver|courier|taxi|police|ambulance|ems|medic|mechanic|garbage|truck|fishing|mining|hunt",
     ("msix.economy", "msix.session", "msix.interact")),
    (r"car|vehicle|garage|truck|bike|taxi|impound|race|racing|dealer(?:ship)?", ("msix.vehicles",)),
    (r"house|home|apartment|propert|rent|motel", ("msix.property", "msix.instances")),
    (r"weather|time of day|snow|rain|density", ("msix.world",)),
    (r"npc|ped(?:estrian)?s?\b|dealer|clerk", ("msix.npcs", "msix.interact")),
    (r"heal|reviv|health|armou?r|hospital|ems|medic|damage|death|downed", ("msix.players",)),
    (r"wanted|cop|police|arrest", ("msix.combat",)),
    (r"cloth|outfit|appearance|skin|barber", ("msix.appearance", "msix.characters")),
    (r"character|identity|licen[cs]e", ("msix.characters",)),
    (r"discord|webhook|http|api\b|backend", ("msix.http",)),
    (r"sound|music|audio", ("msix.sound",)),
    (r"fly|flight|super ?power|hero", ("msix.powers",)),
    (r"hover ?bike", ("msix.hoverbike",)),
    (r"instance|dimension|routing bucket|interior", ("msix.instances",)),
    (r"press e|interact|prompt|near|at (?:a|the)|location|marker", ("msix.interact",)),
    (r"\bui\b|page|menu|hud|tablet|phone app|screen|panel|scoreboard|leaderboard|window|interface", ("msix.ui",)),
)
_ALWAYS = ("msix.commands", "msix.session", "msix.store")
MAX_TOPICS = 8


def topics_for(text: str) -> "tuple[str, ...]":
    """The namespaces a request gets in full, in a fixed order so equal picks
    share a cached prompt."""
    picked: "list[str]" = list(_ALWAYS)
    for pattern, spaces in _TOPICS:
        if re.search(rf"\b(?:{pattern})", text or "", re.IGNORECASE):
            picked += [s for s in spaces if s not in picked]
    return tuple(sorted(picked[:MAX_TOPICS]))


@lru_cache(maxsize=1)
def _catalogue() -> "tuple[dict, dict]":
    api = _DIR / GTA6 / "source" / "api"
    methods: "dict[str, list[dict]]" = {}
    for m in json.loads((api / "gameplay.json").read_text(encoding="utf-8"))["methods"]:
        methods.setdefault(".".join(m["name"].split(".")[:2]), []).append(m)
    spaces = {n["name"]: n for n in json.loads((api / "namespaces.json").read_text(encoding="utf-8"))["namespaces"]}
    return methods, spaces


@lru_cache(maxsize=64)
def topic_block(topics: "tuple[str, ...]") -> str:
    methods, spaces = _catalogue()
    out = ["# The functions this request is likely to need, in full"]
    for space in topics:
        info = spaces[space]
        out += ["", f"## {space}: {info['title']}", info["summary"]]
        for m in methods.get(space, []):
            args = "; ".join(f"{k}: {v}" for k, v in m["input"].items()) or "none"
            out.append(f"- `{m['name']}` ({m.get('args') or 'one table'}) {args}. Returns {m['returns']}")
        out += ["```lua", info["example"].rstrip(), "```"]
    return "\n".join(out) + "\n"


@lru_cache(maxsize=1)
def _gta6_base() -> str:
    folder = _DIR / GTA6
    return ((folder / "system.md").read_text(encoding="utf-8") + "\n"
            + (folder / "api_index.md").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def planner_prompt() -> str:
    """The system prompt of a GTA VI plan (the chat's free Plan step): its own
    short instructions and the one-line index of every function."""
    folder = _DIR / GTA6
    return ((folder / "planner.md").read_text(encoding="utf-8") + "\n"
            + (folder / "api_index.md").read_text(encoding="utf-8"))


def system_blocks(platform: str, text: str) -> "Optional[list[str]]":
    """The system prompt of a GTA VI build: [the same for every build, the topics
    of this one], each to be sent with its own cache breakpoint. None for GTA V:
    its caller keeps script_prompt.generation_system_prompt exactly as today."""
    if platform == GTA5:
        return None
    return [_gta6_base(), topic_block(topics_for(text))]
