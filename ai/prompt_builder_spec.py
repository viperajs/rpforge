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

_ECONOMIC_SIGNALS = (
    r"shop", r"store", r"market", r"sell(?:ing|s)?", r"buy(?:ing|s)?",
    r"purchase", r"price", r"cost", r"pay(?:out|check|ment)?", r"salary",
    r"wage", r"money", r"cash", r"bank", r"black money", r"dirty money",
    r"launder", r"heist", r"rob(?:bery|bing)?", r"steal(?:ing)?", r"theft",
    r"drug", r"weed", r"cocaine", r"meth", r"lsd", r"dealer", r"dealing",
    r"casino", r"gambl(?:e|ing)", r"lottery", r"bet(?:ting)?",
    r"trade", r"trading", r"auction", r"economy", r"reward", r"bounty",
    r"fishing", r"hunting", r"mining", r"farming", r"delivery", r"trucking",
    r"crafting", r"craft", r"loot", r"chop shop", r"scrap", r"invoice",
    # Civilian jobs pay their workers, so they are economic whatever UI they
    # mention: "gopostal job with nui tablet" was UTILITY and "garbage job with
    # a HUD tracker" DISPLAY-ONLY, whose template bans a server.lua.
    r"go ?postal", r"postal", r"post ?op", r"courier", r"parcel", r"package deliver(?:y|ies)",
    r"deliver(?:ing|ed|s)?", r"garbage", r"sanitation", r"trash", r"taxi", r"bus driver",
    r"trucker", r"lumberjack", r"logging", r"miner", r"quarry", r"billing", r"paid",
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
)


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
    stake = bool(_STAKE_RE.search(text))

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
  RemoveMoney / RemoveItem, but a bank payment there (QBCore to -5000, Qbox
  with no floor) and every ESX account go negative instead of failing, so the
  balance is read and checked first. A payout that runs regardless is a
  duplication exploit. Client counts are whole numbers of at least 1.
- A per-player cooldown in seconds (keyed by citizenid/identifier, not the
  server id), and a short anti-spam guard (150-300ms).
- For EVERY server event that grants items or money: the server checks that
  the player stands within a set distance (config.lua) of where that action
  happens (the mine, the counter, the door). A cooldown alone does not stop a
  modified client firing the event from anywhere on the map.
- When items are taken to grant another item, the server checks the player
  can carry the result (CanAddItem / inventory weight) BEFORE removing
  anything, or gives the removed items back if the grant fails.
- Only the steps that exist: if nothing is charged or removed, say "nothing is
  removed"; never invent a removal check for a free action.
- Each timed action: its duration, its animation (dict + clip, or a scenario)
  and any prop held, shown through the framework progress bar.
- If the activity uses a vehicle: spawned by the server with a set plate, keys
  through the key resource the server runs, fuel set, one per player, deleted
  when the activity ends or the player leaves.
- Whether prices/stock live in config.lua or need a database (only if state
  must survive a restart).
- If the activity is illegal: a police ALERT with a chance % and a minimum cop
  count. An alert is not a permission check — do not gate the activity behind
  the police job unless the user explicitly requests that access restriction.
- 2-3 edge cases (player disconnects mid-action, inventory full, double
  trigger / spam clicking).

JOBS WITH A SHIFT OR ROUTE (delivery, courier, garbage, taxi, trucking, mining
runs...) also state, in up to 100 extra words:
- how the shift starts and ends (clock-in point, clock out, on-duty);
- the work vehicle: spawn coord, keys given through the key resource the
  server runs (qb-vehiclekeys, qbx_vehiclekeys, wasabi_carlock... detected)
  for the plate the server set, deleted when the shift ends;
- a GPS route to each stop and back to the depot;
- pay computed on the server and paid once at the end, with a way to collect
  it at the depot if the payment fails;
- database tables created on resource start (CREATE TABLE IF NOT EXISTS), if
  any, so a missed SQL import cannot block the job;
- with a UI: an on-screen tracker (next action, next stop and its distance,
  per-stop progress, money earned so far; timers only on timed runs) and an
  end-of-shift summary with the breakdown.""",

    JOB_GATED: """RESOURCE TYPE: JOB-GATED (police, EMS, mechanic or other job tool).

Access itself is the thing being protected. The prompt you write MUST state:
- The job name and the minimum grade as a NUMBER, and that both are checked
  SERVER-SIDE on every action — the client may hide the UI for convenience,
  but the server must never trust it.
- What the tool actually does, step by step, and how it is triggered (command,
  key, or target zone — name it), with the animation (dict + clip, or a
  scenario) and duration of each timed step.
- Whether an on-duty check applies (QBCore/Qbox expose job.onduty; ESX Legacy
  exposes job.onDuty, checked as ~= false because older ESX has none).
- What the target player sees, if the action affects someone else.
- config.lua entries for the job name, minimum grade and any coordinates.
- 2-3 edge cases (target player disconnects, actor changes job mid-action,
  two officers acting on the same target).
- For a records tool (MDT, dispatch, case files): read people and vehicles
  from the framework's own tables, which hold offline players too (QBCore and
  Qbox `players` charinfo/metadata and `player_vehicles`; ESX `users` and
  `owned_vehicles`), never a copy seeded on spawn; list every table the
  resource creates on start (a flag those tables lack, like stolen, gets its
  own); give every field it shows a write path and who may use it; write a
  player's data through the framework's player object, never an UPDATE on
  its table (an online player's next save overwrites it; QBCore:
  GetPlayerByCitizenId or GetOfflinePlayerByCitizenId, then Save()); make
  "only one" records a unique key with INSERT IGNORE and the affected rows
  (a check-then-insert in a transaction lets two concurrent inserts both
  pass), cleared by DELETE so the key frees, while a value that is set or
  toggled is a plain upsert (INSERT ... ON DUPLICATE KEY UPDATE, never with
  IGNORE, and its row count is no error signal); have each write answer
  the client with its result; and render every stored value as text in the
  NUI, never as HTML.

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
- For a chat replacement: either a theme on the default `chat` resource
  (`chat_theme` in the fxmanifest), or a full replacement that declares
  `provide 'chat'`, keeps its API (`chat:addMessage`, `chat:addSuggestion(s)`,
  `chat:removeSuggestion`, `chat:addTemplate`, `chat:clear`, the cancelable
  `chatMessage` server event, typed /commands run with ExecuteCommand, and
  suggestions for every registered command the player may run, i.e.
  restricted ones filtered by `IsPlayerAceAllowed(src, 'command.' .. name)`)
  so other resources keep working, and says to replace `ensure chat` with it
  in server.cfg. Say which, who sees plain text typed without a /, that
  listeners cancel `chatMessage` with CancelEvent() (checked with
  WasEventCanceled(), never a return value), that a spam limit applies only
  to plain text and the resource's own commands, that `chat:addTemplate`
  markup is rendered as given while every argument is escaped, and that
  every message is otherwise rendered as text, never HTML. The chat box sits
  top-left like the default chat, never bottom-left (the minimap).

Do not add an "Items involved" section, money handling, a job gate, or
server-side validation unless the command actually moves money or items or
grants access to something.""",
}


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
- Do not add unrequested scope: no rate limiting, map-bounds checks, log
  retention or sanitisation regexes unless the user asked. This never drops
  the server-side distance check a reward needs (see the type's rules).
- Name ONE way to interact, never a list of alternatives ("ox_target or
  qb-target or text UI" leaves the build to guess). A resource the user named
  (interact, ox_target, qb-target) is used and listed as a required
  dependency. Otherwise: ox_target when it is started, else qb-target, else
  ox_lib's lib.showTextUI with E, detected at runtime so the resource starts
  on any server.
- A resource that uses a framework's API is never "standalone".
- Every item and job the resource relies on must exist on the server: the
  prompt asks the README for the entries to add (qb-core/shared/items.lua or
  ox_inventory items, qb-core/shared/jobs.lua)."""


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
- Palette: background, panel, text, muted and accent as hex, plus one hex for
  each displayed value that has its own color (health, armor, ...).
- Type: the Google Fonts family and weights for headings, numerals and body.
- Shape: radius, cut or skew, border style, and 2-3 signature details.
- Placement: where each element sits on screen (clear of the minimap,
  bottom-left, unless anchored next to it) and when it hides. A tracker shown
  while driving docks on the right edge, vertically centred (never top or
  centre: the road), stays up for the whole shift, and a key only hides it;
  that key is never E (the interact key and the vehicle horn).
  A job for an in-game company uses that company's colours (GoPostal: blue and
  white with red trim; PostOP: beige and brown).
- Motion: durations and what animates (value changes, low-value warning,
  open and close). A tablet, laptop or phone UI also names the character's
  holding animation and prop while it is open (tablet: dict
  amb@code_human_in_bus_passenger_idles@female@tablet@base, clip base, prop
  prop_cs_tablet), removed on every close path.
This block may add up to 110 words to the word limit."""

# The four lines the user reads to check a plan before paying for the build
# (the ScriptForge Plan step, 2026-10 redesign). The build reads them too, so
# they also pin the file list, event names and config keys it implements.
SUMMARY_RULES = """AFTER THE BULLETS AND ANY OTHER BLOCK, ADD A SUMMARY of exactly these four
lines so the user can check the plan at a glance. Real names only,
comma-separated; write "none" when there are none, and never list a file,
event or dependency the bullets do not need:
Files: every file the resource ships, fxmanifest.lua first
Events: every net event and server callback by its exact name, with its direction (client -> server or server -> client)
Config options: every config.lua key with its default value
Dependencies: the resources that must start first (framework core, ox_lib, oxmysql, a target or inventory resource)
These four lines may add up to 80 words to the word limit."""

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
                        nui: bool = False) -> str:
    """Assemble the Prompt Builder's system prompt for one classified idea:
    role → the winning type's template → universal rules → that framework's
    verified API signatures → (when the resource has an on-screen UI) the
    Look & feel rules → the Files/Events/Config/Dependencies summary → the
    output-format rules to end the prompt with."""
    template = _TEMPLATES.get(resource_type, _TEMPLATES[UTILITY])
    api = framework_api_reference(framework)

    parts = [ROLE, template, UNIVERSAL_RULES]
    if api:
        parts.append(
            "VERIFIED FRAMEWORK API — name these exact functions when the prompt "
            "needs to reference an API, and never invent others:\n\n" + api
        )
    if nui:
        parts.append(look_rules())
    parts.append(SUMMARY_RULES)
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
