"""Resource-type classification + templates for the ScriptForge Prompt Builder.

The Prompt Builder runs on the local Ollama model, and a small model asked to
"expand this idea" drifts in four recurring ways (all observed in real output):

  * HUD components listed under "Items involved" — they are not inventory items
  * server-side validation demanded for a display-only HUD, which is pure waste
  * a drug script gated behind the police job for no reason
  * a QBCore "mission system" invoked, which does not exist

Every one of those is a *type* error: the right specification for a HUD and the
right specification for a shop have almost nothing in common. So classification
happens here, in Python, before the model is called — deterministic, testable,
and impossible for the model to get wrong — and only the winning type's template
is injected into its system prompt. The model fills a template; it never picks
one.

Pure string analysis: no I/O beyond reading the ScriptForge system prompt for
the framework API reference, no model calls. Unit-tested in
`backend/tests/test_prompt_builder_spec.py`.
"""
import re
from pathlib import Path
from typing import Optional

DISPLAY_ONLY = "DISPLAY_ONLY"
ECONOMIC = "ECONOMIC"
JOB_GATED = "JOB_GATED"
UTILITY = "UTILITY"

RESOURCE_TYPES = (DISPLAY_ONLY, ECONOMIC, JOB_GATED, UTILITY)

# Human-facing names (these appear in the generated prompt's first line).
TYPE_LABELS = {
    DISPLAY_ONLY: "DISPLAY-ONLY",
    ECONOMIC:     "ECONOMIC",
    JOB_GATED:    "JOB-GATED",
    UTILITY:      "UTILITY",
}


# ─── Classification ───────────────────────────────────────────────────────────
# Signals are matched on word boundaries so "shop" doesn't fire on "workshop"
# and "cop" doesn't fire on "copy".

_DISPLAY_SIGNALS = (
    r"hud", r"heads[- ]?up display", r"speedo(?:meter)?", r"fuel gauge",
    r"gauge", r"minimap", r"mini[- ]map", r"nameplate", r"name tag",
    r"overlay", r"watermark", r"compass", r"clock", r"indicator",
    r"notification", r"notify ui", r"toast", r"crosshair", r"seatbelt icon",
    r"cosmetic", r"status bars?", r"health bar", r"stress bar", r"hunger bar",
    r"thirst bar", r"voice indicator", r"radio indicator", r"scoreboard",
)

# Jobs worked along a route or over a shift. Every one of them pays out, so a
# plan that leaves out the server-side payout rules ships a money exploit;
# they are economic signals, and their plans also get SHIFT_JOB_RULES.
_SHIFT_JOB_SIGNALS = (
    r"deliver(?:y|ies|ing|ed)?", r"go[- ]?postal", r"post[- ]?op",
    # "postal" alone is the nearest-postal HUD; "logging" alone is Discord logs
    r"postal (?:job|work(?:er)?|service|route|van|truck)", r"post(?:man|men)",
    r"mail (?:carrier|delivery|route|truck)",
    r"courier", r"parcel", r"garbage", r"sanitation", r"trash collect(?:or|ion)",
    r"taxi", r"cab driver", r"bus driver", r"bus route", r"trucker", r"trucking",
    r"lumberjack", r"logging (?:job|camp|truck)", r"wood ?cutter", r"recycling",
    r"electrician",
)

_ECONOMIC_SIGNALS = (
    r"shop", r"store", r"market", r"sell(?:ing|s)?", r"buy(?:ing|s)?",
    r"purchase", r"price", r"cost", r"pay(?:out|check|ment)?", r"salary",
    r"wage", r"money", r"cash", r"bank", r"black money", r"dirty money",
    r"launder", r"heist", r"rob(?:bery|bing)?", r"steal(?:ing)?", r"theft",
    r"drug", r"weed", r"cocaine", r"meth", r"lsd", r"dealer", r"dealing",
    r"casino", r"gambl(?:e|ing)", r"lottery", r"bet(?:ting)?",
    r"trade", r"trading", r"auction", r"economy", r"reward", r"bounty",
    r"fishing", r"hunting", r"mining", r"farming",
    r"crafting", r"craft", r"loot", r"chop shop", r"scrap", r"invoice",
    r"bill(?:ing|ed)?", r"paid",
    *_SHIFT_JOB_SIGNALS,
)

_JOB_SIGNALS = (
    r"police", r"cop", r"officer", r"pd", r"lspd", r"sheriff", r"ems", r"ambulance",
    r"medic", r"paramedic", r"doctor", r"hospital", r"mechanic",
    r"tow truck", r"towing", r"judge", r"lawyer", r"doj", r"prison guard",
    r"duty", r"on[- ]duty", r"badge", r"impound", r"arrest", r"jail",
    r"handcuff", r"cuff", r"ticket", r"fine", r"dispatch", r"mdt",
    r"job[- ]?(?:locked|gated|restricted)", r"whitelisted job",
)

_UTILITY_SIGNALS = (
    r"command", r"/\w+", r"chat", r"admin", r"staff", r"moderator",
    r"teleport", r"tp", r"announce", r"broadcast", r"whitelist",
    r"ban", r"kick", r"spectate", r"noclip", r"report system",
    r"tool", r"utility", r"debug",
)

# An economic *action* — used to decide whether a job word means "this resource
# is a job tool" or is just describing who looks at a HUD.
_STAKE_ACTIONS = (
    r"sell(?:ing)?", r"buy(?:ing)?", r"pay(?:ing)?", r"charg(?:e|ing)",
    r"reward", r"earn(?:ing)?", r"steal(?:ing)?",
    r"rob", r"give (?:item|money)", r"remove (?:item|money)", r"craft",
    r"deposit(?:ing)?", r"withdraw(?:al|ing)?", r"transfer(?:ring)?",
    r"get(?:s|ting)? paid",
)

# A job the player works — a route, a shift, stops, pay per unit. With one of
# these a job is paid work even when it also has a HUD or tracker, so "window
# cleaner job with a route HUD" keeps the economic template instead of a
# display-only one that forbids server.lua. Emergency and service jobs (police,
# EMS, mechanic) are excluded: their routes and shifts are not payouts.
_WORK_JOB_RE = re.compile(r"(?<!\w)jobs?(?!\w)", re.IGNORECASE)
_WORK_CONTEXT_RE = re.compile(
    r"(?<!\w)(?:routes?|(?<!press )(?<!hold )shifts?(?![- ]?(?:key|\+|click))"
    r"|(?:each|every|next|delivery|bus|pickup|drop[- ]?off) stops?"
    r"|clock(?:ing)?[- ]?(?:in|out)"
    r"|for (?:money|cash)|per (?:parcel|package|delivery|stop|run|load|bag|fare|trip|"
    r"customer|route|shift|tree|log|job))(?!\w)",
    re.IGNORECASE,
)
# A worker named instead of the job ("taxi driver with NPC customers").
_WORKER_RE = re.compile(
    r"(?<!\w)(?:driver|collector|courier|postman|mail carrier|trucker|lumberjack"
    r"|electrician)s?(?!\w)", re.IGNORECASE)
# "your job", "my job", "the player's job": the job a HUD shows, not one the
# player works.
_SHOWN_JOB_RE = re.compile(
    r"(?<!\w)(?:your|my|their|his|her|current|player'?s?)\s+(?:current\s+)?jobs?(?!\w)",
    re.IGNORECASE,
)


def _is_paid_work(text: str) -> bool:
    if not _WORK_CONTEXT_RE.search(text) or _JOB_RE.search(text):
        return False
    return bool(_WORK_JOB_RE.search(_SHOWN_JOB_RE.sub(" ", text)))


def _compile(signals) -> "re.Pattern":
    # A trailing plural "s" is allowed on every signal, so "nameplates",
    # "shops" and "cops" match the singular entry.
    return re.compile(
        r"(?<![\w])(?:" + "|".join(signals) + r")s?(?![\w])", re.IGNORECASE)


_DISPLAY_RE = _compile(_DISPLAY_SIGNALS)
_ECONOMIC_RE = _compile(_ECONOMIC_SIGNALS)
_JOB_RE = _compile(_JOB_SIGNALS)
_UTILITY_RE = _compile(_UTILITY_SIGNALS)
_STAKE_RE = _compile(_STAKE_ACTIONS)
_SHIFT_JOB_RE = _compile(_SHIFT_JOB_SIGNALS)

# These can be values displayed by a HUD; naming them does not move funds.
_DISPLAY_VALUE_SIGNALS = {
    r"money", r"cash", r"bank", r"black money", r"dirty money",
    r"salary", r"wage",
}
_ECONOMIC_ACTIVITY_RE = _compile(
    signal for signal in _ECONOMIC_SIGNALS if signal not in _DISPLAY_VALUE_SIGNALS
)
_JOB_ACCESS_RE = re.compile(
    r"\b(?:restricted|limited|exclusive)\s+to\b"
    r"|\bjob[- ](?:locked|gated|restricted)\b"
    r"|\b(?:police|cops?|officers?|ems|medics?|mechanics?|sheriff)[- ]only\b"
    r"|\b(?:only|exclusively)\s+for\s+(?:on[- ]duty\s+)?"
    r"(?:police|cops?|officers?|ems|medics?|mechanics?|sheriff)\b"
    r"|\bfor\s+on[- ]duty\s+(?:police|officers?|ems|medics?)\b",
    re.IGNORECASE,
)


def is_shift_job(idea: str) -> bool:
    """Whether an idea is a job the player works along a route or over a
    shift (courier, garbage, taxi, bus, lumberjack ...). Such a plan gets
    SHIFT_JOB_RULES on top of the economic template."""
    text = idea or ""
    if _is_paid_work(text):
        return True
    return bool(_SHIFT_JOB_RE.search(text)
                and (_WORK_JOB_RE.search(text) or _WORKER_RE.search(text)))


def classify_resource_type(idea: str) -> str:
    """Classify a rough idea into exactly one resource type.

    Displayed balances are not economic actions. Explicit job restrictions
    take priority over the display template; an incidental "police HUD" does
    not imply a restriction. Actual economic flows retain their charge and
    reward safeguards, including when a job restriction is also requested.
    """
    text = idea or ""
    display = bool(_DISPLAY_RE.search(text))
    economic = bool(_ECONOMIC_RE.search(text))
    job = bool(_JOB_RE.search(text))
    utility = bool(_UTILITY_RE.search(text))
    stake = bool(_STAKE_RE.search(text)) or _is_paid_work(text)

    if display and not (_ECONOMIC_ACTIVITY_RE.search(text) or stake):
        return JOB_GATED if job and _JOB_ACCESS_RE.search(text) else DISPLAY_ONLY
    if economic or stake:
        return ECONOMIC
    if job:
        return JOB_GATED
    if display:
        return DISPLAY_ONLY
    if utility:
        return UTILITY
    return UTILITY


# ─── Per-type templates ───────────────────────────────────────────────────────
# Each template is what the model must produce for that type, and — just as
# importantly — what it must not mention.

_TEMPLATES: "dict[str, str]" = {
    DISPLAY_ONLY: """RESOURCE TYPE: DISPLAY-ONLY (HUD, speedometer, fuel gauge, notification UI, cosmetic overlay).

This resource shows the player information they already have. It changes no
state, moves no money, touches no inventory. The prompt you write MUST state:
- Exactly which values are displayed, and the CLIENT-SIDE native or framework
  player data that reads each one (e.g. GetEntitySpeed, GetVehicleFuelLevel,
  GetEntityHealth, GetPedArmour, 100 - GetPlayerSprintStaminaRemaining(PlayerId())
  for stamina; framework player data for account balances). A value with no
  data source is left out, never shown as "--". Showing cash or bank balances
  does not require deposits, withdrawals or rewards.
- Whether it is an NUI overlay (html/index.html + style.css + script.js,
  ui_page in fxmanifest) or drawn with natives.
- A screen layout: which corner or edge each on-screen panel uses, kept clear
  of GTA's minimap (bottom-left) and of each other; if it shows notifications,
  the corner notifications use; and which native HUD components it hides
  because it shows the same value itself ("none" is a valid answer).
  Never add notifications or hide native parts the idea does not need.
  World-space displays (nameplates, 3D text) state where in the world they
  draw instead.
- For any panel that takes NUI focus (settings, menu): the command that opens
  it, the exact NUI message type that shows it, and the callback name the page
  posts on Escape/close to release focus.
- The update cadence in milliseconds (a 200-500ms client loop is right; never
  every frame for a value that changes slowly).
- When it hides: pause menu, no vehicle for a speedometer, death screen.
- config.lua toggles for each element and its position.
- 2-3 edge cases (player not in a vehicle, resource restart while on screen,
  values missing on first frame).

This type MUST NOT include, and the prompt must not ask for:
- a server.lua, any server event, or any server-side validation — there is no
  stake to protect and a round trip would only add latency and network cost
  (the one exception: a Disconnect button needs a server event that calls
  DropPlayer, because a client cannot run the disconnect command)
- an "Items involved" section — HUD elements, bars and icons are NOT inventory
  items and must never be listed as such
- a database, oxmysql, or any persistence
- a job or grade restriction (a "police HUD" is still just a HUD)""",

    ECONOMIC: """RESOURCE TYPE: ECONOMIC (shop, job payout, heist, selling, crafting for profit).

Money or items change hands, so the server decides everything. The prompt you
write MUST state:
- The full flow from the player's side: where it starts (target zone, key
  press — name the key, or a command — name it), what happens, what they get.
- Every real inventory item by its lowercase_snake_case name and exact
  quantity. Only actual inventory items belong here.
- Exact amounts and the account they move to or from (cash / bank / crypto on
  QBCore and Qbox; money / bank / black_money on ESX), with any chance in %.
- That the charge or item removal is SERVER-SIDE and its result is checked
  BEFORE anything is granted: QBCore and Qbox return a boolean from
  RemoveMoney / RemoveItem, ESX returns nothing so the account balance is read
  and checked first. A payout that runs regardless is a duplication exploit.
- A per-player cooldown in seconds, and a short anti-spam guard (150-300ms).
- Whether prices/stock live in config.lua or need a database (only if state
  must survive a restart).
- If the activity is illegal: a police ALERT with a chance % and a minimum cop
  count. An alert is not a permission check — do not gate the activity behind
  the police job unless the user explicitly requests that access restriction.
- 2-3 edge cases (player disconnects mid-action, inventory full, double
  trigger / spam clicking).""",

    JOB_GATED: """RESOURCE TYPE: JOB-GATED (police, EMS, mechanic or other job tool).

Access itself is the thing being protected. The prompt you write MUST state:
- The job name and the minimum grade as a NUMBER, and that both are checked
  SERVER-SIDE on every action — the client may hide the UI for convenience,
  but the server must never trust it.
- What the tool actually does, step by step, and how it is triggered (command,
  key, or target zone — name it).
- Whether an on-duty check applies (QBCore/Qbox expose job.onduty; vanilla ESX
  has no on-duty field — say so rather than inventing one).
- What the target player sees, if the action affects someone else.
- config.lua entries for the job name, minimum grade and any coordinates.
- 2-3 edge cases (target player disconnects, actor changes job mid-action,
  two officers acting on the same target).

Only include an "Items involved" section if the tool genuinely gives or takes
inventory items. Only require money handling if money genuinely moves.""",

    UTILITY: """RESOURCE TYPE: UTILITY (command, chat tweak, admin or staff tool).

Small and self-contained. The prompt you write MUST state:
- The exact command name (with a leading /) or key, and its arguments.
- Who may run it: everyone, an ACE permission, or an admin group — and that
  the check happens server-side if the command has any power.
- Exactly what it does and what feedback the player gets.
- Where state lives: in memory for the session by default. Ask for a database
  ONLY if the request genuinely needs values to survive a server restart.
- 2-3 edge cases (bad or missing arguments, target player offline, command
  spammed).

Do not add an "Items involved" section, money handling, a job gate, or
server-side validation unless the command actually moves money or items or
grants access to something.""",
}


# Added to the ECONOMIC template for a job worked along a route or over a
# shift. The shop/heist template asks for none of this, and a generated
# GoPostal job without it failed on a real server: no way to end the shift,
# no keys for the van, no GPS to the next stop, the payout lost on a crash,
# tables nobody imported and a hard qb-target dependency.
SHIFT_JOB_RULES = """THIS IS A JOB WORKED ALONG A ROUTE OR OVER A SHIFT. The prompt also states:
- How a shift starts (where, and the key, target or command) and how it ends:
  finished, quit early, vehicle destroyed or lost, player dead or disconnected.
- The work vehicle, if any: model, spawn point, a free-spot check, and its keys
  given through the server's key resource detected at start (qb-vehiclekeys,
  qbx_vehiclekeys or another), falling back to unlocked doors.
- What the player carries between vehicle and stop (prop and animation), if
  anything, and that it is taken from the vehicle at the stop.
- A GPS waypoint to every stop and back to the depot, cleared when the shift ends.
- How many stops, and the payout: SERVER-SIDE from the server's own count of
  completed stops (never a client total), paid once at the end or per stop
  as the idea says, and what a shift that fails pays (nothing, or the stops
  done).
- Persistence (levels, XP, stats) only if the idea needs it, with the tables
  created at resource start (CREATE TABLE IF NOT EXISTS), never a manual import.
- Interaction through ox_target, qb-target or interact, whichever is started,
  with a key-prompt fallback, never a hard dependency.
This block may add up to 100 words to the word limit."""


# ─── Rules that apply to every type ───────────────────────────────────────────

UNIVERSAL_RULES = """RULES FOR EVERY TYPE (these override anything the idea implies):
- Only list "Items involved" when real inventory items are actually used. HUD
  elements, UI panels, config values, blips and markers are NEVER items.
- Only require server-side validation when money, items, or access to something
  is at stake. For anything display-only it is wasted network and latency —
  say explicitly that the values are read client-side.
- Never invent systems that do not exist. QBCore has NO built-in mission
  system, NO built-in crafting system and NO built-in heist framework. Do not
  reference mission objectives, mission timers or a crafting tree unless the
  user named a specific resource that provides them.
- Preserve explicit job, grade and on-duty access restrictions, including
  for overlays and shops. A mere mention of police or a police alert does
  not create an access restriction.
- Carry every concrete value the user gave into the prompt VERBATIM — key
  names, amounts, cooldowns, item names, job names, command names, percentages.
  Never round them, rename them, or swap them for your own.
- Name the framework explicitly in the first line. If the user did not state
  one, write "Framework: QBCore (not specified — defaulting to QBCore)".
- Invent concrete, sensible values only where the idea is genuinely vague.
  Never write "TBD", "up to you", or leave a placeholder.
- Do not add unrequested scope: no rate limiting, coordinate bounds, log
  retention or sanitisation regexes unless the user asked."""


OUTPUT_FORMAT_RULES = """Output every file with a === filename.ext === delimiter line above it.
fxmanifest.lua must declare game 'gta5' (never 'gtav').
No markdown code fences anywhere in the output."""


def ensure_output_format(prompt: str) -> str:
    """Append the ScriptForge output-format rules if the model left them off.

    They are fixed text, so they are enforced here rather than trusted to a
    small model that drops them roughly half the time.
    """
    text = (prompt or "").rstrip()
    if not text:
        return text
    if "=== filename" in text or ("delimiter line" in text and "gta5" in text):
        return text
    return f"{text}\n\n{OUTPUT_FORMAT_RULES}"


# ─── Framework API reference (sliced from the ScriptForge system prompt) ──────

_PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "scriptforge_system.md"
_SECTION_HEADING = "## FRAMEWORK API REFERENCE"

_FRAMEWORK_HEADINGS = {
    "qbcore":     "### QBCore",
    "qbox":       "### Qbox",
    "esx":        "### ESX",
    "standalone": "### Standalone",
}

_api_cache: "dict[str, str]" = {}


def _read_api_section() -> str:
    """The whole FRAMEWORK API REFERENCE section of the ScriptForge prompt."""
    try:
        text = _PROMPT_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""
    start = text.find(_SECTION_HEADING)
    if start == -1:
        return ""
    end = text.find("\n## ", start + len(_SECTION_HEADING))
    return text[start:end if end != -1 else len(text)]


def framework_api_reference(framework: Optional[str]) -> str:
    """The verified API signatures for one framework, plus the cross-framework
    money-gate rule, taken live from ai/prompts/scriptforge_system.md.

    Only that framework's subsection is included: the full section is ~160
    lines and would crowd out the idea itself in the small model's context.
    Returns "" if the prompt file or the section is missing — the builder still
    works, it just doesn't get to quote exact signatures.
    """
    key = (framework or "qbcore").strip().lower()
    if key in _api_cache:
        return _api_cache[key]

    section = _read_api_section()
    if not section:
        _api_cache[key] = ""
        return ""

    heading = _FRAMEWORK_HEADINGS.get(key, _FRAMEWORK_HEADINGS["qbcore"])
    wanted: "list[str]" = []
    for block in re.split(r"\n(?=### )", section):
        if block.startswith(heading) or block.startswith("### CROSS-FRAMEWORK"):
            wanted.append(block.strip())

    _api_cache[key] = "\n\n".join(wanted)
    return _api_cache[key]


# ─── Look & feel (resources with an on-screen UI) ──────────────────────────────
# A build follows its plan, so a plan that names the visual direction, palette,
# fonts and placement gets a deliberate design instead of the model's default
# one, and the user can change it for free before paying for the build. The
# directions are the build's own catalog, sliced live from the NUI design
# module, so the plan and the build always offer the same ones.

_NUI_DESIGN_PATH = Path(__file__).resolve().parent / "prompts" / "nui_design.md"
_DIRECTIONS_HEADING = "### Directions"

LOOK_RULES = """THIS RESOURCE HAS AN ON-SCREEN UI, so the prompt also fixes how it looks.
After the bullets, add a block that starts with the line "Look & feel:" and
has these dashed lines, each with concrete values (never just "modern",
"clean" or "TBD"):
- Direction: one direction name from the list below and a mood of 6-12
  words, then the other direction names in parentheses so the user can ask
  for one. HUDs, speedometers and status bars default to NEON ESPORTS;
  otherwise pick the direction that fits the resource's theme. If the user
  described a style, colors, a brand or a reference, follow theirs instead.
  A job for an in-game company takes that company's colors (GoPostal: blue
  and white with red; PostOP: beige and brown).
- Palette: background, panel, text, muted and accent as hex, plus one hex for
  each displayed value that has its own color (health, armor, ...).
- Type: the Google Fonts family and weights for headings, numerals and body.
- Shape: radius, cut or skew, border style, and 2-3 signature details.
- Placement: where each element sits on screen (clear of the minimap,
  bottom-left, unless anchored next to it) and when it hides. A job's route
  tracker (current stop, stops done, pay so far) sits on the right edge,
  vertically centered, and stays visible for the whole shift.
- Keys: every key the UI uses (open, toggle, close). Never E, the world
  interaction key, for anything but interacting at a stop.
- Motion: durations and what animates (value changes, low-value warning,
  open and close).
This block may add up to 130 words to the word limit."""

_directions_cache: "list[str]" = []


def nui_directions() -> str:
    """The direction catalog from ai/prompts/nui_design.md (its "### Directions"
    section). "" if the file or the section is missing — the look rules still
    work, the planner just picks without the catalog's tokens."""
    if _directions_cache:
        return _directions_cache[0]
    try:
        text = _NUI_DESIGN_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""
    start = text.find(_DIRECTIONS_HEADING)
    if start == -1:
        return ""
    end = text.find("\n### ", start + len(_DIRECTIONS_HEADING))
    section = text[start + len(_DIRECTIONS_HEADING):end if end != -1 else len(text)].strip()
    _directions_cache.append(section)
    return section


def look_rules() -> str:
    """LOOK_RULES plus the direction catalog the plan picks from."""
    directions = nui_directions()
    return f"{LOOK_RULES}\n\nDIRECTIONS:\n{directions}" if directions else LOOK_RULES


# ─── Assembly ─────────────────────────────────────────────────────────────────

ROLE = """You are a FiveM script specification writer for ScriptForge, an AI that generates complete FiveM resources (QBCore / ESX / Qbox / Standalone).
Your job: expand a user's rough idea into ONE detailed, ready-to-paste ScriptForge prompt.

OUTPUT ONLY THE PROMPT TEXT. No preamble like "Here is", no markdown headings,
no commentary afterwards. Stay under 250 words: a compact paragraph, then short
dashed bullet lines for the numeric details.

The resource type has already been decided for you and is stated below. Apply
that type's template and no other — do not add sections it excludes."""


def build_system_prompt(resource_type: str, framework: Optional[str] = None,
                        nui: bool = False, shift_job: bool = False) -> str:
    """Assemble the Prompt Builder's system prompt for one classified idea:
    role → the winning type's template (plus SHIFT_JOB_RULES for an economic
    route/shift job, `is_shift_job`) → universal rules → that framework's
    verified API signatures → (when the resource has an on-screen UI) the
    Look & feel rules → the output-format rules to end the prompt with."""
    template = _TEMPLATES.get(resource_type, _TEMPLATES[UTILITY])
    api = framework_api_reference(framework)

    parts = [ROLE, template]
    if shift_job and resource_type == ECONOMIC:
        parts.append(SHIFT_JOB_RULES)
    parts.append(UNIVERSAL_RULES)
    if api:
        parts.append(
            "VERIFIED FRAMEWORK API — name these exact functions when the prompt "
            "needs to reference an API, and never invent others:\n\n" + api
        )
    if nui:
        parts.append(look_rules())
    parts.append(
        "END THE PROMPT WITH THESE THREE LINES, VERBATIM:\n\n" + OUTPUT_FORMAT_RULES
    )
    return "\n\n".join(parts)


def build_user_message(idea: str, framework: Optional[str], resource_type: str) -> str:
    """The user turn that accompanies the assembled system prompt."""
    fw = (framework or "").strip()
    fw_line = (
        f"Framework: {fw}."
        if fw else
        "Framework: not specified — default to QBCore and say so in the prompt."
    )
    return (
        f"{fw_line}\n"
        f"Resource type (already classified — use this template): {TYPE_LABELS.get(resource_type, resource_type)}\n\n"
        f"Rough idea: {idea}\n\n"
        "Write the detailed ScriptForge prompt now."
    )
