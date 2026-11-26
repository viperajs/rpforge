"""Handling Tuner — reading, checking and editing a GTA V / FiveM handling.meta.

Pure: no I/O beyond one data file, no model call, nothing kept. Three jobs:

  read()   bytes → Document: the text as the file holds it (its encoding, BOM
           and line endings untouched), every <Item type="CHandlingData"> with
           the fields the tuner may edit and where each value sits in the text.
  check()  the free checks: XML that does not parse (with its line), duplicate
           or missing handlingName, values that are not numbers, values outside
           RANGES, fTractionCurveMin above fTractionCurveMax, and — with a
           vehicles.meta — every handlingId that matches no handlingName.
  apply()  new values written into the selected item by replacing only the
           text between the quotes of its value="" (or x/y/z) attributes, so
           comments, formatting and every other vehicle stay byte for byte.

The XML is parsed with defusedxml (no DTD, no entities). ElementTree keeps no
positions, so a small scanner finds every start tag in the text; the two are
laid side by side (same tags, in the same order) before anything is trusted.
Every loop here is linear in the file.

RANGES is the one range table: check() warns about a value outside it and the
tuner clamps the model's values to it (handling_tune.py). It was written for
cars and bikes and then widened wherever a stock vehicle sat outside it
(backend/tools/handling_corpus.py; data/handling_vanilla.json keeps the stock
envelope, tests/test_handling_meta.py holds the table to it). Aircraft, boats,
submarines and trailers use the same fields on other scales, so their values
are not judged and they are not tuned.
"""
from __future__ import annotations

import bisect
import difflib
import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple, Optional
from xml.etree.ElementTree import ParseError

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

MAX_HANDLING_BYTES = 300_000
MAX_VEHICLES_BYTES = 1_000_000
# What one answer lists at most; a file with more says so in `notes`.
MAX_ITEMS = 500
MAX_FINDINGS = 200
HANDLING_FILE = "handling.meta"
VEHICLES_FILE = "vehicles.meta"

# Top speed is never exact: fInitialDriveMaxFlatVel times this is roughly what a
# stock car reaches in km/h before drag, mass and gearing move it (ADDER: 160 in
# the file, about 193 km/h measured). Every figure made from it says "approx.".
APPROX_KMH_PER_FLAT_VEL = 1.2
KMH_PER_MPH = 1.609344

_DATA_PATH = Path(__file__).resolve().parent / "data" / "handling_vanilla.json"


class HandlingInputError(ValueError):
    """An upload that cannot be read at all (too large, empty, binary). The
    message is the user's; `code` the error key, `status` the HTTP status."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


class HandlingEditError(RuntimeError):
    """apply()/verify() could not produce a file that is the original plus the
    new values and nothing else. Never delivered."""


# ── the fields the tuner may edit ─────────────────────────────────────────────

class Field(NamedTuple):
    key: str      # "fMass", or "vecCentreOfMassOffset.x" for one part of a vector
    tag: str      # the element's name
    attr: str     # value | x | y | z
    lo: float
    hi: float
    label: str    # the diff table's name for it
    about: str    # one line for the model's reference table


def _f(key: str, lo: float, hi: float, label: str, about: str) -> Field:
    tag, _, attr = key.partition(".")
    return Field(key, tag, attr or "value", float(lo), float(hi), label, about)


# One row per editable value, in the order a handling.meta lists them. Each
# range is what the tuner works within; the comment names the stock vehicle
# that set a bound wider than the first draft (cars and bikes, game build 3570).
FIELDS: "tuple[Field, ...]" = (
    _f("fMass", 80, 60000, "Mass",                                    # RCBANDITO 85, RHINO 60000
       "Weight in kg. It decides who pushes whom in a collision; acceleration comes from fInitialDriveForce, "
       "not from mass. Road cars 900-2500, vans and trucks 3000-15000."),
    _f("fInitialDragCoeff", 1, 300, "Drag",                           # trains 1, BULLDOZE 300
       "Air drag. Higher lowers the top speed and slows the car more when off the throttle. Road cars 5-12, "
       "vans and trucks 10-30."),
    _f("vecCentreOfMassOffset.x", -1, 1, "Centre of mass, x",
       "Centre of mass shift to the right, in metres. Leave at 0 unless asked."),
    _f("vecCentreOfMassOffset.y", -2, 2, "Centre of mass, y",          # CERBERUS -1.5
       "Centre of mass shift forward (+) or back (-), in metres. Forward adds understeer, back adds oversteer. "
       "Steps of 0.05-0.2."),
    _f("vecCentreOfMassOffset.z", -1.5, 1.5, "Centre of mass, z",      # KHANJALI -0.95, trains 1.0
       "Centre of mass shift up (+) or down (-), in metres. Lower means less body roll and less rolling over. "
       "Steps of 0.05-0.2."),
    _f("vecInertiaMultiplier.x", 0.5, 3, "Inertia, pitch",
       "Resistance to pitching (nose up and down). Stock cars 1.0-1.6."),
    _f("vecInertiaMultiplier.y", 0.5, 3, "Inertia, roll",
       "Resistance to rolling side to side. Stock cars 1.0-2.0."),
    _f("vecInertiaMultiplier.z", 0.5, 10, "Inertia, yaw",              # BULLDOZE 10
       "Resistance to turning about the vertical axis. Higher is lazier to rotate and calmer in a slide. "
       "Stock cars 1.0-2.2."),
    _f("fDriveBiasFront", 0, 1, "Drive bias, front",
       "Share of drive going to the front wheels: 0 is rear-wheel drive, 1 is front-wheel drive, anything "
       "between is all-wheel drive (0.3 = 30% front)."),
    _f("fInitialDriveForce", 0.05, 1.0, "Drive force",                 # MOWER 0.05, POWERSURGE 0.82
       "Engine pull, the main acceleration value. Slow 0.15-0.25, sports 0.25-0.33, supers 0.33-0.45. "
       "A step of 0.02 is easy to feel."),
    _f("fDriveInertia", 0.1, 2.0, "Drive inertia",                     # BULLDOZE 0.1
       "How fast the engine gains and loses revs. 1.0 is normal; higher revs up quicker, lower is a heavy "
       "slow-revving engine."),
    _f("fClutchChangeRateScaleUpShift", 0.3, 13, "Upshift speed",      # BULLDOZE 0.3, OPENWHEEL1 13
       "Gear change speed going up. Road cars 1.5-4, sports and supers 5-9."),
    _f("fClutchChangeRateScaleDownShift", 0.3, 13, "Downshift speed",  # BULLDOZE 0.3, OPENWHEEL1 11
       "Gear change speed going down. Road cars 1.5-4, sports and supers 5-9."),
    _f("fInitialDriveMaxFlatVel", 10, 300, "Top speed setting",        # BULLDOZE 15, BANSHEE3 182.7
       "Top speed setting. The real top speed is approx. this x 1.2 in km/h (x 0.75 in mph), moved by drag, "
       "mass and gearing. Stock road cars 120-160."),
    _f("fBrakeForce", 0.1, 5.0, "Brake force",                         # trains 5.0, INDUCTOR 3.1
       "Braking strength. Road cars 0.4-0.8, sports and supers 0.8-1.2. Too high locks the wheels."),
    _f("fBrakeBiasFront", 0, 1, "Brake bias, front",
       "Share of braking done by the front wheels. Stock cars 0.5-0.7; lower lets the rear lock first."),
    _f("fHandBrakeForce", 0.1, 6.0, "Handbrake force",                 # FIXTER 6.0
       "Handbrake strength. Road cars 0.5-0.9, drift builds 1.0-1.5."),
    _f("fSteeringLock", 20, 85, "Steering lock",                       # DRIFTYOSEMITE 80.5
       "Largest steering angle in degrees. Road cars 35-42, drift builds 50-70. Higher turns tighter and is "
       "twitchier at speed."),
    _f("fTractionCurveMax", 0.5, 4.0, "Grip, peak",
       "Grip before the tyres let go. Road cars 2.0-2.6, supers 2.5-2.8, drift builds 1.5-2.0."),
    _f("fTractionCurveMin", 0.5, 4.0, "Grip, sliding",
       "Grip once the tyres are sliding. Never above fTractionCurveMax. A small gap to it forgives a slide, "
       "a big gap makes it hard to catch."),
    _f("fTractionCurveLateral", 5, 40, "Grip curve, lateral",          # trains 8, RHINO 35.5
       "Slip angle in degrees where cornering grip peaks. Stock cars 20-25. Lower is sharper, higher slides "
       "more progressively."),
    _f("fTractionSpringDeltaMax", 0, 0.5, "Tyre sidewall flex",        # speedo 0.5
       "How far the tyre sidewall flexes sideways, in metres. Stock cars 0.10-0.15."),
    _f("fLowSpeedTractionLossMult", 0, 2.5, "Wheelspin at low speed",  # SANCTUS 2.2
       "Wheelspin under power at low speed. 0 is none, 1 is normal, higher spins the tyres off the line."),
    _f("fTractionBiasFront", 0.01, 0.99, "Grip bias, front",
       "Front share of grip. 0.5 is even; lower gives the rear more grip (understeer), higher the front "
       "(oversteer). Stock cars 0.46-0.50; move in steps of 0.01."),
    _f("fTractionLossMult", 0, 2, "Grip loss off-road",                # jester 1.4
       "How much grip is lost on dirt, grass and sand. 1 is normal, lower holds on better off the road."),
    _f("fSuspensionForce", 0.4, 9, "Spring strength",                  # trains 0.4, ZOMBIEB 9
       "Spring stiffness. Soft and off-road 1.2-2.0, road cars 1.8-2.6, sports 2.5-3.5."),
    _f("fSuspensionCompDamp", 0.3, 8, "Damping, compression",          # BMX 8
       "Damping as the wheel moves up over a bump. Stock cars 1.0-2.0. Raise it with the spring strength."),
    _f("fSuspensionReboundDamp", 0.3, 11, "Damping, rebound",          # HAKUCHOU 10.8
       "Damping as the wheel comes back down. Stock cars 1.5-3.0, usually above the compression damping."),
    _f("fSuspensionUpperLimit", 0, 0.5, "Suspension travel, up",       # MONSTER 0.4
       "How far the wheels can move up, in metres. Road cars 0.08-0.15, off-road 0.2-0.3."),
    _f("fSuspensionLowerLimit", -0.5, 0, "Suspension travel, down",    # MONSTER3 -0.4
       "How far the wheels can drop, in metres, as a negative number. Road cars -0.10 to -0.15, off-road "
       "-0.2 to -0.3."),
    _f("fSuspensionRaise", -0.2, 0.3, "Ride height",                   # YOSEMITE 0.15
       "Ride height offset in metres: positive lifts the body, negative lowers it. Steps of 0.01-0.05."),
    _f("fSuspensionBiasFront", 0, 1, "Spring bias, front",
       "Front share of spring stiffness. 0.5 is even; higher stiffens the front."),
    _f("fAntiRollBarForce", 0, 3, "Anti-roll bar",                     # forklift 3
       "Anti-roll bar stiffness. 0 is none, stock cars 0.5-1.2. Higher means less body roll and sharper "
       "turn-in."),
    _f("fAntiRollBarBiasFront", 0, 1, "Anti-roll bias",
       "Front and rear split of the anti-roll bar. 0.5 is even; change it in small steps."),
    _f("fRollCentreHeightFront", -0.5, 1.2, "Roll centre, front",      # MULE4 0.85
       "Roll centre height at the front axle, in metres. Higher resists body roll and rolling over. Stock "
       "cars 0.1-0.5."),
    _f("fRollCentreHeightRear", -0.5, 1.2, "Roll centre, rear",        # MULE4 0.85
       "Roll centre height at the rear axle, in metres. Higher resists body roll and rolling over. Stock "
       "cars 0.1-0.5."),
    _f("fCollisionDamageMult", 0, 2, "Collision damage",
       "Damage taken in crashes. 1 is normal, lower is tougher."),
    _f("fWeaponDamageMult", 0, 4, "Weapon damage",                     # forklift 4
       "Damage taken from weapons. 1 is normal, lower is tougher."),
    _f("fDeformationDamageMult", 0, 2, "Deformation",
       "How much the body dents. 1 is normal, lower dents less."),
    _f("fEngineDamageMult", 0, 2.5, "Engine damage",                   # forklift 2.5
       "Damage the engine takes. 1 is normal, lower is tougher."),
)

FIELD_BY_KEY: "dict[str, Field]" = {f.key: f for f in FIELDS}
RANGES: "dict[str, tuple[float, float]]" = {f.key: (f.lo, f.hi) for f in FIELDS}
_FIELDS_BY_TAG: "dict[str, list[Field]]" = {}
for _field in FIELDS:
    _FIELDS_BY_TAG.setdefault(_field.tag, []).append(_field)

# (low key, high key): the low one may never end up above the high one.
PAIRS = (("fTractionCurveMin", "fTractionCurveMax"), ("fSuspensionLowerLimit", "fSuspensionUpperLimit"))

# What the tuner never touches, said where it matters (the prompt, the page).
NEVER_EDITED = ("handlingName", "nInitialDriveGears", "strModelFlags", "strHandlingFlags", "strDamageFlags",
                "AIHandling", "SubHandlingData")

# A vehicle's class, from the sub-handling data its item carries.
_SUB_CLASSES = {"CFlyingHandlingData": "aircraft", "CSeaPlaneHandlingData": "aircraft",
                "CBoatHandlingData": "boat", "CSubmarineHandlingData": "submarine",
                "CTrailerHandlingData": "trailer"}
TUNABLE_CLASSES = ("car", "bike")
_CLASS_WORDS = {"aircraft": "an aircraft", "boat": "a boat", "submarine": "a submarine", "trailer": "a trailer"}

# The root elements of the other .meta files people drop in by mistake.
_OTHER_META = {
    "CVehicleModelInfo__InitDataList": "vehicles.meta",
    "CVehicleModelInfoVarGlobal": "carvariations.meta",
    "CVehicleModelInfoVariation": "carvariations.meta",
    "CVehicleMetadataMgr": "vehiclelayouts.meta",
    "CHandlingDataMgr": "handling.meta",
    "SContentUnlocks": "contentunlocks.meta",
    "CWeaponInfoBlob": "weapons.meta",
}


@lru_cache(maxsize=1)
def vanilla() -> dict:
    """The base game's handling names and the envelope of its cars and bikes
    (data/handling_vanilla.json, written by tools/handling_corpus.py)."""
    with _DATA_PATH.open(encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=1)
def _vanilla_names() -> frozenset:
    return frozenset(n.lower() for n in vanilla()["names"])


# ── text ──────────────────────────────────────────────────────────────────────

class _Text(NamedTuple):
    text: str
    encoding: str      # the codec that turns `text` back into the file's bytes
    bom: bytes
    label: str         # what the page says the encoding is


_BINARY_HEADS = (b"PSIN", b"RSC7", b"RBF0", b"RPF7")
_UTF16_BOMS = ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"))


def _decode(data: bytes, what: str) -> _Text:
    """The file's text without losing a byte: UTF-8 (with or without a BOM),
    UTF-16 with a BOM, or — a file with bytes that are not UTF-8, usually a
    comment saved in a Windows code page — Latin-1, which maps every byte to
    one character and back."""
    if data[:4] in _BINARY_HEADS:
        raise HandlingInputError("binary", f"This {what} is a binary game file, not XML. Export it as XML with "
                                           "OpenIV or CodeWalker first.")
    if data.startswith(b"\xef\xbb\xbf"):
        try:
            return _Text(data[3:].decode("utf-8"), "utf-8", data[:3], "UTF-8 with BOM")
        except UnicodeDecodeError:
            pass
    for bom, codec in _UTF16_BOMS:
        if data.startswith(bom):
            try:
                return _Text(data[2:].decode(codec), codec, bom, "UTF-16")
            except UnicodeDecodeError:
                raise HandlingInputError("binary", f"This {what} could not be read as text. Save it as UTF-8.")
    if b"\x00" in data:
        raise HandlingInputError("binary", f"This {what} is not a text file (it holds NUL bytes). If it is "
                                           "UTF-16, save it as UTF-8; if it came straight out of an .rpf, export "
                                           "it as XML with OpenIV or CodeWalker.")
    try:
        return _Text(data.decode("utf-8"), "utf-8", b"", "UTF-8")
    except UnicodeDecodeError:
        return _Text(data.decode("latin-1"), "latin-1", b"", "not UTF-8 (kept byte for byte)")


_NEWLINE_RE = re.compile(r"\r\n|\r|\n")


class _Lines:
    """Offset → 1-based line, counting \\n, \\r\\n and a lone \\r as the XML parser does."""

    def __init__(self, text: str):
        self.starts = [0] + [m.end() for m in _NEWLINE_RE.finditer(text)]

    def of(self, offset: int) -> int:
        return bisect.bisect_right(self.starts, offset)


def _line_endings(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    kinds = [name for name, n in (("crlf", crlf), ("lf", lf), ("cr", cr)) if n]
    return kinds[0] if len(kinds) == 1 else ("mixed" if kinds else "none")


# ── the scanner: where every start tag and attribute value sits ──────────────

class _Tag(NamedTuple):
    name: str
    start: int                 # offset of its "<"
    attrs: dict                # attribute name → (start, end) of the text between its quotes


class _ScanError(ValueError):
    pass


_WS = " \t\r\n"
_NAME_RE = re.compile(r"[^\s/>=]+")


def _events(text: str):
    """Every tag of the text, in order: ("start", _Tag, self-closing) and
    ("end", name, offset). Comments, CDATA sections and processing
    instructions are stepped over whole. Written for a document that already
    parsed (every construct closed, no "<" inside an attribute value); on
    anything else it raises _ScanError where it stops making sense."""
    n = len(text)
    i = text.find("<")
    while i >= 0:
        if text.startswith("<!--", i):
            j = text.find("-->", i + 4)
            nxt = j + 3
        elif text.startswith("<![CDATA[", i):
            j = text.find("]]>", i + 9)
            nxt = j + 3
        elif text.startswith("<?", i):
            j = text.find("?>", i + 2)
            nxt = j + 2
        elif text.startswith("</", i):
            j = text.find(">", i + 2)
            nxt = j + 1
            if j >= 0:
                yield "end", text[i + 2:j].strip(), i
        elif text.startswith("<!", i):
            raise _ScanError("a declaration")
        else:
            m = _NAME_RE.match(text, i + 1)
            if m is None:
                raise _ScanError("a tag without a name")
            k = m.end()
            attrs = {}
            while True:
                while k < n and text[k] in _WS:
                    k += 1
                if k >= n:
                    raise _ScanError("an unfinished tag")
                c = text[k]
                if c == ">":
                    k += 1
                    break
                if c == "/":
                    k += 2
                    break
                a = _NAME_RE.match(text, k)
                if a is None:
                    raise _ScanError("an attribute without a name")
                k = a.end()
                while k < n and text[k] in _WS:
                    k += 1
                if k >= n or text[k] != "=":
                    raise _ScanError("an attribute without a value")
                k += 1
                while k < n and text[k] in _WS:
                    k += 1
                if k >= n or text[k] not in "\"'":
                    raise _ScanError("an attribute value without quotes")
                close = text.find(text[k], k + 1)
                if close < 0:
                    raise _ScanError("an unfinished attribute value")
                attrs[a.group()] = (k + 1, close)
                k = close + 1
            yield "start", _Tag(m.group(), i, attrs), c == "/"
            j, nxt = 0, k
        if j < 0:
            raise _ScanError("an unfinished construct")
        i = text.find("<", nxt)


def _scan(text: str) -> "list[_Tag]":
    """Every start tag of a document that parsed, in document order."""
    return [event[1] for event in _events(text) if event[0] == "start"]


def _mismatch(text: str) -> "Optional[tuple[str, str, int]]":
    """What a "mismatched tag" is about, at the first closing tag that names
    another tag than the one open: ("unclosed", name, offset) — the open tag
    that should have been closed first; the parser reports the closing tag,
    often dozens of lines below the line that needs the fix — or ("stray",
    name, offset) for a closing tag that closes nothing."""
    open_tags: "list[tuple[str, int]]" = []
    try:
        for event in _events(text):
            if event[0] == "start":
                if not event[2]:
                    open_tags.append((event[1].name, event[1].start))
            elif open_tags and open_tags[-1][0] == event[1]:
                open_tags.pop()
            elif any(name == event[1] for name, _ in open_tags):
                return ("unclosed", *open_tags[-1])
            else:
                return ("stray", event[1], event[2])
    except _ScanError:
        pass
    return None


_XML_HINTS = (
    ("mismatched tag", "A tag here closes a different tag than the one that is open. Check that every <Item> and "
                       "every field above this line is closed, in order."),
    ("not well-formed", "There is a character XML does not allow here: often a stray <, a bare & or a missing quote."),
    ("unclosed token", "A tag or a quoted value that starts here is never finished."),
    ("no element found", "The file is empty, or it ends before its tags are closed."),
    ("junk after document element", "There is content after the closing tag of the root element. A .meta file has "
                                    "one root element."),
    ("duplicate attribute", "A tag here has the same attribute twice."),
    ("undefined entity", "An & here is not a valid XML entity. Write &amp; or remove it."),
    ("unclosed CDATA", "A CDATA section that starts here is never closed."),
)


# The free checks: id → (severity, what the page calls it). An error means the
# file, an item or a value does not do what its owner expects; a warning is
# worth a look; a note is information and is never counted. The page lists the
# same ids (frontend-react/src/lib/handling.ts CHECKS; tests keep them equal).
# handling-id-unmatched is an error when an item here is used by no vehicle —
# the two names were meant to be one — and a warning when every item is used.
RULES = {
    "xml-error": ("error", "XML that does not parse"),
    "xml-unsupported": ("error", "XML a .meta file does not use"),
    "not-handling-meta": ("error", "Not a handling.meta"),
    "no-items": ("error", "No vehicle in the file"),
    "handling-name-missing": ("error", "Item without a handlingName"),
    "handling-name-duplicate": ("error", "handlingName used more than once"),
    "value-missing": ("error", "Field without a value"),
    "value-not-number": ("error", "Value that is not a number"),
    "field-duplicate": ("warning", "Field listed twice in one item"),
    "value-out-of-range": ("warning", "Value outside the range stock vehicles use"),
    "traction-min-above-max": ("warning", "Sliding grip above peak grip"),
    "suspension-limits-crossed": ("warning", "Suspension limits the wrong way round"),
    "not-vehicles-meta": ("error", "Second file is not a vehicles.meta"),
    "handling-id-unmatched": ("error", "handlingId with no matching handlingName"),
    "handling-unused": ("warning", "Handling that no vehicle uses"),
    "handling-id-base-game": ("note", "Vehicle on a base game handling"),
}


def _finding(rule: str, severity: str, message: str, fix: str, *, file: str = HANDLING_FILE,
             line: Optional[int] = None, item: Optional[str] = None, field_key: Optional[str] = None) -> dict:
    if rule not in RULES:
        raise KeyError(rule)
    return {"rule": rule, "severity": severity, "file": file, "line": line, "item": item, "field": field_key,
            "message": message, "fix": fix}


class _Parsed(NamedTuple):
    root: object                # the ElementTree root
    tag_of: dict                # id(element) → its _Tag
    lines: _Lines


_LATE_DECLARATION_RE = re.compile(r"\s+<\?xml\b[^>]*\?>")
_NOT_NEWLINE_RE = re.compile(r"[^\r\n]")
_TAG_STOP_RE = re.compile(r"[>\"']")


def _blank(text: str) -> str:
    return _NOT_NEWLINE_RE.sub(" ", text)


def _for_parser(text: str) -> str:
    """The text the strict parser is given. Two things hand-edited .meta files
    are full of are refused by strict XML and read by the game, so they are
    blanked — same length, same line breaks, every position unchanged:

      - the body of every comment (a "<!-- ----- brakes ----- -->" divider: a
        double hyphen inside a comment is not allowed),
      - an <?xml ...?> line with blank space before it (it only names an
        encoding, which _decode has settled by then).

    One pass over the file's constructs; where one is never closed the rest is
    left as it is, for the parser to report."""
    out = []
    copied = 0
    i = text.find("<")
    while i >= 0:
        if text.startswith("<!--", i):
            j = text.find("-->", i + 4)
            if j < 0:
                break
            out += (text[copied:i + 4], _blank(text[i + 4:j]))
            copied = j
            nxt = j + 3
        elif text.startswith("<![CDATA[", i):
            j = text.find("]]>", i + 9)
            if j < 0:
                break
            nxt = j + 3
        elif text.startswith("<?", i):
            j = text.find("?>", i + 2)
            if j < 0:
                break
            nxt = j + 2
        else:  # a tag ends at the first ">" outside its quoted values
            nxt = i + 1
            while nxt >= 0:
                m = _TAG_STOP_RE.search(text, nxt)
                if m is None:
                    nxt = -1
                elif m.group() == ">":
                    nxt = m.end()
                    break
                else:
                    close = text.find(m.group(), m.end())
                    nxt = close + 1 if close >= 0 else -1
            if nxt < 0:
                break
        i = text.find("<", nxt)
    out.append(text[copied:])
    source = "".join(out)
    late = _LATE_DECLARATION_RE.match(source)
    return source if late is None else _blank(late.group()) + source[late.end():]


def _parse(text: str, file: str) -> "tuple[Optional[_Parsed], Optional[dict]]":
    """(parsed, None), or (None, the finding that says why the file is not usable XML)."""
    try:
        root = SafeET.fromstring(_for_parser(text), forbid_dtd=True)
    except ParseError as e:
        line, column = getattr(e, "position", (None, None))
        reason = str(e).split(": line")[0]
        hint = next((h for key, h in _XML_HINTS if key in reason),
                    "Open the file at this line and compare it with a working .meta file.")
        found = _mismatch(text) if "mismatched tag" in reason else None
        if found is not None:
            kind, name, offset = found
            at, name = _Lines(text).of(offset), _short(name)
            if kind == "unclosed":
                return None, _finding(
                    "xml-error", "error",
                    f"This file is not valid XML: <{name}> on line {at} is never closed (the parser noticed at "
                    f"line {line}).",
                    f"Close it on line {at}: a field ends with \" />\", and a block such as <Item> needs its own "
                    f"</{name}> line.", file=file, line=at)
            return None, _finding(
                "xml-error", "error",
                f"This file is not valid XML: </{name}> on line {at} closes a tag that is not open.",
                f"Delete that </{name}>, or add the <{name}> it belongs to.", file=file, line=at)
        where = f" at line {line}, column {column}" if line else ""
        return None, _finding("xml-error", "error", f"This file is not valid XML: {reason}{where}.", hint,
                              file=file, line=line)
    except DefusedXmlException:
        return None, _finding("xml-error", "error", "This file declares a DOCTYPE or an entity. A .meta file has "
                              "neither, and this tool does not read them.",
                              "Remove the <!DOCTYPE ...> or <!ENTITY ...> declaration.", file=file, line=1)
    except (ValueError, RecursionError) as e:  # an input the parser itself refuses
        return None, _finding("xml-error", "error", f"This file could not be read as XML ({type(e).__name__}).",
                              "Compare it with a working .meta file.", file=file)
    try:
        tags = _scan(text)
    except _ScanError:
        tags = []
    elements = list(root.iter())
    if len(tags) != len(elements) or any(t.name != el.tag or set(t.attrs) != set(el.attrib)
                                         for t, el in zip(tags, elements)):
        return None, _finding("xml-unsupported", "error", "This file is valid XML, but it uses something a .meta "
                              "file does not (namespaces, for example), so its values cannot be located.",
                              "Compare it with a working .meta file.", file=file)
    return _Parsed(root, {id(el): t for el, t in zip(elements, tags)}, _Lines(text)), None


# ── the document ──────────────────────────────────────────────────────────────

class Value(NamedTuple):
    raw: str        # the text between the quotes, as the file has it
    number: float
    start: int
    end: int
    line: int


@dataclass
class Item:
    index: int
    name: str
    line: int
    klass: str
    values: "dict[str, Value]" = field(default_factory=dict)
    gears: Optional[int] = None

    @property
    def tunable(self) -> bool:
        return self.klass in TUNABLE_CLASSES


@dataclass
class Document:
    text: str
    encoding: str
    bom: bytes
    label: str
    size: int
    items: "list[Item]" = field(default_factory=list)
    findings: "list[dict]" = field(default_factory=list)
    # The finding that stopped the read (XML that does not parse, not a
    # handling.meta): the file has no items to check or tune then.
    problem: Optional[dict] = None

    def encode(self, text: str) -> bytes:
        return self.bom + text.encode(self.encoding)


_NUMBER_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[fF]?\Z")


def parse_number(raw: str) -> Optional[float]:
    """A value as the game reads it: a plain decimal number, with the trailing
    f some stock files carry. None for anything else (a comma, a word, an
    entity, an empty value)."""
    raw = raw.strip()
    if not _NUMBER_RE.match(raw):
        return None
    try:
        number = float(raw.rstrip("fF"))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _klass(item_el) -> str:
    sub = item_el.find("SubHandlingData")
    types = [x.get("type") for x in sub] if sub is not None else []
    for t in types:
        if t in _SUB_CLASSES:
            return _SUB_CLASSES[t]
    return "bike" if "CBikeHandlingData" in types else "car"


def _too_large(what: str, size: int, cap: int) -> HandlingInputError:
    return HandlingInputError("too_large", f"This {what} is {_kb(size)}; the limit is {_kb(cap)}.", status=413)


def _kb(size: int) -> str:
    """Rounded up, so a size over a cap never reads as the cap."""
    return f"{-(-size // 1000):,} KB"


def read(data: bytes, max_bytes: Optional[int] = MAX_HANDLING_BYTES) -> Document:
    """The handling.meta in `data`. Raises HandlingInputError for a file that
    cannot be read at all; XML that does not parse, or a file that is not a
    handling.meta, comes back as a Document with a `problem` and no items."""
    if max_bytes is not None and len(data) > max_bytes:
        raise _too_large(HANDLING_FILE, len(data), max_bytes)
    if not data.strip():
        raise HandlingInputError("empty", "This handling.meta is empty.")
    decoded = _decode(data, HANDLING_FILE)
    doc = Document(decoded.text, decoded.encoding, decoded.bom, decoded.label, len(data))
    parsed, doc.problem = _parse(doc.text, HANDLING_FILE)
    if parsed is None:
        return doc
    root = parsed.root
    container = root.find("HandlingData") if root.tag == "CHandlingDataMgr" else None
    if container is None:
        other = _OTHER_META.get(root.tag)
        if root.tag == "CHandlingDataMgr":
            message = "This file has a <CHandlingDataMgr> root but no <HandlingData> list inside it."
        elif other:
            message = f"This is a {other} (its root element is <{_short(root.tag)}>), not a handling.meta."
        else:
            message = (f"This is not a handling.meta: its root element is <{_short(root.tag)}>, and a handling.meta "
                       "starts with <CHandlingDataMgr>.")
        doc.problem = _finding("not-handling-meta", "error", message,
                               "Upload the handling.meta of the vehicle resource: the file whose items are "
                               "<Item type=\"CHandlingData\">.", line=1)
        return doc
    elements = [el for el in container if el.tag == "Item"]
    if not elements:
        doc.problem = _finding("no-items", "error", "This handling.meta has no <Item type=\"CHandlingData\"> in "
                               "its <HandlingData> list, so it changes no vehicle.",
                               "Add the vehicle's handling item, or upload the file that has it.",
                               line=parsed.lines.of(parsed.tag_of[id(container)].start))
        return doc
    for index, el in enumerate(elements):
        doc.items.append(_read_item(doc, parsed, index, el))
    _name_findings(doc)
    return doc


def _short(tag: str) -> str:
    return tag if len(tag) <= 60 else tag[:57] + "..."


def _read_item(doc: Document, parsed: _Parsed, index: int, el) -> Item:
    line = parsed.lines.of(parsed.tag_of[id(el)].start)
    name = (el.findtext("handlingName") or "").strip()
    item = Item(index, name, line, _klass(el))
    shown = name or f"the item at line {line}"
    by_tag: "dict[str, list]" = {}
    for child in el:
        if child.tag in _FIELDS_BY_TAG or child.tag == "nInitialDriveGears":
            by_tag.setdefault(child.tag, []).append(child)
    gears = by_tag.pop("nInitialDriveGears", [])
    if len(gears) == 1:
        number = parse_number(gears[0].get("value") or "")
        if number is not None and number == int(number):
            item.gears = int(number)
    for tag, children in by_tag.items():
        first_line = parsed.lines.of(parsed.tag_of[id(children[0])].start)
        if len(children) > 1:
            where = ", ".join(str(parsed.lines.of(parsed.tag_of[id(c)].start)) for c in children[:6])
            doc.findings.append(_finding(
                "field-duplicate", "warning",
                f"{shown} has <{tag}> {len(children)} times (lines {where}). Only one of them takes effect.",
                f"Keep one <{tag}> line in the item and delete the others.", line=first_line, item=name,
                field_key=tag))
            continue
        child, tag_at = children[0], parsed.tag_of[id(children[0])]
        for f in _FIELDS_BY_TAG[tag]:
            span = tag_at.attrs.get(f.attr)
            if span is None:
                doc.findings.append(_finding(
                    "value-missing", "error",
                    f"<{tag}> of {shown} has no {f.attr}=\"...\" attribute, so the game reads no value for it.",
                    f"Write it as <{tag} {_attr_example(f)} />.", line=first_line, item=name, field_key=f.key))
                continue
            raw = doc.text[span[0]:span[1]]
            number = parse_number(raw)
            if number is None or child.get(f.attr) != raw:
                doc.findings.append(_finding(
                    "value-not-number", "error",
                    f"{f.key} of {shown} is \"{_clip(raw)}\", which is not a number.",
                    "Write a plain number with a dot for decimals, for example " + _attr_example(f) + ".",
                    line=first_line, item=name, field_key=f.key))
                continue
            item.values[f.key] = Value(raw, number, span[0], span[1], first_line)
    return item


def _attr_example(f: Field) -> str:
    return 'x="0.0" y="0.0" z="0.0"' if f.attr != "value" else 'value="1.0"'


def _clip(text: str, limit: int = 40) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _name_findings(doc: Document) -> None:
    seen: "dict[str, list[Item]]" = {}
    for item in doc.items:
        if not item.name:
            doc.findings.append(_finding(
                "handling-name-missing", "error",
                f"The item at line {item.line} has no <handlingName>, so no vehicle can use it.",
                "Add <handlingName>NAME</handlingName> as the item's first line, with the name vehicles.meta "
                "uses as handlingId.", line=item.line))
            continue
        seen.setdefault(item.name.lower(), []).append(item)
    for same in seen.values():
        if len(same) > 1:
            lines = ", ".join(str(i.line) for i in same[:8])
            doc.findings.append(_finding(
                "handling-name-duplicate", "error",
                f"handlingName {same[0].name} is used by {len(same)} items (lines {lines}). The game keeps one of "
                "them, so edits to the others do nothing.",
                "Delete the copies you do not want, or give each its own handlingName.", line=same[1].line,
                item=same[0].name))


def duplicates(doc: Document, name: str) -> "list[Item]":
    """Every item named `name` (handling names are compared without case, as
    the game hashes them)."""
    key = name.strip().lower()
    return [i for i in doc.items if i.name and i.name.lower() == key]


# ── the free checks ───────────────────────────────────────────────────────────

def _fmt(number: float) -> str:
    """A number for a sentence: no trailing zeros (2.5, 60000, -0.11)."""
    text = f"{number:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _value_findings(doc: Document) -> "list[dict]":
    out = []
    for item in doc.items:
        if not item.tunable:
            continue
        shown = item.name or f"the item at line {item.line}"
        for key, value in item.values.items():
            lo, hi = RANGES[key]
            if value.number < lo or value.number > hi:
                out.append(_finding(
                    "value-out-of-range", "warning",
                    f"{key} of {shown} is {_fmt(value.number)}. Stock cars and bikes stay between {_fmt(lo)} and "
                    f"{_fmt(hi)}.",
                    "Check it for a typo (a missing dot, an extra digit). If it is meant, leave it.",
                    line=value.line, item=item.name, field_key=key))
        for low, high in PAIRS:
            a, b = item.values.get(low), item.values.get(high)
            if a is None or b is None or a.number <= b.number:
                continue
            if low == "fTractionCurveMin":
                out.append(_finding(
                    "traction-min-above-max", "warning",
                    f"fTractionCurveMin of {shown} is {_fmt(a.number)}, above its fTractionCurveMax of "
                    f"{_fmt(b.number)}. Max is the grip before the tyres slide and Min the grip while they slide, "
                    "so this car grips more sliding than not.",
                    "Swap the two values, or lower fTractionCurveMin to fTractionCurveMax or below.",
                    line=a.line, item=item.name, field_key=low))
            else:
                out.append(_finding(
                    "suspension-limits-crossed", "warning",
                    f"fSuspensionLowerLimit of {shown} is {_fmt(a.number)}, above its fSuspensionUpperLimit of "
                    f"{_fmt(b.number)}, which leaves the wheels no travel.",
                    "The lower limit is a negative number (how far the wheel drops) and the upper limit a "
                    "positive one.", line=a.line, item=item.name, field_key=low))
    return out


def read_vehicles(data: bytes, max_bytes: Optional[int] = MAX_VEHICLES_BYTES) -> "tuple[list[dict], Optional[dict]]":
    """([{model, handling_id, line}], None) for a vehicles.meta, or ([], the
    finding that says why it could not be used)."""
    if max_bytes is not None and len(data) > max_bytes:
        raise _too_large(VEHICLES_FILE, len(data), max_bytes)
    if not data.strip():
        raise HandlingInputError("empty", "This vehicles.meta is empty.")
    text = _decode(data, VEHICLES_FILE).text
    parsed, problem = _parse(text, VEHICLES_FILE)
    if parsed is None:
        return [], problem
    root = parsed.root
    container = root.find("InitDatas") if root.tag == "CVehicleModelInfo__InitDataList" else None
    if container is None:
        other = _OTHER_META.get(root.tag)
        what = f"a {other}" if other and other != VEHICLES_FILE else f"a file whose root element is <{_short(root.tag)}>"
        return [], _finding(
            "not-vehicles-meta", "error",
            f"The second file is {what}, not a vehicles.meta with an <InitDatas> list.",
            "Upload the vehicles.meta of the same resource, or leave this box empty.", file=VEHICLES_FILE, line=1)
    models = []
    for el in container:
        if el.tag != "Item":
            continue
        hid = el.find("handlingId")
        if hid is None or not (hid.text or "").strip():
            continue
        models.append({"model": (el.findtext("modelName") or "").strip() or "(no modelName)",
                       "handling_id": hid.text.strip(), "line": parsed.lines.of(parsed.tag_of[id(hid)].start)})
    return models, None


_SUGGEST_MAX = 40


def _link_findings(doc: Document, models: "list[dict]") -> "tuple[list[dict], dict[str, list[str]]]":
    """What ties the two files together: a vehicle whose handlingId names no
    item here — the usual reason an edit "does nothing" — and an item here
    that no vehicle uses. Base game names are known (data/handling_vanilla.json):
    a vehicle may reuse a stock handling, and an item may replace one."""
    here = {i.name.lower() for i in doc.items if i.name}
    stock = _vanilla_names()
    used: "dict[str, list[str]]" = {}
    for m in models:
        if m["handling_id"].lower() in here:
            used.setdefault(m["handling_id"].lower(), []).append(m["model"])
    # Items no vehicle uses (one that replaces a base game handling needs none).
    orphans = [i for i in doc.items if i.name and i.name.lower() not in used and i.name.lower() not in stock]
    orphan_names = {i.name.lower(): i.name for i in orphans}
    suggested = 0
    out = []
    for m in models:
        key, model, hid = m["handling_id"].lower(), m["model"], m["handling_id"]
        if key in here:
            continue
        if key in stock:
            out.append(_finding(
                "handling-id-base-game", "note",
                f"{model} uses the base game's {hid} handling, which is not in this file. Nothing here changes "
                f"how {model} drives.",
                f"To tune {model}, add an item with its own handlingName here and use that name as its "
                "handlingId.", file=VEHICLES_FILE, line=m["line"], item=hid))
            continue
        message = (f"{model} has handlingId {hid}, but no item in this handling.meta has that handlingName, so "
                   f"edits here do nothing for {model}.")
        fix = ("Make the vehicle's <handlingId> in vehicles.meta and the item's <handlingName> in handling.meta "
               "the same name.")
        # With an item here that nothing uses, the two names were meant to be
        # one. With none, the handling may live in another file.
        if orphans:
            near = orphans[0].name if len(orphans) == 1 else None
            # Name the closest unused item — for a pack small enough to compare (kept linear in the upload).
            if near is None and len(orphans) <= _SUGGEST_MAX and suggested < _SUGGEST_MAX:
                suggested += 1
                close = difflib.get_close_matches(key, list(orphan_names), n=1, cutoff=0.5)
                near = orphan_names[close[0]] if close else None
            if near:
                message += f" This file has {near}, which no vehicle uses."
                fix = (f"If {near} is meant for {model}, set its <handlingId> to {near} (or rename the item to "
                       f"{hid}).")
        else:
            message += f" If {hid} is defined in another handling file, this is fine."
        out.append(_finding("handling-id-unmatched", "error" if orphans else "warning", message, fix,
                            file=VEHICLES_FILE, line=m["line"], item=hid))
    for item in orphans:
        out.append(_finding(
            "handling-unused", "warning",
            f"No vehicle in this vehicles.meta uses {item.name}, so this item changes nothing for them.",
            f"Set the <handlingId> of the vehicle it is for to {item.name}.", line=item.line, item=item.name))
    return out, used


_SEVERITY_ORDER = {"error": 0, "warning": 1, "note": 2}


def approx_top_speed_kmh(flat_vel: float) -> int:
    return int(round(flat_vel * APPROX_KMH_PER_FLAT_VEL))


def drivetrain(bias_front: float) -> str:
    return "RWD" if bias_front <= 0 else "FWD" if bias_front >= 1 else "AWD"


def why_not_tunable(doc: Document, item: Item) -> Optional[str]:
    """Why the tuner will not take this item, or None when it will."""
    if not item.name:
        return "It has no handlingName."
    if len(duplicates(doc, item.name)) > 1:
        return "Its handlingName is used by more than one item. Remove the duplicates first."
    if not item.tunable:
        return f"It is {_CLASS_WORDS[item.klass]}. The tuner works on cars and bikes."
    if not item.values:
        return "It has none of the values the tuner edits."
    return None


def _item_summary(doc: Document, item: Item, used: "Optional[dict]") -> dict:
    flat, bias = item.values.get("fInitialDriveMaxFlatVel"), item.values.get("fDriveBiasFront")
    why = why_not_tunable(doc, item)
    return {
        "name": item.name,
        "line": item.line,
        "class": item.klass,
        "tunable": why is None,
        "why_not": why,
        "editable": len(item.values),
        "gears": item.gears,
        "drivetrain": drivetrain(bias.number) if bias else None,
        "approx_top_speed_kmh": approx_top_speed_kmh(flat.number) if flat and item.tunable else None,
        "models": (used.get(item.name.lower(), []) if item.name else []) if used is not None else None,
    }


def check(handling: bytes, vehicles: Optional[bytes] = None, *,
          max_bytes: Optional[int] = MAX_HANDLING_BYTES,
          vehicles_max_bytes: Optional[int] = MAX_VEHICLES_BYTES) -> dict:
    """The free checks' answer for a handling.meta and, optionally, the
    vehicles.meta beside it. Raises HandlingInputError for an upload that
    cannot be read at all; everything else is a finding."""
    doc = read(handling, max_bytes)
    findings = list(doc.findings)
    notes: "list[str]" = []
    used = None
    vehicles_info = None
    if doc.problem is not None:
        findings = [doc.problem]
        if vehicles is not None:
            notes.append("The vehicles.meta was not compared: the handling.meta has to be readable first.")
    else:
        findings += _value_findings(doc)
        skipped = sorted({i.klass for i in doc.items if not i.tunable})
        if skipped:
            notes.append("Values of " + ", ".join(f"{k}s" if k != "aircraft" else k for k in skipped)
                         + " are not compared with the ranges: those are for cars and bikes.")
        if vehicles is not None:
            models, problem = read_vehicles(vehicles, vehicles_max_bytes)
            if problem is not None:
                findings.append(problem)
            else:
                links, used = _link_findings(doc, models)
                findings += links
                vehicles_info = {"models": len(models),
                                 "matched": sum(1 for m in models if m["handling_id"].lower() in used)}
    findings.sort(key=lambda f: (_SEVERITY_ORDER[f["severity"]], f["file"] != HANDLING_FILE, f["line"] or 0))
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in _SEVERITY_ORDER}
    if len(findings) > MAX_FINDINGS:
        notes.append(f"{len(findings) - MAX_FINDINGS} more findings are not listed.")
    if len(doc.items) > MAX_ITEMS:
        notes.append(f"This file has {len(doc.items)} items; the first {MAX_ITEMS} are listed.")
    return {
        "ok": counts["error"] == 0,
        "errors": counts["error"],
        "warnings": counts["warning"],
        "minor": counts["note"],
        "file": {"bytes": doc.size, "encoding": doc.label, "line_endings": _line_endings(doc.text),
                 "items": len(doc.items)},
        "items": [_item_summary(doc, i, used) for i in doc.items[:MAX_ITEMS]],
        "findings": findings[:MAX_FINDINGS],
        "vehicles": vehicles_info,
        "notes": notes,
    }


# ── writing new values ────────────────────────────────────────────────────────

def format_number(old_raw: str, value: float) -> str:
    """`value` written the way the file writes its numbers: as many decimals
    as the value it replaces (stock files use six), more only when the new
    value needs them, never an exponent."""
    value = round(float(value), 6)
    if value == 0:
        value = 0.0  # never "-0.000000"
    old = old_raw.strip().rstrip("fF")
    mantissa = re.split(r"[eE]", old)[0]
    had = len(mantissa.partition(".")[2]) if "." in mantissa else 0
    needed = next((n for n in range(7) if round(value, n) == value), 6)
    return f"{value:.{min(6, max(had, needed))}f}"


def apply(doc: Document, item: Item, new_raw: "dict[str, str]") -> str:
    """The file's text with `item`'s values replaced: {field key: the new text
    between the quotes}. Nothing else moves."""
    edits = []
    for key, raw in new_raw.items():
        value = item.values.get(key)
        if value is None:
            raise HandlingEditError(f"{key} is not a value of {item.name} that can be edited")
        if parse_number(raw) is None:
            raise HandlingEditError(f"{key}: {raw!r} is not a number")
        edits.append((value.start, value.end, raw))
    text = doc.text
    for start, end, raw in sorted(edits, reverse=True):
        text = text[:start] + raw + text[end:]
    return text


def verify(doc: Document, item: Item, new_raw: "dict[str, str]", data: bytes) -> Document:
    """`data` is the original file with exactly those values of `item`
    changed, and it still reads as a handling.meta — else HandlingEditError.
    Returns the new file's Document."""
    again = read(data, max_bytes=None)
    if again.problem is not None:
        raise HandlingEditError(f"the edited file no longer reads: {again.problem['message']}")
    if len(again.items) != len(doc.items):
        raise HandlingEditError("the edited file has a different number of items")
    for before, after in zip(doc.items, again.items):
        if (before.name, before.klass, set(before.values)) != (after.name, after.klass, set(after.values)):
            raise HandlingEditError(f"item {before.name or before.index} changed shape")
        for key, value in before.values.items():
            expected = new_raw[key] if before.index == item.index and key in new_raw else value.raw
            if after.values[key].raw != expected:
                raise HandlingEditError(f"{before.name}: {key} is {after.values[key].raw!r}, expected {expected!r}")
    # Put the old values back: what comes out must be the original, character for character.
    target = again.items[item.index]
    back = again.text
    for key in sorted(new_raw, key=lambda k: target.values[k].start, reverse=True):
        value = target.values[key]
        back = back[:value.start] + item.values[key].raw + back[value.end:]
    if back != doc.text or again.bom != doc.bom or again.encoding != doc.encoding:
        raise HandlingEditError("the edit touched text outside the values it changed")
    return again
