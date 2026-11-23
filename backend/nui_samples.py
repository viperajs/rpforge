"""Sample values for what a resource fills in at run time (Design mode, 2026-11-23).

A HUD with health 0 shows an empty ring, a shop with no items an empty list,
and "Sample" where a page tests a flag shows the wrong state. Every value the
preview can't know (nui_lua leaves it unknown) is given one a player would see:

  1. what the page does with the field — `typeof d.x === 'string'`, a list it
     loops over, a flag it compares with true, a word it compares with, a
     number it does arithmetic on (PageUsage, read once per page);
  2. what the Lua says it is — the result of a comparison is a boolean,
     arithmetic a number (the unknown's own kind);
  3. the field's name — health 75, money 1000, speed 88, a street, a plate,
     a first name — in two or three distinct rows for a list;
  4. "Sample", the last resort.

An image field gets an inline SVG (never a URL: the preview has no network).
Pure.
"""
from __future__ import annotations

import base64
import re
from typing import Iterable, Optional, Sequence

# ─── how the page uses a field ────────────────────────────────────────────────

_MEMBER_RE = re.compile(r"(?:\?\.|\.)\s*([A-Za-z_$][\w$]*)|\[\s*(['\"])([A-Za-z_$][\w$]{0,63})\2\s*\]")
_LIST_AFTER_RE = re.compile(r"\s*(?:\?\.|\.)\s*(?:forEach|map|filter|reduce|some|every|find|findIndex|flatMap|"
                            r"slice|sort|push|concat|reverse|entries)\b|\s*\??\.?\[\s*\d")
_LENGTH_AFTER_RE = re.compile(r"\s*(?:\?\.|\.)\s*length\b")
_NUMBER_METHOD_RE = re.compile(r"\s*(?:\?\.|\.)\s*(?:toFixed|toPrecision)\b")
_STRING_METHOD_RE = re.compile(r"\s*(?:\?\.|\.)\s*(?:trim|toUpperCase|toLowerCase|split|replace|replaceAll|"
                               r"startsWith|endsWith|charAt|substring|substr|padStart|padEnd|localeCompare)\b")
_OBJECT_AFTER_RE = re.compile(r"(?:\?\.|\.)([A-Za-z_$][\w$]*)")
_BOOL_AFTER_RE = re.compile(r"\s*[!=]==?\s*(?:true|false)\b")
_STRING_AFTER_RE = re.compile(r"\s*[!=]==?\s*(['\"`])([^'\"`\\\n]{0,40})\1")
_NUMBER_AFTER_RE = re.compile(r"\s*(?:[-*/%](?![-=])|[<>]=?(?!=)|\+\s*\d|[!=]==?\s*-?\d|(?:\|\||\?\?)\s*-?\d)")
_STRING_DEFAULT_RE = re.compile(r"\s*(?:\|\||\?\?)\s*['\"`]")
_TRUTHY_AFTER_RE = re.compile(r"\s*(?:\?(?![.?])|&&|\|\|)")
_TYPEOF_AFTER_RE = re.compile(r"\s*[!=]==?\s*(['\"])(string|number|boolean|object)\1")

_TYPEOF_BEFORE_RE = re.compile(r"\btypeof\s*\(?\s*$")
_NOT_BEFORE_RE = re.compile(r"(?:^|[^!=\w$])!\s*$")
_IF_BEFORE_RE = re.compile(r"\b(?:if|while)\s*\(\s*$")
_OF_BEFORE_RE = re.compile(r"\bof\s+$")
_NUMBER_BEFORE_RE = re.compile(r"(?:\b(?:Number|parseInt|parseFloat|isNaN|Math\.\w+)\s*\(\s*|"
                               r"\bMath\.\w+\s*\([^();]{0,30},\s*|(?<![=>-])[-*/%]\s*|(?<![=>])[<>]=?\s*)$")
_BOOL_BEFORE_RE = re.compile(r"\b(?:true|false)\s*[!=]==?\s*$")
_STRING_BEFORE_RE = re.compile(r"(['\"`])([^'\"`\\\n]{0,40})\1\s*[!=]==?\s*$")
_OBJECT_CHARS = re.compile(r"[\w$.?\]\[]")

_STRING_METHODS = frozenset({"trim", "toUpperCase", "toLowerCase", "split", "replace", "replaceAll", "startsWith",
                             "endsWith", "charAt", "substring", "substr", "padStart", "padEnd", "localeCompare",
                             "toString", "includes", "indexOf", "match", "toLocaleString", "toFixed", "toPrecision",
                             "length", "forEach", "map", "filter", "reduce", "some", "every", "find", "findIndex",
                             "flatMap", "slice", "sort", "push", "concat", "reverse", "entries", "join", "keys",
                             "values", "call", "apply", "bind"})

MAX_PAGE_CHARS = 2_000_000
_MAX_LITERALS = 8


class PageUsage:
    """For each field name the page reads (`.name` or `['name']`), the kinds
    its uses say: 'list', 'length', 'object', 'bool', 'string', 'number',
    'truthy', and the string literals it is compared with. One pass over the
    page's scripts, with a few characters either side of each read."""

    def __init__(self, page_js: str = ""):
        self.kinds: "dict[str, set[str]]" = {}
        self.literals: "dict[str, list[str]]" = {}
        text = (page_js or "")[:MAX_PAGE_CHARS]
        for m in _MEMBER_RE.finditer(text):
            name = m.group(1) or m.group(3)
            if not name:
                continue
            after = text[m.end():m.end() + 80]
            start = m.start()
            while start > 0 and _OBJECT_CHARS.match(text[start - 1]) and m.start() - start < 120:
                start -= 1
            before = text[max(0, start - 40):start]
            self._read(name, after, before)

    def _add(self, name: str, kind: str) -> None:
        self.kinds.setdefault(name, set()).add(kind)

    def _read(self, name: str, after: str, before: str) -> None:
        if _LIST_AFTER_RE.match(after) or _OF_BEFORE_RE.search(before):
            self._add(name, "list")
        elif _LENGTH_AFTER_RE.match(after):
            self._add(name, "length")
        elif _NUMBER_METHOD_RE.match(after):
            self._add(name, "number")
        elif _STRING_METHOD_RE.match(after):
            self._add(name, "string")
        else:
            o = _OBJECT_AFTER_RE.match(after)
            if o and o.group(1) not in _STRING_METHODS:
                self._add(name, "object")
        if _TYPEOF_BEFORE_RE.search(before):
            t = _TYPEOF_AFTER_RE.match(after)
            if t:
                self._add(name, "typeof:" + {"string": "string", "number": "number", "boolean": "bool",
                                             "object": "object"}[t.group(2)])
                return
        if _BOOL_AFTER_RE.match(after) or _BOOL_BEFORE_RE.search(before):
            self._add(name, "bool")
        if _STRING_DEFAULT_RE.match(after):
            self._add(name, "string")
        lit = _STRING_AFTER_RE.match(after) or _STRING_BEFORE_RE.search(before)
        if lit:
            self._add(name, "string")
            seen = self.literals.setdefault(name, [])
            if lit.group(2) not in seen and len(seen) < _MAX_LITERALS:
                seen.append(lit.group(2))
        if _NUMBER_AFTER_RE.match(after) or _NUMBER_BEFORE_RE.search(before):
            self._add(name, "number")
        if _NOT_BEFORE_RE.search(before) or _TRUTHY_AFTER_RE.match(after) \
                or (_IF_BEFORE_RE.search(before) and after.lstrip().startswith(")")):
            self._add(name, "truthy")

    def of(self, name: str) -> "set[str]":
        return self.kinds.get(name, set())


# ─── values by name ───────────────────────────────────────────────────────────

def _svg(body: str) -> str:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">{body}</svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


# A neutral portrait: what an MDT or a phone contact shows for a photo.
PHOTO = _svg('<rect width="128" height="128" rx="10" fill="#3b404c"/><circle cx="64" cy="50" r="22" fill="#8d94a5"/>'
             '<path d="M20 120c4-28 22-42 44-42s40 14 44 42z" fill="#8d94a5"/>')

# A flag that shows something when it is on. The camelCase or snake_case
# prefix is matched case-sensitively: `inVehicle`, `is_open`, never
# `inventory` or `info`.
_FLAG_PREFIX = re.compile(r"^(?:is|has|can|show|should|enable|allow|in)(?:[A-Z]|_[a-z])")
_FLAG_WORDS = re.compile(r"^(?:on|loaded|visible|shown|open|"
                       r"opened|active|enabled|display|driving|driver|talking|speaking|engineon|engine_on|invehicle|"
                       r"in_vehicle|ready|online|alive|seatbelt|belt|cruise|radio|toggle|available|"
                       r"owned|success|ok|valid|connected|playing|running|focused|selected|checked|equipped|"
                       r"unlocked|onduty|on_duty|duty|signal|gps|lights|headlights|siren|harness|nos|stolen|"
                       r"wanted|flagged|impounded|insured|registered|paid|verified|vip|premium|new|unread)$",
                       re.IGNORECASE)


class _Flags:
    def match(self, name: str) -> bool:
        return bool(_FLAG_PREFIX.match(name) or _FLAG_WORDS.match(name))


FLAG_TRUE = _Flags()
FLAG_FALSE = re.compile(r"^(?:is|has)?_?(?:hidden|hide|dead|muted|mute|disabled|locked|paused|cuffed|handcuffed|"
                        r"jailed|downed|unconscious|knocked|blocked|banned|offline|closed|empty|stale|error|"
                        r"failed|bigmap|expanded|fullscreen|minimized|collapsed|busy|loading|editing|"
                        r"dragging)$", re.IGNORECASE)
IMAGE_NAME = re.compile(r"(?:^|_)(?:photo|avatar|picture|pic|portrait|mugshot|image|img|thumbnail|thumb)(?:url|_url|"
                        r"src)?$|^(?:photo|avatar|picture|portrait|mugshot|image|img|thumbnail)", re.IGNORECASE)
URL_NAME = re.compile(r"(?:^|_)(?:url|link|href|icon|logo|banner|background|bg)(?:url)?$|url$", re.IGNORECASE)
# Names that are a number whatever the page compares a field of that name with
# (an element's id, a menu's x).
_NUMBER_FIRST = re.compile(r"^(?:id|idx|index|slot|source|src|serverid|server_id|playerid|player_id|x|y|z|w|h|"
                           r"left|top|width|height)$|_id$|[a-z]Id$")

# (name pattern, the kind it is, three values) — first match wins, so the
# narrow names come before the broad ones.
_BY_NAME: "list[tuple[re.Pattern, str, tuple]]" = [(re.compile(p, re.IGNORECASE), k, v) for p, k, v in (
    (r"^(?:x|left)$", "number", (0.015, 0.2, 0.4)),
    (r"^(?:y|top)$", "number", (0.78, 0.3, 0.5)),
    (r"^(?:w|width)$", "number", (0.14, 0.2, 0.3)),
    (r"^(?:h|height)$", "number", (0.18, 0.2, 0.3)),
    (r"^(?:z)$", "number", (30.5, 28.1, 41.7)),
    (r"^(?:firstname|first_name|fname|givenname)$", "string", ("John", "Maria", "Alex")),
    (r"^(?:lastname|last_name|lname|surname|familyname)$", "string", ("Smith", "Garcia", "Novak")),
    (r"citizenid|citizen_id|^cid$|identifier|^license$|^licen[cs]e_?id$|^steam(?:_?id)?$|^owner$|^charid$", "string",
     ("ABC12345", "QWE67890", "LSP24680")),
    (r"^(?:scale|zoom|size_?mult|multiplier|ratio|opacity|alpha)$", "number", (1.0, 1.0, 1.0)),
    (r"max_?speed|speed_?max|top_?speed", "number", (240, 200, 280)),
    (r"^(?:speed|kmh|mph|velocity)$|speed$", "number", (88, 64, 120)),
    (r"rpm", "number", (0.6, 0.4, 0.8)),
    (r"^gear$", "number", (3, 2, 4)),
    (r"heading|bearing|direction|rotation|angle|compass", "number", (120, 45, 300)),
    (r"health|armou?r|hunger|thirst|stamina|fuel|oxygen|stress|percent|progress|engine|body|nitro|battery|"
     r"durability|quality|food|water|drunk|energy|sanity|shield|hp$|^ap$|^pct|pct$", "number", (75, 60, 90)),
    (r"money|cash|bank|price|balance|cost|total|salary|black|dirty|wallet|fee|fine|reward|payout|bet|wage|"
     r"income|debt|budget|funds|profit|value|worth|amount", "number", (1000, 2500, 750)),
    (r"^(?:id|index|idx|slot|source|src|serverid|server_id|playerid|player_id|number_id)$|_id$", "number",
     (1, 2, 3)),
    (r"count|qty|quantity|stock|items_?count", "number", (3, 1, 12)),
    (r"^(?:level|lvl|rank|tier|stage|step|round|wave|mode|modes|channel|frequency|freq|grade_level)$", "number",
     (2, 3, 1)),
    (r"weight", "number", (500, 250, 1000)),
    (r"capacity|max_?weight|maxweight|limit|max$|^max", "number", (100, 50, 200)),
    (r"^min$|^min_|min$", "number", (0, 0, 0)),
    (r"distance|range|radius", "number", (8, 15, 3)),
    (r"duration|delay|interval|timeout|(?:^|_)ms$", "number", (5000, 3000, 8000)),
    (r"^(?:hour|hours?_?of_?day|clock_?hours?)$", "number", (14, 9, 21)),
    (r"^(?:minute|clock_?minutes?)$", "number", (32, 5, 47)),
    (r"time|seconds|secs|minutes|timer|remaining|cooldown|countdown|left$", "number", (30, 45, 15)),
    (r"players|playercount|player_count|online_?count", "number", (64, 48, 32)),
    (r"(?:hours|days|weeks|months|years|points|credits|coins|tokens|kills|deaths|wins|losses|votes|likes|views|"
     r"stars|laps|lives|bullets|uses|xp|exp|experience|score)$", "number", (12, 5, 30)),
    (r"^(?:year|age)$", "number", (28, 35, 41)),
    (r"^(?:dob|birthdate|birth_date|birthday|dateofbirth|date_of_birth)$", "string",
     ("1990-04-12", "1985-11-03", "1998-07-21")),
    (r"plate", "string", ("46EEK572", "12ABC345", "LS4X3721")),
    (r"^(?:model|vehicle_?name|vehiclename|car|vehicle_model|vehlabel|veh_name|vehicle_?label|veh_?label)$",
     "string", ("Sultan", "Adder", "Blista")),
    (r"^(?:garage_?label|garage_?name)$", "string", ("Legion Square", "Pillbox Hill", "Sandy Shores")),
    (r"colou?r", "string", ("Black", "Red", "White")),
    (r"^(?:street|road|street_?name|streetname)$", "string", ("Vinewood Blvd", "Alta St", "Route 68")),
    (r"^(?:cross|crossing|cross_?street|crossroad|street2)$", "string", ("Alta St", "Power St", "Elgin Ave")),
    (r"^(?:area|zone|district|location|region|zone_?name|neighbou?rhood|city)$", "string",
     ("Downtown Vinewood", "Mission Row", "Sandy Shores")),
    (r"postal|postcode|zip", "string", ("7104", "8023", "1029")),
    (r"^(?:job|job_?name|jobname)$", "string", ("police", "ambulance", "mechanic")),
    (r"job_?label|joblabel|department|dept", "string", ("Police", "EMS", "Mechanic")),
    (r"^(?:grade|grade_?name|grade_?label|gradelabel|rank_?label|ranklabel|title_?label)$", "string",
     ("Officer", "Sergeant", "Chief")),
    (r"^(?:gang|gang_?name|gang_?label|crew|faction)$", "string", ("Ballas", "Vagos", "Families")),
    (r"officer|reporter|author|created_?by|served_?by|assigned_?to", "string",
     ("Officer J. Smith", "Officer M. Garcia", "Sgt. A. Novak")),
    (r"^(?:name|fullname|full_name|playername|player_name|charname|character|citizen_?name|owner_?name|"
     r"ownername|sender|from|contact|caller|target|involved)$", "string", ("John Smith", "Maria Garcia", "Alex Novak")),
    (r"phone|number|tel|mobile", "string", ("555-0142", "555-0199", "555-0123")),
    (r"e_?mail", "string", ("j.smith@lsmail.com", "m.garcia@lsmail.com", "a.novak@lsmail.com")),
    (r"^(?:item|item_?name|itemname|key|ingredient|weapon|ammo)$", "string", ("water", "bread", "phone")),
    (r"^(?:label|item_?label|itemlabel|display_?name|displayname)$", "string", ("Water", "Bread", "Phone")),
    (r"^(?:title|heading|header|subject|headline)$", "string", ("Store robbery", "Traffic stop", "Noise complaint")),
    (r"^(?:reason|charge|charges|crime|offen[cs]e|violation)$", "string", ("Armed robbery", "Speeding", "Trespassing")),
    (r"^licen[cs]es$", "string", ("Driver, Weapon", "Driver", "None")),
    (r"record|criminal", "string", ("Clean", "2 prior arrests", "Clean")),
    (r"^(?:message|msg|text|content|body|notification|notify|subtitle|caption)$", "string",
     ("Your vehicle has been stored.", "Payment received.", "Order is ready for pickup.")),
    (r"^(?:note|notes|info|details|desc|description|summary|comment|comments|remarks)$", "string",
     ("Picked up at the docks.", "Waiting at Mission Row.", "Left at the garage.")),
    (r"^(?:date|day|created|created_?at|updated_?at|timestamp|time_?stamp|when|datetime|served_?at)$", "string",
     ("2026-11-20 14:32", "2026-11-18 09:05", "2026-11-12 21:47")),
    (r"^(?:unit|units)$", "string", ("km/h", "km/h", "km/h")),
    (r"currency|prefix|symbol", "string", ("$", "$", "$")),
    (r"^(?:type|ntype|kind|category|variant|level_?name)$", "string", ("info", "success", "warning")),
    (r"^(?:status|state)$", "string", ("active", "pending", "closed")),
    (r"server_?name|servername|^server$|brand|company|business|shop_?name|store", "string",
     ("Los Santos RP", "Los Santos RP", "Los Santos RP")),
    (r"^(?:gender|sex)$", "string", ("Male", "Female", "Male")),
    (r"nationality|country", "string", ("American", "Mexican", "Czech")),
    (r"^(?:weather)$", "string", ("Clear", "Rain", "Fog")),
    (r"^(?:clock|hour_?minute|ingame_?time)$", "string", ("14:32", "09:05", "21:47")),
)]

_OBJECT_NAMES = re.compile(r"^(?:data|payload|info|player|config|cfg|options|opts|settings|prefs|state|stats|"
                           r"vehicle|veh|car|job|gang|meta|metadata|charinfo|character|account|accounts|mic|voice|"
                           r"location|coords|pos|position|minimap|layout|theme|locale|strings|labels|translations)$",
                           re.IGNORECASE)
_LIST_NAMES = re.compile(r"(?:list|items|entries|rows|results|records|logs|history|members|players|employees|"
                         r"vehicles|cars|contacts|messages|notifications|apps|options|choices|buttons|tabs|"
                         r"slots|orders|products|recipes|transactions|reports|warrants|citizens|bills|invoices|"
                         r"jobs|houses|properties|garages|zones|blips|markers|targets|weapons|skills|perks|"
                         r"achievements|quests|missions|tasks|lines|cards|categories)$", re.IGNORECASE)
_TEXT = ("Sample", "Sample", "Sample")
# Names whose value is one of a few words the page itself compares with.
_ENUM_NAMES = re.compile(r"^(?:n?type|kind|status|state|mode|category|variant|panel|view|tab|page|screen|section|"
                         r"app|action|step|stage|level_?name|theme|style|position|align|side|layout|shape|unit)$",
                         re.IGNORECASE)
# A list of things a player holds or buys, whose rows the Lua gets at run
# time (QBCore's PlayerData.items): three sample items, with the fields
# inventories and shops read.
_ITEM_LISTS = re.compile(r"^(?:items|inventory|inventory_?items|player_?items|playeritems|products|goods|stock|"
                         r"cart|basket|loot|hotbar|slots_?data|shop_?items|storeitems|shopitems|other_?items|otheritems|"
                         r"stash|trunk|glovebox|ingredients|recipes|rewards)$", re.IGNORECASE)
_ITEMS = (("water", "Water", 3, 1, 500, 25, "A bottle of water."), ("bread", "Bread", 2, 2, 250, 15, "Fresh bread."),
          ("phone", "Phone", 1, 3, 700, 450, "A smartphone."))


def sample_items() -> list:
    return [{"name": n, "label": l, "amount": a, "count": a, "quantity": a, "slot": s, "weight": w, "price": p,
             "image": f"{n}.png", "type": "item", "description": d, "info": {}}
            for n, l, a, s, w, p, d in _ITEMS]


# A plural (Tweets, Mails, applications): a list, never the text "Sample".
_PLURAL_RE = re.compile(r"^(?=\w{4,}$)\w*(?:[^su]s|ies)$", re.IGNORECASE)


# A time in milliseconds named in camelCase (`licenseRemainingMs`): matched
# case-sensitively, never `items`.
_CAMEL_MS = re.compile(r"[a-z0-9]M[sS]$")


_TIME_LEFT = re.compile(r"remain|left|expire|until|valid", re.IGNORECASE)


def _by_name(name: str) -> "Optional[tuple[str, tuple]]":
    if _CAMEL_MS.search(name):
        # Time left on something (a license, a rental): hours, so it never
        # runs out while the screen is looked at.
        return "number", ((7200000, 5400000, 3600000) if _TIME_LEFT.search(name) else (30000, 45000, 15000))
    for pattern, kind, values in _BY_NAME:
        if pattern.search(name):
            return kind, values
    return None


def _pick(values: Sequence, index: int):
    return values[index % len(values)] if values else None


def _flag(name: str, index: int) -> bool:
    primary = not FLAG_FALSE.match(name)
    return primary if index % 2 == 0 else not primary


def _number_for(name: str, index: int, parent: Optional[str] = None):
    found = _by_name(name)
    if found and found[0] == "number":
        return _pick(found[1], index)
    # A value keyed by what it counts (`counts.deer_meat`, `prices.water`):
    # the table's name says what it is.
    found = _by_name(parent) if parent else None
    if found and found[0] == "number":
        return _pick(found[1], index)
    return (50, 25, 75)[index % 3]


_NOTICE_RE = re.compile(r"notif|toast|alert", re.IGNORECASE)


def _text_for(name: str, parent: Optional[str], index: int, context: Optional[str] = None) -> str:
    low = name.lower()
    if context and _NOTICE_RE.search(context) and low in ("title", "heading", "header", "subject", "label"):
        return _pick(("Info", "Success", "Garage"), index)
    if context and not _NOTICE_RE.search(context) and low in ("message", "msg", "text", "content", "body"):
        return _pick(("Done.", "Saved.", "Updated."), index)
    if parent and re.search(r"job|department", parent, re.IGNORECASE):
        if low in ("label", "name_label", "title"):
            return _pick(("Police", "EMS", "Mechanic"), index)
        if low in ("name", "id"):
            return _pick(("police", "ambulance", "mechanic"), index)
        if low.startswith("grade") or low in ("rank", "position"):
            return _pick(("Officer", "Sergeant", "Chief"), index)
    if parent and re.search(r"mic|voice|radio", parent, re.IGNORECASE) and low in ("label", "mode_label", "name"):
        return _pick(("Normal", "Whisper", "Shout"), index)
    if parent and re.search(r"vehicle|veh|car|garage", parent, re.IGNORECASE) and low in ("label", "name"):
        return _pick(("Sultan", "Adder", "Blista"), index)
    found = _by_name(name)
    if found and found[0] == "string":
        return _pick(found[1], index)
    if found and found[0] == "number":
        return str(_pick(found[1], index))
    if _NUMBER_FIRST.search(name):
        # An id the Lua builds as text (`tweetId = 'T' .. n`).
        return str(_pick((1, 2, 3), index))
    return _pick(_TEXT, index)


def sample(path: "Sequence[str]", usage: Optional[PageUsage] = None, kind: Optional[str] = None,
           index: int = 0, context: Optional[str] = None):
    """A stand-in for the value at `path` (field names from the payload's
    top, e.g. ['vehicle', 'speed']) that the Lua fills at run time. `kind`
    is what the Lua itself says ('number', 'bool', 'string', 'table'), `index`
    the row it is in, so a list's rows differ; `context` the message's
    dispatch value or the callback's name (a notification's title is no
    report's)."""
    name = next((p for p in reversed(path) if p and not p.isdigit()), "") if path else ""
    parent = next((p for p in reversed(path[:-1]) if p and not p.isdigit()), None) if len(path) > 1 else None
    used = usage.of(name) if usage is not None and name else set()
    scalar = used & {"bool", "number", "string"}
    literals = usage.literals.get(name) if usage is not None else None
    if kind in (None, "string") and not used & {"list", "object", "number", "bool", "typeof:object",
                                                 "typeof:number", "typeof:bool"}:
        if IMAGE_NAME.search(name):
            return PHOTO
        if URL_NAME.search(name):
            return ""
    # 1. What the page tests it to be (`typeof d.gear === 'string'`).
    for typed in ("bool", "number", "string", "object"):
        if f"typeof:{typed}" in used:
            kind = {"bool": "bool", "number": "number", "string": "string", "object": "table"}[typed]
            break
    # 2. What the Lua says it is.
    if kind == "bool":
        return _flag(name, index)
    if kind == "number":
        return _number_for(name, index, parent)
    if kind == "table":
        if _ITEM_LISTS.match(name):
            return sample_items()
        return [] if _LIST_NAMES.search(name) or _PLURAL_RE.search(name) or "list" in used else {}
    if kind == "string":
        return _pick(literals, index) if literals and _ENUM_NAMES.match(name) else _text_for(name, parent, index, context)
    # 3. A value one of a few words the page compares it with (a status, a mode).
    if literals and _ENUM_NAMES.match(name):
        return _pick(literals, index)
    # 4. Its name, when the name says what it is: a page that reads another
    # object's `.name` as a list says nothing about this one. A plural can be
    # a count or a list (players online, the players in a scoreboard): one the
    # page loops over is a list.
    if "list" in used and not scalar and (_PLURAL_RE.search(name) or _LIST_NAMES.search(name)):
        return sample_items() if _ITEM_LISTS.match(name) else []
    if FLAG_TRUE.match(name) or FLAG_FALSE.match(name):
        return _flag(name, index)
    if _NUMBER_FIRST.search(name):
        return _number_for(name, index, parent)
    found = _by_name(name)
    if found:
        return _text_for(name, parent, index, context) if found[0] == "string" else _pick(found[1], index)
    if _ITEM_LISTS.match(name) and not used & {"bool", "number", "string"}:
        return sample_items()
    # 5. What the page does with it.
    if "bool" in used:
        return _flag(name, index)
    if literals:
        return _pick(literals, index)
    if "list" in used:
        return []
    if "object" in used and not scalar:
        return {}
    if "number" in used and "string" not in used:
        return _number_for(name, index, parent)
    if "string" in used:
        return _text_for(name, parent, index, context)
    # 6. What the name looks like.
    if "length" in used or _LIST_NAMES.search(name):
        return []
    if _OBJECT_NAMES.match(name):
        return {}
    if _PLURAL_RE.search(name):
        return []
    if "truthy" in used:
        return _flag(name, index)
    return _text_for(name, parent, index, context)


def sample_value(field: str, page_js: str = ""):
    """The stand-in for one top-level field (kept for older callers)."""
    return sample([field], PageUsage(page_js))
