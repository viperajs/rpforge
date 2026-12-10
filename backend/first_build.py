"""Guided first build (2026-12-10): a vague first idea gets a few questions
before its free plan is written, so no credit is spent on a guess.

Users on the signup credit often typed five or six words — generation #251,
"Nay-dobriyat /tur tournament menu pvp" (Standard, rated Down, never run) —
and spent their only credit on what the model made of them. The Plan step
now reads the first idea of a thread before the planner does (`decide`):

  - under SHORT_WORDS words it is too vague: ask;
  - from DETAILED_WORDS words, or when it says both what the script does and
    who uses it, it goes to the planner as before;
  - otherwise the question model (model_tiers.QUESTIONS_MODEL) decides, in
    the same call that writes the questions.

At most four questions (`question_set`): the framework, what it does in one
sentence, the UI, and one question about this idea — in the language and
alphabet the user wrote in, each with quick picks and (but the framework's)
a field of one's own. The answers are merged into the idea (`merge`) and the
plan is made from that. A question step costs a few hundredths of a cent and
never a credit (model_tiers.QUESTIONS_COST_CAP_EUR).

Pure: no I/O, no model calls. main._chat_plan runs it; GuidedGate rows
record each time it asked and how it ended (Admin → Overview).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Optional

from bg_translate import contains_cyrillic, to_english
from script_preprocess import detect_framework

QUESTIONS_KIND = "questions"           # the chat message the questions are
FEATURE = "guided_first_build"         # FeatureMark name: when the change went live

SHORT_WORDS = 20                       # under this, an idea is too vague to plan
DETAILED_WORDS = 60                    # from this, an idea is planned as it is
MAX_ANSWER_CHARS = 300                 # one answer (ChatSendRequest.answers)
MAX_LABEL_CHARS = 200                  # one string the question model writes
MAX_OPTION_CHARS = 120
MAX_OPTIONS = 4

FRAMEWORKS = ("QBCore", "ESX", "Qbox", "Standalone")

# What each UI pick tells the planner. "no HTML page of its own" keeps an
# ox_lib or qb-menu answer from reading as a NUI page
# (script_preprocess.latest_nui_need), so the plan gets no Look & feel block.
UI_LINES = {
    "none": "no UI, chat commands and notifications only",
    "nui": "an NUI menu (its own HTML page)",
    "ox_lib": "ox_lib context menus and input dialogs, no HTML page of its own",
    "qb-menu": "qb-menu menus, no HTML page of its own",
}

ASK, PLAN, UNSURE = "ask", "plan", "unsure"

_WORD_RE = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*|/\w+", re.UNICODE)

# What the script does: something it lets someone do, or does on its own.
_DOES_RE = re.compile(
    r"\b(?:open|opens|give|gives|add|adds|remove|removes|spawn|spawns|show|shows|display|displays|let|lets|"
    r"allow|allows|sell|sells|buy|buys|start|starts|stop|stops|teleport|teleports|craft|crafts|deliver|"
    r"delivers|pay|pays|reward|rewards|track|tracks|send|sends|create|creates|store|stores|save|saves|lock|"
    r"locks|unlock|unlocks|rob|robs|repair|repairs|rent|rents|join|joins|fight|fights|race|races|"
    r"collect|collects|cook|cooks|wash|washes|arrest|arrests|cuff|cuffs|heal|heals|revive|revives|"
    r"register|registers|charge|charges|fine|fines|hire|hires|fire|fires|promote|promotes|announce|"
    r"announces|notify|notifies|count|counts|win|wins|lose|loses|earn|earns|bet|bets)\b",
    re.IGNORECASE)

# Who uses it: a role, a group of players, or the way they reach it.
_WHO_RE = re.compile(
    r"(?:\b(?:players?|admins?|staff|moderators?|police|cops?|officers?|ems|medics?|doctors?|mechanics?|"
    r"jobs?|gangs?|everyone|everybody|anyone|owners?|boss(?:es)?|members?|citizens?|people|users?|"
    r"customers?|employees?|workers?|drivers?|civilians?)\b|(?:^|\s)/[a-z]\w*|\bpress(?:es)?\s+[a-z0-9]+\b|"
    r"\bkey\s*bind)",
    re.IGNORECASE)


def word_count(text: str) -> int:
    return len(_WORD_RE.findall(text or ""))


def decide(text: str) -> str:
    """ASK when the idea is too vague to plan, PLAN when it is detailed enough,
    UNSURE when the question model should decide. Reads the idea in English
    (bg_translate), so Cyrillic is judged by the same signals; Bulgarian in
    Latin letters has none, and an idea of 20 words or more in it goes to
    the model."""
    words = word_count(text)
    if words < SHORT_WORDS:
        return ASK
    if words >= DETAILED_WORDS:
        return PLAN
    english = to_english(text)["text"]
    if _DOES_RE.search(english) and _WHO_RE.search(english):
        return PLAN
    return UNSURE


# ── The questions ────────────────────────────────────────────────────────────

# When the question model fails or answers nothing usable: the same four
# questions without the one about this idea, which becomes who uses it and how
# they start it — in Bulgarian for an idea in Cyrillic, else English.
FALLBACK = {
    "en": {
        "language": "English",
        "intro": "A few quick questions, so the plan matches what you have in mind.",
        "framework_question": "Which framework does your server run?",
        "does_question": "What should it do, in one sentence?",
        "ui_question": "What kind of UI should it have?",
        "ui_none": "No UI",
        "ui_nui": "NUI menu",
        "topic_question": "Who uses it, and how do they start it?",
        "topic_options": ["Every player, with a command", "One job only", "Admins only"],
        "submit": "Make the plan",
        "skip": "Plan anyway",
        "free_text": "Or type your own answer",
    },
    "bg": {
        "language": "Bulgarian",
        "intro": "Няколко бързи въпроса, за да е планът точно какъвто го искаш.",
        "framework_question": "Какъв framework ползва сървърът ти?",
        "does_question": "Какво трябва да прави, с едно изречение?",
        "ui_question": "Какъв интерфейс да има?",
        "ui_none": "Без интерфейс",
        "ui_nui": "NUI меню",
        "topic_question": "Кой го ползва и как се пуска?",
        "topic_options": ["Всеки играч, с команда", "Само една професия (job)", "Само админи"],
        "submit": "Направи плана",
        "skip": "Планирай без отговори",
        "free_text": "Или напиши свой отговор",
    },
}

_TEXT_FIELDS = ("language", "intro", "framework_question", "does_question", "ui_question", "ui_none", "ui_nui",
                "topic_question", "submit", "skip", "free_text")


def answer_schema() -> dict:
    """The JSON the question model answers with (output_config.format)."""
    props = {name: {"type": "string"} for name in _TEXT_FIELDS}
    props["needs_clarification"] = {"type": "boolean"}
    props["does_options"] = {"type": "array", "items": {"type": "string"}}
    props["topic_options"] = {"type": "array", "items": {"type": "string"}}
    return {"type": "object", "properties": props, "required": sorted(props), "additionalProperties": False}


SYSTEM_PROMPT = """You help RP Forge, a generator of FiveM scripts, ask a few quick questions before it plans a script. A user typed a short idea for a script. You write the questions; you never write the plan or any code.

Write every string in the language and the alphabet the user wrote in: Bulgarian in Cyrillic letters gets Bulgarian in Cyrillic letters; Bulgarian written in Latin letters (like "Nay-dobriyat", "iskam", "sarvar") gets Bulgarian in Latin letters; English gets English; any other language gets that language. Keep FiveM names as they are: QBCore, ESX, Qbox, ox_lib, qb-menu, NUI, /commands, item and job names.

Answer with one JSON object:
- needs_clarification: true when the idea does not say clearly what the script does and who uses it; false when a planner could write a good plan from it as it is.
- language: the language you wrote in, in English, e.g. "Bulgarian (Latin letters)".
- intro: one short, friendly sentence that introduces the questions.
- framework_question: asks which framework the server runs.
- does_question: asks what the script should do, in one sentence.
- does_options: two or three different one-sentence guesses of what the script should do, read from the idea; each under 110 characters and specific to this idea.
- ui_question: asks what kind of UI the script should have.
- ui_none: a 1-3 word label for "no UI".
- ui_nui: a 1-3 word label for "NUI menu" that keeps the word NUI.
- topic_question: ONE question about the most important thing this idea leaves open, specific to it. For a tournament: 1v1 or teams, which arena, what the winner gets, who starts it. Not about the framework or the UI.
- topic_options: two to four short answers to topic_question, each under 60 characters.
- submit: the label of the button that makes the plan, like "Make the plan".
- skip: the label of a small link that plans without answering, like "Plan anyway".
- free_text: the placeholder of a field for typing one's own answer, like "Or type your own answer".

Plain text in every string: no markdown, no quotes around it, no emoji."""


def user_message(idea: str, framework: str) -> str:
    return f"The user's idea:\n{idea}\n\nFramework picked in the app: {framework}"


def _clip(value, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _options(values, limit: int = MAX_OPTION_CHARS) -> "list[str]":
    out: "list[str]" = []
    for v in values if isinstance(values, list) else []:
        text = _clip(v, limit)
        if text and text.lower() not in {o.lower() for o in out}:
            out.append(text)
        if len(out) == MAX_OPTIONS:
            break
    return out


def parse_answer(raw: str) -> Optional[dict]:
    """The question model's JSON object, or None when the answer holds none."""
    text = (raw or "").strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def fallback_strings(idea: str) -> dict:
    return dict(FALLBACK["bg" if contains_cyrillic(idea) else "en"])


def _ui_prefill(idea: str) -> Optional[str]:
    low = (idea or "").lower()
    if "ox_lib" in low or "ox lib" in low:
        return "ox_lib"
    if "qb-menu" in low or "qb menu" in low:
        return "qb-menu"
    if re.search(r"\bnui\b|\bhtml\b", low):
        return "nui"
    if re.search(r"\bno (?:ui|menu)\b|\bwithout (?:a |any )?(?:ui|menu)\b", low):
        return "none"
    return None


def prefill_framework(idea: str, picked: str) -> str:
    """The framework the idea names, else the one picked in the app (the
    composer keeps the user's last choice)."""
    named = detect_framework(to_english(idea)["text"])
    if named in FRAMEWORKS:
        return named
    return picked if picked in FRAMEWORKS else FRAMEWORKS[0]


def question_set(idea: str, framework: str, answer: Optional[dict]) -> dict:
    """The questions message's content: the idea they ask about, the card's
    strings and the four questions with their quick picks and prefills.
    `answer` is the question model's object (parse_answer); a missing or
    empty string of it takes the fallback's, and no answer at all the whole
    fallback (marked `fallback`)."""
    base = fallback_strings(idea)
    fallback = not answer
    got = answer or {}
    strings = {name: _clip(got.get(name), MAX_LABEL_CHARS) or base[name] for name in _TEXT_FIELDS}
    does_options = _options(got.get("does_options"))
    topic_options = _options(got.get("topic_options"), 60)
    if not _clip(got.get("topic_question"), MAX_LABEL_CHARS) or not topic_options:
        strings["topic_question"], topic_options = base["topic_question"], base["topic_options"]
    questions = [
        {"id": "framework", "label": strings["framework_question"], "free_text": False,
         "options": [{"value": f, "label": f} for f in FRAMEWORKS],
         "answer": prefill_framework(idea, framework)},
        {"id": "does", "label": strings["does_question"], "free_text": True,
         "options": [{"value": o, "label": o} for o in does_options], "answer": None},
        {"id": "ui", "label": strings["ui_question"], "free_text": True,
         "options": [{"value": "none", "label": strings["ui_none"]}, {"value": "nui", "label": strings["ui_nui"]},
                     {"value": "ox_lib", "label": "ox_lib"}, {"value": "qb-menu", "label": "qb-menu"}],
         "answer": _ui_prefill(idea)},
        {"id": "topic", "label": strings["topic_question"], "free_text": True,
         "options": [{"value": o, "label": o} for o in topic_options], "answer": None},
    ]
    return {
        "idea": idea, "language": strings["language"], "intro": strings["intro"],
        "submit": strings["submit"], "skip": strings["skip"], "free_text": strings["free_text"],
        "questions": questions, "fallback": fallback,
    }


def read_questions(content: str) -> Optional[dict]:
    """A questions message's content back, or None when it is not one."""
    try:
        data = json.loads(content or "")
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("idea"), str):
        return None
    return data


class AnswerError(ValueError):
    """Answers the server cannot use, in the user's terms."""


def merge(questions: dict, answers: dict) -> "tuple[str, Optional[str]]":
    """The description the plan is made from: the idea, then one line per
    answer (an option's value or the user's own words). Returns it with the
    framework picked, None when none was. `does` is required: what the
    script does is what a short idea lacks most."""
    idea = questions.get("idea") or ""
    by_id = {q.get("id"): q for q in questions.get("questions") or [] if isinstance(q, dict)}
    clean = {k: " ".join(str(v or "").split())[:MAX_ANSWER_CHARS] for k, v in (answers or {}).items()}
    if not clean.get("does"):
        raise AnswerError("Say what the script should do — one sentence is enough.")
    lines = []
    framework = None
    fw = clean.get("framework") or ""
    if fw:
        framework = next((f for f in FRAMEWORKS if f.lower() == fw.lower()), None)
        if framework is None:
            raise AnswerError("Pick one of the frameworks: QBCore, ESX, Qbox or Standalone.")
        lines.append(f"Framework: {framework}")
    lines.append(f"What it does: {clean['does']}")
    ui = clean.get("ui") or ""
    if ui:
        lines.append(f"UI: {UI_LINES.get(ui, ui)}")
    topic = clean.get("topic") or ""
    if topic:
        label = (by_id.get("topic") or {}).get("label") or "Details"
        lines.append(f"{label} {topic}" if label.rstrip().endswith("?") else f"{label}: {topic}")
    return idea.rstrip() + "\n\n" + "\n".join(lines), framework


def merge_free_text(questions: dict, text: str) -> str:
    """The idea with words typed in the composer while the questions were
    open: they answer the questions in the user's own words."""
    return (questions.get("idea") or "").rstrip() + "\n\nMore detail: " + text.strip()


# ── Measuring it (Admin → Overview) ─────────────────────────────────────────

def down_rate(rated: int, down: int) -> Optional[float]:
    return round(down / rated, 4) if rated else None


def first_build_stats(builds, first_ids: set, now: datetime, since: Optional[datetime],
                      days: int = 30) -> dict:
    """Down rate of first builds vs every other build, three ways: the last
    `days` days, the `days` days before the change went live (`since`), and
    since then. `builds` is (generation id, created_at, rating or None) for
    every delivered build in those windows; `first_ids` every user's first
    delivered build. A window is [start, end); the rate is down / rated."""
    windows = [("last_30_days", now - timedelta(days=days), now)]
    if since is not None:
        windows.append(("before", since - timedelta(days=days), since))
        windows.append(("since", since, now))
    out = []
    for key, start, end in windows:
        row = {"key": key, "start": start.isoformat() + "Z", "end": end.isoformat() + "Z"}
        for group in ("first", "other"):
            builds_n = rated = down = 0
            for gen_id, created_at, rating in builds:
                if not (start <= created_at < end) or ((gen_id in first_ids) != (group == "first")):
                    continue
                builds_n += 1
                if rating in ("up", "down"):
                    rated += 1
                    down += rating == "down"
            row[group] = {"builds": builds_n, "rated": rated, "down": down, "down_rate": down_rate(rated, down)}
        out.append(row)
    return {"since": since.isoformat() + "Z" if since else None, "days": days, "windows": out}


def gate_funnel(gates, built: dict) -> dict:
    """What became of the questions since the change: `gates` is
    (gate id, outcome) per question step, `built` the gate id → the rating of
    the first build delivered after it in its chat ('' when not rated)."""
    asked = len(gates)
    outcomes = {"answered": 0, "composer": 0, "skipped": 0}
    for _, outcome in gates:
        if outcome in outcomes:
            outcomes[outcome] += 1
    ratings = list(built.values())
    return {
        "asked": asked, **outcomes,
        "open": asked - sum(outcomes.values()),
        "built": len(ratings),
        "rated": sum(r in ("up", "down") for r in ratings),
        "down": sum(r == "down" for r in ratings),
    }
