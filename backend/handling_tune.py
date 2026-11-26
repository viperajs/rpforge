"""Handling Tuner — the request sent to the model and what is done with its answer.

Pure: no I/O beyond the prompt file, no model call. The model never writes the
file. It is sent one vehicle's values, the form and a field table
(build_message, system_text) and answers with JSON (answer_schema):

    {"changes": [{"field", "old", "new", "reason"}], "notes": []}

plan() is everything between that answer and the file:

  - a field that is not in handling_meta.FIELDS, or that this item does not
    have as a plain number, is dropped;
  - a value outside its range is held to it (the one table, handling_meta.RANGES);
  - the form's drivetrain is carried out whatever the answer says (keep means
    fDriveBiasFront does not move; RWD, FWD and AWD set it);
  - fTractionCurveMin never ends above fTractionCurveMax, nor the lower
    suspension limit above the upper;
  - a change to the value the field already has is no change.

Every one of those is listed in the result (`adjusted`, `dropped`) and shown to
the user. ai_generator.stream_tune_handling makes the call and
handling_meta.apply writes what plan() kept.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

import handling_meta
from handling_meta import APPROX_KMH_PER_FLAT_VEL, FIELD_BY_KEY, FIELDS, KMH_PER_MPH, PAIRS, RANGES, Item
from model_tiers import HANDLING_NOTE_MAX_CHARS

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "handling_tuner.md"

# key → (label, what the model is told it means)
PRESETS = {
    "realistic": ("Realistic RP", "A believable street car: moderate power and top speed, grip that lets go "
                                  "progressively, softer springs with some body roll, brakes that need planning. "
                                  "Nothing arcade-fast."),
    "sport": ("Sport", "A quick, sharp road car: more power and grip than a street car, firmer springs, strong "
                       "brakes, stable at speed."),
    "super": ("Super", "Top-tier road performance: high power, very high grip, stiff and low, strong brakes and "
                       "fast shifts."),
    "drift": ("Drift", "A slide car: less rear grip for its power, a big steering lock, a strong handbrake and "
                       "grip that lets go progressively and is easy to hold."),
    "drag": ("Drag", "Straight-line launches: strong power and fast shifts, traction off the line, long gearing, "
                     "stable rather than agile."),
    "offroad": ("Off-road", "Loose surfaces: grip that holds on dirt and grass, long soft suspension travel, a "
                            "raised ride height, less top speed."),
    "police": ("Police", "A pursuit car: above-street power and brakes, stable and predictable at high speed, "
                         "tough (lower damage multipliers)."),
    "heavy": ("Heavy", "A truck, van or armoured feel: more mass, a slow-revving engine, modest power, soft slow "
                       "suspension and long braking distances."),
}

# key → (label, the word for less, the word for more)
SLIDERS = {
    "acceleration": ("Acceleration", "less", "more"),
    "grip": ("Grip", "less", "more"),
    "braking": ("Braking", "weaker", "stronger"),
    "stiffness": ("Suspension stiffness", "softer", "stiffer"),
    "ride_height": ("Ride height", "lower", "higher"),
}
SLIDER_VALUES = ("less", "same", "more")

DRIVETRAINS = {
    "keep": "keep. Do not change fDriveBiasFront.",
    "rwd": "rear-wheel drive. Set fDriveBiasFront to 0.",
    "awd": "all-wheel drive. Set fDriveBiasFront between 0.2 and 0.6 (the front wheels' share of the drive).",
    "fwd": "front-wheel drive. Set fDriveBiasFront to 1.",
}
# What all-wheel drive is held to, and what it gets when the answer leaves it out.
AWD_RANGE = (0.1, 0.9)
AWD_DEFAULT = 0.4

SPEED_UNITS = ("kmh", "mph")
# A top speed target, in km/h, has to be one a car's top speed setting can express.
TOP_SPEED_KMH = (40.0, 400.0)
NOTE_MAX_CHARS = HANDLING_NOTE_MAX_CHARS

MAX_CHANGES = 60          # an answer lists each field once at most; more is not an answer to read
MAX_NOTES = 3
TEXT_MAX_CHARS = 300      # one reason or note
NEW_DECIMALS = 4


class TuneRequestError(ValueError):
    """The form as sent is not one the tuner takes. `code` is the error key."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class AnswerError(ValueError):
    """The model's answer is not the JSON object asked for."""


@dataclass(frozen=True)
class TuneRequest:
    preset: str
    sliders: dict                       # every SLIDERS key → less | same | more
    drivetrain: str
    note: str
    top_speed: Optional[float] = None   # as the owner typed it
    top_speed_unit: str = "kmh"

    @property
    def top_speed_kmh(self) -> Optional[float]:
        if self.top_speed is None:
            return None
        return self.top_speed * KMH_PER_MPH if self.top_speed_unit == "mph" else self.top_speed

    def as_dict(self) -> dict:
        return {"preset": self.preset, "sliders": dict(self.sliders), "drivetrain": self.drivetrain,
                "note": self.note, "top_speed": self.top_speed, "top_speed_unit": self.top_speed_unit}


_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def make_request(preset: str, sliders: Optional[dict] = None, drivetrain: str = "keep", note: str = "",
                 top_speed: Optional[float] = None, top_speed_unit: str = "kmh") -> TuneRequest:
    """The form, checked. Raises TuneRequestError for a value the page never sends."""
    preset = (preset or "").strip().lower()
    if preset not in PRESETS:
        raise TuneRequestError("bad_preset", f"Pick a preset: {', '.join(label for label, _ in PRESETS.values())}.")
    chosen = {key: "same" for key in SLIDERS}
    for key, value in (sliders or {}).items():
        if key not in SLIDERS or value not in SLIDER_VALUES:
            raise TuneRequestError("bad_slider", "Each slider is less, same or more.")
        chosen[key] = value
    drivetrain = (drivetrain or "keep").strip().lower()
    if drivetrain not in DRIVETRAINS:
        raise TuneRequestError("bad_drivetrain", "The drivetrain is keep, RWD, AWD or FWD.")
    unit = (top_speed_unit or "kmh").strip().lower()
    if unit not in SPEED_UNITS:
        raise TuneRequestError("bad_top_speed", "The top speed is in km/h or mph.")
    if top_speed is not None:
        if isinstance(top_speed, bool) or not isinstance(top_speed, (int, float)) or not math.isfinite(top_speed):
            raise TuneRequestError("bad_top_speed", "The top speed target is a number.")
        kmh = top_speed * KMH_PER_MPH if unit == "mph" else top_speed
        if not TOP_SPEED_KMH[0] <= kmh <= TOP_SPEED_KMH[1]:
            lo, hi = TOP_SPEED_KMH if unit == "kmh" else tuple(v / KMH_PER_MPH for v in TOP_SPEED_KMH)
            name = "km/h" if unit == "kmh" else "mph"
            raise TuneRequestError("bad_top_speed", f"A top speed target is between {lo:.0f} and {hi:.0f} {name}.")
        top_speed = float(top_speed)
    note = _CONTROL_RE.sub(" ", note or "").strip()
    if len(note) > NOTE_MAX_CHARS:
        raise TuneRequestError("note_too_long", f"The note is {len(note)} characters; keep it under {NOTE_MAX_CHARS}.")
    return TuneRequest(preset, chosen, drivetrain, note, top_speed, unit)


# ── what the model is sent ────────────────────────────────────────────────────

def _num(number: float) -> str:
    return handling_meta._fmt(number)


def field_table() -> str:
    """The reference the prompt ends with: every field, its range and what it does."""
    lines = ["Fields (name | range | what it does)", ""]
    for f in FIELDS:
        lines.append(f"{f.key} | {_num(f.lo)} to {_num(f.hi)} | {f.about}")
    return "\n".join(lines)


@lru_cache(maxsize=1)
def system_text() -> str:
    """The tuner's own short prompt (ai/prompts/handling_tuner.md), then the
    field table made from handling_meta.FIELDS — so the ranges the model reads
    are the ranges its values are held to."""
    try:
        rules = _PROMPT_PATH.read_text(encoding="utf-8").rstrip()
    except FileNotFoundError:
        raise RuntimeError(f"Handling Tuner prompt missing at {_PROMPT_PATH}.")
    return f"{rules}\n\n{field_table()}\n"


def answer_schema() -> dict:
    """The JSON the answer must be (output_config.format). The field is one of
    the table's; plan() still checks it, and every number."""
    return {
        "type": "object",
        "properties": {
            "changes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "field": {"type": "string", "enum": [f.key for f in FIELDS]},
                        "old": {"type": "number"},
                        "new": {"type": "number"},
                        "reason": {"type": "string"},
                    },
                    "required": ["field", "old", "new", "reason"],
                    "additionalProperties": False,
                },
            },
            "notes": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["changes", "notes"],
        "additionalProperties": False,
    }


_UNSAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_.\- ]")


def shown_name(name: str) -> str:
    """A handling name as the model reads it: the file's own text, so only
    the characters a name is made of, and not long."""
    return _UNSAFE_NAME_RE.sub("?", name)[:64] or "(unnamed)"


def speed_text(kmh: float, unit: str = "kmh") -> str:
    """A speed figure as every place writes one: never without "approx."."""
    if unit == "mph":
        return f"approx. {round(kmh / KMH_PER_MPH)} mph"
    return f"approx. {round(kmh)} km/h"


def build_message(item: Item, request: TuneRequest) -> str:
    """The request: the vehicle, the form in words, then the item's current
    values — only the ones the tuner may edit, as numbers."""
    label, brief = PRESETS[request.preset]
    gears = f", {item.gears} gears" if item.gears else ""
    lines = [f"Vehicle: {shown_name(item.name)} ({item.klass}{gears})",
             f"Preset: {label}. {brief}", "",
             "The owner's own wishes, against the car as it is now:"]
    for key, (name, less, more) in SLIDERS.items():
        value = request.sliders.get(key, "same")
        lines.append(f"- {name}: {'no request' if value == 'same' else less if value == 'less' else more}")
    lines.append(f"- Drivetrain: {DRIVETRAINS[request.drivetrain]}")
    target = request.top_speed_kmh
    if target is not None:
        line = (f"- Top speed: {speed_text(target, request.top_speed_unit)}, which is fInitialDriveMaxFlatVel near "
                f"{_num(round(target / APPROX_KMH_PER_FLAT_VEL, 1))}")
        now = item.values.get("fInitialDriveMaxFlatVel")
        if now is not None:
            line += (f" (it is {_num(now.number)} now, "
                     f"{speed_text(now.number * APPROX_KMH_PER_FLAT_VEL, request.top_speed_unit)})")
        lines.append(line + ".")
    else:
        lines.append("- Top speed: no request")
    if request.note:
        lines += ["- Note from the owner:", "<<<", request.note, ">>>"]
    lines += ["", "Current values:"]
    lines += [f"{f.key} = {_num(item.values[f.key].number)}" for f in FIELDS if f.key in item.values]
    return "\n".join(lines)


# ── the answer ────────────────────────────────────────────────────────────────

_FENCE_RE = re.compile(r"\A```[A-Za-z]*\s*\n(.*?)\n```\s*\Z", re.S)


def parse_answer(raw: str) -> "tuple[list[dict], list[str]]":
    """(changes, notes) of an answer, each change {"field", "new", "reason"}
    as the model wrote them. Raises AnswerError when the answer is not the
    JSON object asked for; what its values are worth is plan()'s to say."""
    text = (raw or "").strip()
    fenced = _FENCE_RE.match(text)
    if fenced:
        text = fenced.group(1).strip()
    if not text:
        raise AnswerError("it was empty")
    try:
        data = json.loads(text)
    except ValueError:
        # One object with words around it is still that object.
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise AnswerError("it was not JSON")
        try:
            data = json.loads(text[start:end + 1])
        except ValueError:
            raise AnswerError("it was not valid JSON (cut off, or not the object asked for)")
    if not isinstance(data, dict) or not isinstance(data.get("changes"), list):
        raise AnswerError('it had no "changes" list')
    if len(data["changes"]) > MAX_CHANGES:
        raise AnswerError(f"it listed {len(data['changes'])} changes; there are {len(FIELDS)} fields")
    changes = []
    for n, change in enumerate(data["changes"], 1):
        if not isinstance(change, dict) or not isinstance(change.get("field"), str) or "new" not in change:
            raise AnswerError(f'change {n} was not {{"field", "old", "new", "reason"}}')
        reason = change.get("reason")
        changes.append({"field": change["field"].strip(), "new": change["new"],
                        "reason": reason if isinstance(reason, str) else ""})
    notes = data.get("notes")
    notes = [n for n in notes if isinstance(n, str)] if isinstance(notes, list) else []
    return changes, notes


# A speed figure, a range of them taken whole ("180-200 km/h"). Not "0-60 mph", which is a time's name.
_SPEED_RE = re.compile(r"(?<![\w.,\-–])((?:\d{2,3}(?:[.,]\d+)?\s*(?:-|–|to)\s*)?\d{2,3}(?:[.,]\d+)?)"
                       r"(\s*(?:km/h|kmh|kph|km per hour|mph|miles per hour))\b", re.I)
_APPROX_RE = re.compile(r"(?:approx\.?|approximately|about|around|roughly|nearly|~|≈)\s*\Z", re.I)
# What the tuner's text never claims. "not tested" and "untested" are the truth and stay.
_CLAIM_RE = re.compile(r"(?<!not )(?<!never )(?<!un)\b(?:tested|guarantee[ds]?|perfect(?:ly)?|flawless(?:ly)?)\b"
                       r"|realistic physics", re.I)


def honest(text: str) -> str:
    """A reason or a note as the user reads it: one line, no control
    characters, not long — and every speed figure says "approx." (a top speed
    is never exact: drag, mass and gearing move it)."""
    text = " ".join(_CONTROL_RE.sub(" ", text or "").split())
    if len(text) > TEXT_MAX_CHARS:
        text = text[:TEXT_MAX_CHARS - 1].rstrip() + "…"

    def approx(m: "re.Match") -> str:
        return m.group() if _APPROX_RE.search(m.string[:m.start()]) else f"approx. {m.group()}"

    return _SPEED_RE.sub(approx, text)


def claims(text: str) -> bool:
    """Whether a sentence says the values were tested, are guaranteed or are
    perfect. Nothing here was driven: such a sentence is not shown."""
    return bool(_CLAIM_RE.search(text or ""))


def _number(value) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, str):
        return handling_meta.parse_number(value)
    return None


@dataclass
class Change:
    field: str
    old_raw: str
    old: float
    new: float
    reason: str

    @property
    def new_raw(self) -> str:
        return handling_meta.format_number(self.old_raw, self.new)


@dataclass
class Plan:
    """What an answer comes to for one item."""
    changes: "list[Change]" = field(default_factory=list)    # what is written, in the file's order
    adjusted: "list[dict]" = field(default_factory=list)     # {field, proposed, applied, why}
    dropped: "list[dict]" = field(default_factory=list)      # {field, why}
    notes: "list[str]" = field(default_factory=list)
    # Changes the answer got wrong (an unknown field, a value that is no
    # number): with nothing else to write, a reason to ask again.
    mistakes: int = 0
    # Changes to the value the field already has: no change, and nothing to show.
    unchanged: int = 0


_DRIVETRAIN_REASONS = {"rwd": "Rear-wheel drive, as asked.", "fwd": "Front-wheel drive, as asked.",
                       "awd": "All-wheel drive, as asked."}


def plan(item: Item, changes: "list[dict]", notes: "list[str]", request: TuneRequest) -> Plan:
    """The answer's changes, held to the table and the form (see the module's
    docstring). Never raises: what cannot be used is listed in `dropped`."""
    out = Plan()
    proposed: "dict[str, tuple[float, str]]" = {}

    def drop(name: str, why: str, mistake: bool = False) -> None:
        out.dropped.append({"field": handling_meta._clip(name, 60), "why": why})
        out.mistakes += mistake

    def adjust(key: str, was: Optional[float], now: float, why: str) -> None:
        out.adjusted.append({"field": key, "proposed": None if was is None else _num(was), "applied": _num(now),
                             "why": why})

    for change in changes:
        key = change["field"]
        if key not in FIELD_BY_KEY:
            drop(key, "It is not a value the tuner edits.", mistake=True)
            continue
        if key in proposed:
            drop(key, "It was listed twice; the first one counts.")
            continue
        if key not in item.values:
            drop(key, "This vehicle's item does not have it as a plain number.")
            continue
        new = _number(change["new"])
        if new is None:
            drop(key, "The new value was not a number.", mistake=True)
            continue
        if key == "fDriveBiasFront" and request.drivetrain == "keep":
            if round(new, NEW_DECIMALS) != item.values[key].number:
                drop(key, "The drivetrain was set to keep.")
            continue
        new = round(new, NEW_DECIMALS)
        lo, hi = RANGES[key]
        if not lo <= new <= hi:
            held = min(max(new, lo), hi)
            adjust(key, new, held, f"The tuner keeps {key} between {_num(lo)} and {_num(hi)}.")
            new = held
        reason = honest(change["reason"])
        proposed[key] = (new, "" if claims(reason) else reason)

    _carry_out_drivetrain(item, request, proposed, adjust)

    # A low value may not end above its high one, whichever of the two moved.
    for low, high in PAIRS:
        if low not in item.values or high not in item.values or (low not in proposed and high not in proposed):
            continue
        low_now = proposed[low][0] if low in proposed else item.values[low].number
        high_now = proposed[high][0] if high in proposed else item.values[high].number
        if low_now > high_now:
            held = min(high_now, RANGES[low][1])
            adjust(low, low_now if low in proposed else None, held, f"{low} may not be above {high}.")
            proposed[low] = (held, proposed[low][1] if low in proposed
                             else f"Lowered with {high}, which it may not be above.")

    for f in FIELDS:
        if f.key not in proposed:
            continue
        new, reason = proposed[f.key]
        old = item.values[f.key]
        change = Change(f.key, old.raw, old.number, new, reason)
        if handling_meta.parse_number(change.new_raw) == old.number:
            out.unchanged += 1
        else:
            out.changes.append(change)
    out.notes = [n for n in (honest(n) for n in notes) if n and not claims(n)][:MAX_NOTES]
    return out


def _carry_out_drivetrain(item: Item, request: TuneRequest, proposed: dict, adjust) -> None:
    """The form's drivetrain, whatever the answer did with fDriveBiasFront."""
    key = "fDriveBiasFront"
    if request.drivetrain == "keep" or key not in item.values:
        return
    now = item.values[key].number
    asked = proposed.get(key)
    name = request.drivetrain.upper()
    if request.drivetrain in ("rwd", "fwd"):
        target = 0.0 if request.drivetrain == "rwd" else 1.0
        if asked is None:
            if now == target:
                return  # that drivetrain already
            adjust(key, None, target, f"The drivetrain was set to {name} and the answer left it out.")
            proposed[key] = (target, _DRIVETRAIN_REASONS[request.drivetrain])
        elif asked[0] != target:
            adjust(key, asked[0], target, f"The drivetrain was set to {name}.")
            proposed[key] = (target, _DRIVETRAIN_REASONS[request.drivetrain])
        return
    lo, hi = AWD_RANGE
    if asked is None:
        if lo <= now <= hi:
            return  # all-wheel drive already
        adjust(key, None, AWD_DEFAULT, "The drivetrain was set to AWD and the answer left it out.")
        proposed[key] = (AWD_DEFAULT, f"All-wheel drive, as asked: {round(AWD_DEFAULT * 100)}% of the drive at the front.")
    elif not lo <= asked[0] <= hi:
        held = min(max(asked[0], lo), hi)
        adjust(key, asked[0], held, "The drivetrain was set to AWD: both axles are driven.")
        proposed[key] = (held, asked[1] or _DRIVETRAIN_REASONS["awd"])


def top_speed(item: Item, plan_: Plan, request: TuneRequest) -> Optional[dict]:
    """The rule-of-thumb top speed before and after, in km/h — figures the
    page only ever shows with "approx."."""
    now = item.values.get("fInitialDriveMaxFlatVel")
    if now is None:
        return None
    after = next((c.new for c in plan_.changes if c.field == "fInitialDriveMaxFlatVel"), now.number)
    target = request.top_speed_kmh
    return {"before_kmh": handling_meta.approx_top_speed_kmh(now.number),
            "after_kmh": handling_meta.approx_top_speed_kmh(after),
            "target_kmh": None if target is None else int(round(target)),
            "unit": request.top_speed_unit}


def title(item: Item, request: TuneRequest) -> str:
    return f"{shown_name(item.name)} · {PRESETS[request.preset][0]}"
