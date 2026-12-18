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
one — unless the user sent a screenshot with words that name no type, which
only the model can see (CHOOSE_TYPE).

Pure string analysis: no I/O beyond reading the ScriptForge system prompt for
the framework API reference, no model calls. Unit-tested in
`backend/tests/test_prompt_builder_spec.py`.
"""
import json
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
    r"notification", r"notify (?:ui|resource|script|system)", r"toast", r"crosshair", r"seatbelt icon",
    r"cosmetic", r"status bars?", r"health bar", r"stress bar", r"hunger bar",
    r"thirst bar", r"voice indicator", r"radio indicator", r"scoreboard",
)

# _compile allows a plural "s"; a plural in "ies" is spelled out ("deliveries"
# matched nothing, so "pizza deliveries with a HUD" was DISPLAY-ONLY).
_ECONOMIC_SIGNALS = (
    r"shop", r"store", r"market", r"sell(?:ing|s)?", r"buy(?:ing|s)?",
    r"purchase", r"price", r"cost", r"pay(?:out|check|ment)?", r"salar(?:y|ies)",
    r"wage", r"money", r"cash", r"bank", r"black money", r"dirty money",
    r"launder", r"heist", r"rob(?:bery|beries|bing)?", r"steal(?:ing)?", r"theft",
    r"drug", r"weed", r"cocaine", r"meth", r"lsd", r"dealer", r"dealing",
    r"casino", r"gambl(?:e|ing)", r"lotter(?:y|ies)", r"bet(?:ting)?",
    r"trade", r"trading", r"auction", r"econom(?:y|ies)", r"reward", r"bount(?:y|ies)",
    r"fishing", r"hunting", r"mining", r"farming", r"deliver(?:y|ies)", r"trucking",
    r"crafting", r"craft", r"loot", r"chop shop", r"scrap", r"invoice", r"fee",
    # Money that moves while a HUD or a notification shows it: "money wash with
    # a progress bar HUD" and "taxes taken from bank ... with a notification"
    # were DISPLAY-ONLY (2026-10-10). Not "taxi" (a whole word is matched).
    r"money ?wash(?:ing|ers?)?", r"wash(?:ing)? (?:the |dirty |black )?money", r"tax(?:es|ed|ing)?",
    r"(?:salar(?:y|ies)|wages?) (?:system|script|payments?|payouts?)",
    # Civilian jobs pay their workers, so they are economic whatever UI they
    # mention: "gopostal job with nui tablet" was UTILITY and "garbage job with
    # a HUD tracker" DISPLAY-ONLY, whose template bans a server.lua. "postal"
    # and "logging" alone stay out: a nearest-postal HUD shows map postcodes,
    # and Discord logs pay nobody.
    r"go ?postal", r"postal (?:job|route|van|truck|work(?:er)?|service|deliver(?:y|ies))",
    r"post ?op", r"post(?:man|men)", r"mail ?(?:man|men)", r"mail (?:delivery|route|carrier|truck)",
    r"courier", r"parcel", r"package deliver(?:y|ies)",
    r"deliver(?:ing|ed|s)?", r"garbage", r"sanitation", r"trash", r"rubbish", r"recycl(?:e|ing)",
    r"taxi", r"cab ?driver", r"cabbie", r"rideshare", r"chauffeur",
    r"bus (?:job|driver|route)", r"trucker", r"truck driver",
    r"lumberjack", r"logging (?:job|camp|truck)", r"wood ?cutt(?:er|ing)", r"miner", r"quarr(?:y|ies)",
    r"fisherm[ae]n", r"hunter", r"farmer", r"paper ?boy", r"hot ?dog (?:job|stand|vendor|cart)",
    r"vineyard", r"salvage", r"janitor", r"billing", r"paid",
)

# Things a player owns and keeps: the server checks who opens, takes or spawns
# one, and what they hold persists. "inventory system with a hotbar overlay"
# and "garage menu with notifications" were DISPLAY-ONLY (no server.lua, no
# database). They are stakes, except that a job's own tool keeps its gate:
# "police garage" and "police impound lot" stay JOB-GATED.
_ASSET_SIGNALS = (
    r"inventor(?:y|ies)", r"stash(?:es)?", r"trunk", r"glove ?box(?:es)?", r"garage", r"impound",
    r"housing", r"propert(?:y|ies)", r"apartment", r"(?:vehicle|car) ?keys?",
    r"(?<!local )(?<!client )(?<!browser )(?<!kvp )storage", r"warehouse",
)
# The same words naming no owned thing, removed before _ASSET_RE looks:
# "vehicle properties" are a car's mods and colours (GetVehicleProperties), a
# HUD's "trunk and hood status" shows a car door, and a setting kept "in
# storage" is a HUD's own. Each made a command or a HUD ECONOMIC.
_VEHICLE_PART = r"(?:hood|bonnet|doors?|trunk|boot|windows?)"
# A list of at most seven parts: unbounded, "hood/hood/…" backtracked over the
# rest of the text from every part (quadratic; ClassificationCostTest).
_NOT_OWNED_RE = re.compile(
    r"\b(?:vehicle|veh|car|entity)(?:'s)?[ -]+(?:propert(?:y|ies)|props)\b"
    rf"|\b{_VEHICLE_PART}(?:\s*(?:,|and|&|/|or)\s*(?:the\s+)?{_VEHICLE_PART}){{0,6}}"
    r"\s+(?:status(?:es)?|states?|indicators?|lights?|open(?:ed)?|closed)\b"
    r"|\b(?:resource|settings?|key[- ]?value)[ -]+storage\b"
    r"|\b(?:positions?|settings?|preferences?|layout|config(?:uration)?|options?|theme|scale|size)"
    r"(?:\s+(?:saved|stored|kept|remembered|persisted))?\s+(?:in|to|into)\s+(?:the\s+|its\s+|their\s+)?"
    r"(?:\w+\s+)?storage\b",
    re.IGNORECASE,
)

# Records the server keeps per player while no money moves: a phone's messages
# and contacts, a player's characters, Discord logs (a webhook URL must never
# reach a client). Never DISPLAY-ONLY, which bans a server.lua and a database;
# a UTILITY unless something else is at stake.
_SERVER_RECORD_SIGNALS = (
    r"(?:smart ?)?phone", r"multi[- ]?char(?:acter)?",
    r"character (?:select(?:ion|or)?|creat(?:ion|or)|menu|slots?|switch(?:er)?)",
    r"discord (?:logs?|logging|webhooks?)", r"webhook", r"logging", r"logger",
    # XP, levels and leaderboards a resource keeps, and whatever it is asked
    # to keep in a database ("no database" names none): "XP and leveling
    # system with a level-up notification" and "racing leaderboard saved to
    # the database and a HUD" were DISPLAY-ONLY, which bans both (2026-10-10).
    r"xp (?:system|and levels?|levels?)", r"(?:experience|xp|level(?:ing|ling)?|skills?) system",
    r"level(?:ing|ling)", r"skill tree", r"leaderboards?",
    r"(?:sav|stor|keep|kept|persist|log|writ)\w* (?:\w+ ){0,3}(?:in|to|into) (?:the |a |an |its |their )?"
    r"(?:database|db|sql|mysql|oxmysql)",
    r"(?:with|uses?|using) (?:an? |the )?(?:database|db|sql|mysql|oxmysql)",
)

# A message the server sends every player (an admin announcement): a client
# can't reach the others, and someone must be allowed to send it. "admin
# announcement system that shows a notification banner to every player" was
# DISPLAY-ONLY (2026-10-10). "visible to all players" sends nothing.
_BROADCAST_SIGNALS = (
    r"announc(?:e|es|ed|ing|ements?)", r"broadcast(?:s|ed|ing)?", r"server[- ]wide",
    r"(?:message|alert|notification|announcement|banner|send|sends|sent|sending)s?"
    r" (?:\w+ ){0,3}to (?:every|all)(?: the)? (?:online )?players?",
)

# Police and rescue departments by name. Missing ones read as paid civilian
# work: "sasp job with cuffs and an mdt" and "bcso armory job menu" were
# ECONOMIC, with no job check (2026-10-10).
_DEPARTMENTS = (
    r"bcso", r"lssd", r"sasp", r"sahp", r"swat", r"fib", r"fbi", r"dea", r"(?:state )?trooper",
    r"state police", r"highway patrol", r"park ranger", r"detective", r"dispatcher", r"coroner",
    r"medical examiner", r"(?:prison )?warden", r"fire ?fighter", r"fire (?:department|rescue|station)",
    r"lsfd", r"safd",
)
# The services themselves — who a job tool is for, not what it does.
_SERVICE_ROLES = (
    r"police", r"cop", r"officer", r"pd", r"lspd", r"sheriff", r"ems", r"ambulance",
    r"medic", r"paramedic", r"doctor", r"hospital", r"mechanic",
    r"tow truck", r"towing", r"judge", r"lawyer", r"doj", r"prison guard",
) + _DEPARTMENTS

_JOB_SIGNALS = _SERVICE_ROLES + (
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
    # Money sent, an item used up, a fine charged (2026-10-10: each was
    # DISPLAY-ONLY next to a "notification").
    r"send(?:s|ing)? (?:(?:the|some|an?|your|their|his|her|my) )?(?:money|cash|items?)",
    r"(?:usable|useable|consumable) items?", r"consumables?",
    r"us(?:e|es|ed|ing) (?:an? |the |your )?(?:\w+[ -])?items?",
    r"fin(?:e|es|ed|ing) (?:\w+ ){0,2}(?:drivers?|players?|people|speeders?|offenders?|citizens?|them)",
    r"issu(?:e|es|ed|ing) (?:\w+ ){0,2}(?:fines?|tickets?|bills?)",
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
_ASSET_RE = _compile(_ASSET_SIGNALS)
_SERVER_RECORD_RE = _compile(_SERVER_RECORD_SIGNALS)
_BROADCAST_RE = _compile(_BROADCAST_SIGNALS)

# These can be values displayed by a HUD; naming them does not move funds.
_DISPLAY_VALUE_SIGNALS = {
    r"money", r"cash", r"bank", r"black money", r"dirty money",
    r"salar(?:y|ies)", r"wage",
}
_ECONOMIC_ACTIVITY_RE = _compile(
    signal for signal in _ECONOMIC_SIGNALS if signal not in _DISPLAY_VALUE_SIGNALS
)
_JOB_ACCESS_RE = re.compile(
    r"\b(?:restricted|limited|exclusive)\s+to\b"
    r"|\bjob[- ](?:locked|gated|restricted)\b"
    r"|\b(?:police|cops?|officers?|ems|medics?|mechanics?|sheriff|" + "|".join(_DEPARTMENTS) + r")s?[- ]only\b"
    r"|\b(?:only|exclusively)\s+for\s+(?:on[- ]duty\s+)?"
    r"(?:police|cops?|officers?|ems|medics?|mechanics?|sheriff|" + "|".join(_DEPARTMENTS) + r")\b"
    r"|\bfor\s+on[- ]duty\s+(?:police|officers?|ems|medics?)\b",
    re.IGNORECASE,
)


# Any other "<noun> job" (pilot job, vineyard job) is civilian work that pays
# per task, like the list above. Not when the noun is a service job (police,
# EMS: JOB-GATED, also as the end of "tow truck job") or part of one ("police
# cadet job", "ems duty toggle job"), a displayed value, a determiner or a
# style word ("HUD showing your job", "cash bank job", "minimal job hud"),
# someone's job ("the user's job"), or the phrase is job administration ("job
# center", "job grades"). A noun runs at most 41 characters: unbounded, a
# hyphen chain ("x-x-x-…") backtracked over the rest of the text from each of
# its words (quadratic; ClassificationCostTest).
_NOUN_JOB_RE = re.compile(
    r"\b([a-z][a-z'-]{0,40})[- ]jobs?\b"
    r"(?![- ](?:cent(?:er|re)|listings?|lists?|board|selector|selection|creator|builder"
    r"|systems?|manager|management|applications?|grades?|names?|labels?|titles?|icons?"
    r"|info|changer|switcher)\b)",
    re.IGNORECASE,
)
# Bulgarian word order puts the noun after the job: "работа за куриер" reaches
# the classifier as "job for courier".
_JOB_FOR_RE = re.compile(r"\bjobs?\s+for\s+(?:an?\s+|the\s+)?([a-z][a-z'-]*)", re.IGNORECASE)
# A service role up to three words before "job" (not across "and", "with"…),
# a hyphen separating words too ("police-cadet-job"). Searched in the
# _SERVICE_JOB_WINDOW characters before a "<noun> job" only: the whole text
# before each one made a long text of them quadratic.
_SERVICE_JOB_RE = re.compile(
    r"(?<![\w])(?:" + "|".join(_SERVICE_ROLES) + r")s?"
    r"(?:[ -]+(?!(?:and|or|but|with|without|for|of|to|in|on|at|by|from|plus|then|the|an?)\b)[a-z][a-z']*){0,3}"
    r"[- ]jobs?$",
    re.IGNORECASE,
)
_SERVICE_JOB_WINDOW = 160

_NOT_A_JOB_NOUN = frozenset("""
    a an the this that these those my your our their his her its any every each
    some no one own whose which what and or of for with without in on at by to
    from about per plus than as into via vs then show shows showing shown display
    displays displaying displayed set sets setting change changes changing select
    selects selecting choose chooses pick picks get gets getting give gives giving
    take takes taking is are be has have current active assigned selected required
    allowed whitelist whitelisted restricted gated locked new old main primary first
    second secondary other another multiple multi dual previous next same different
    good great nice best player players character cash bank money health armor
    armour hunger thirst stamina stress oxygen fuel speed gang grade id name voice
    radio level rank status time date street location zone qbcore qb esx qbox qbx
    standalone fivem framework legacy core server all everyone everybody anyone
    anybody people users admin admins staff moderator mod dev developer debug test
    testing members citizens civilians
    user member citizen civilian person persons someone somebody target targets
    employee employees individual
    minimal minimalist minimalistic modern clean simple small big large tiny compact
    custom fancy sleek basic cool pretty beautiful stylish elegant futuristic retro
    animated detailed advanced improved better dynamic responsive premium
    lightweight optimized colorful colourful realistic smooth unique transparent
""".split())


def _civilian_job(text: str) -> bool:
    job_ends = None  # where a job signal ends ("tow truck"), found once per text
    for match in (*_NOUN_JOB_RE.finditer(text), *_JOB_FOR_RE.finditer(text)):
        word = match.group(1).lower()
        noun = re.sub(r"'s?$", "", word)
        if (len(noun) > 2 and noun == word and noun not in _NOT_A_JOB_NOUN
                and not _JOB_RE.fullmatch(noun) and not _DISPLAY_RE.fullmatch(noun)):
            if job_ends is None:
                job_ends = {m.end() for m in _JOB_RE.finditer(text)}
            if match.end(1) not in job_ends and not _SERVICE_JOB_RE.search(
                    text, max(0, match.start() - _SERVICE_JOB_WINDOW), match.end()):
                return True
    return False


def _classify(text: str) -> Optional[str]:
    """classify_resource_type, or None when the text matches no signal at all."""
    display = bool(_DISPLAY_RE.search(text))
    economic = bool(_ECONOMIC_RE.search(text))
    job = bool(_JOB_RE.search(text))
    utility = bool(_UTILITY_RE.search(text))
    stake = bool(_STAKE_RE.search(text)) or _civilian_job(text)
    asset = bool(_ASSET_RE.search(_NOT_OWNED_RE.sub(" ", text)))
    records = bool(_SERVER_RECORD_RE.search(text))
    broadcast = bool(_BROADCAST_RE.search(text))

    if display and not (_ECONOMIC_ACTIVITY_RE.search(text) or stake or asset or records or broadcast):
        return JOB_GATED if job and _JOB_ACCESS_RE.search(text) else DISPLAY_ONLY
    if economic or stake:
        return ECONOMIC
    if job:
        return JOB_GATED
    if asset:
        return ECONOMIC
    # A display word gets here only next to server records (a phone) or a broadcast.
    return UTILITY if (utility or records or broadcast or display) else None


def classify_resource_type(idea: str) -> str:
    """Classify a rough idea into exactly one resource type.

    Displayed balances are not economic actions. Explicit job restrictions
    take priority over the display template; an incidental "police HUD" does
    not imply a restriction. Actual economic flows retain their charge and
    reward safeguards, including when a job restriction is also requested.
    A paid civilian job is an economic flow even when it has a HUD or tracker,
    and an owned thing (inventory, garage, keys) is a stake unless a job's
    tool. Nothing that keeps server records is display-only.
    """
    return _classify(idea or "") or UTILITY


# Revisions may move a plan's type up this ladder, never down it.
_TYPE_RANK = {DISPLAY_ONLY: 0, UTILITY: 1, JOB_GATED: 2, ECONOMIC: 3}


def at_least(resource_type: Optional[str], floor: Optional[str]) -> Optional[str]:
    """`resource_type`, or `floor` when that ranks higher (or the type is None)."""
    found = [t for t in (resource_type, floor) if t in _TYPE_RANK]
    return max(found, key=_TYPE_RANK.__getitem__) if found else None


def classify_requests(requests: "list[str]", floor: Optional[str] = None) -> Optional[str]:
    """The type of a plan from the user's idea and every revision since
    (oldest first), read together, so "add payments" lifts a HUD to ECONOMIC.
    Never below what the idea alone classifies as, nor below `floor` (the
    type an earlier plan states on its first line, plan_resource_type): "add a
    clock" turned a police MDT, an inventory and a /report command into HUDs,
    whose template bans the server side they need. None when no text matches
    any signal and there is no floor."""
    requests = [r for r in requests if r] or [""]
    found = [t for t in (_classify("\n".join(requests)), _classify(requests[0]), floor) if t in _TYPE_RANK]
    return max(found, key=_TYPE_RANK.__getitem__) if found else None


# ─── Per-type templates ───────────────────────────────────────────────────────
# Each template is what the model must produce for that type, and — just as
# importantly — what it must not mention.

# A job with a workplace (police, mechanic, a taxi company) is ECONOMIC when
# money or owned things move and JOB-GATED when only access is; both
# templates end with the same block (WORKPLACE_RULES) — until 2026-11-09
# the planner invented which parts a workplace has and how each is guarded.
WORKPLACE_HEADING = "JOBS WITH A WORKPLACE"
WORKPLACE_RULES = """

JOBS WITH A WORKPLACE (police, EMS, mechanic, a taxi company...: a duty
terminal, boss menu, society account, storage, garage, outfits or job shop)
also state, for the parts the idea asks for, in up to 120 extra words:
- each location in config.lua and ONE server-side check every handler reuses:
  the caller stands within a set distance of a point of that type belonging
  to THEIR job; duty changes only there, and a duty the server does not know
  is off;
- grade permissions as a config.lua matrix (Config.Permissions[job][grade] =
  {'hire', 'withdraw', 'storage', ...}; the boss grade has all), checked
  server-side before every privileged action; hire, fire and promote act only
  on a member of the caller's job, never the caller, holding a grade below the
  caller's, to a grade not above the caller's; grades come from the
  framework's own job table;
- society money through the framework's society account, balance read first,
  and a ledger table (who, what, amount, reason, time) written for every
  movement and every hire/fire/promote, shown in the boss menu;
- storage as a stash registered to the job (ox_inventory groups = {[job] =
  minGrade}; qb-inventory opened by the server after the job and distance
  check), lockers owned by the player's identifier;
- the garage as a table (job, plate unique, model, stored/out, mods, fuel):
  spawning claims the row with UPDATE ... WHERE state = 'stored' before the
  server creates the vehicle, mods come from the row, parking accepts only an
  'out' plate near the player;
- the shop's catalogue in config.lua; the client sends names and counts."""

# Cuff, jail, bill, revive, a staff bring: one player's client asks the server
# to do something to another. In a pack of commercial police, ambulance and
# report resources (docs/script-pack-study.md) each was an event that relayed
# the id it was sent and asked nothing of the sender; the planner had no
# words for it. Both job templates end with this block, after the workplace one.
PLAYER_ACTION_HEADING = "ACTIONS ON ANOTHER PLAYER"
PLAYER_ACTION_RULES = """

ACTIONS ON ANOTHER PLAYER (cuff, drag, escort, search, jail, fine or bill,
revive, heal, carry, put in a vehicle; a staff tool's bring or freeze) also
state, for the ones the idea asks for, in up to 110 extra words:
- the client sends the other player's server id and nothing else, and ONE
  server-side check every such handler reuses: who the caller is (job, grade
  and duty, or the staff permission), that the two players stand within a
  set distance (config.lua) by the server's own coordinates, and that the
  target is in the state the action needs;
- that state (cuffed, escorted, dead, jailed) is a table the server alone
  writes and clears when either player leaves; the target's client plays what
  the server tells it and never reports its own release;
- a fine or bill is a config.lua entry or an amount inside config limits,
  paid to the job's society after a balance read: never an amount, society or
  identifier the client sends as it is;
- jail keeps its release time in the database, counted by the server, and
  survives a reconnect;
- in a death system the death screen, the respawn and the distress call are
  every player's and only treating someone else is the job's: the server
  records who is down and since when, a respawn or revive happens when the
  server says so (the timer passed, a medic who passed the check and whose
  item was taken, an admin), and a revive reward is paid once per death from
  config.lua."""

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
  GTA's own HUD has only these to replace: the cash and bank display, and
  the vehicle name, area and street lines. It has NO native speedometer,
  fuel, hunger or thirst display, and the health and armour bars under the
  minimap stay unless the user asks. Name the parts in words, never by
  number.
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
- For a notification resource other scripts call: one client export and one
  client event with the same arguments (title, message, duration, type), so
  a server script reaches it with TriggerClientEvent and no server.lua is
  needed; the types it styles and what an unknown type falls back to; the
  shortest and longest duration it accepts; how many show at once, and that
  each one gets its own id from a counter (a random id repeats); title and
  message rendered as text, never HTML; where the position a player picked
  is saved (SetResourceKvp).

This type MUST NOT include, and the prompt must not ask for:
- a server.lua, any server event, or any server-side validation — there is no
  stake to protect and a round trip would only add latency and network cost
  (the one exception: a Disconnect button needs a server event that calls
  DropPlayer, because a client cannot run the disconnect command)
- an "Items involved" section — HUD elements, bars and icons are NOT inventory
  items and must never be listed as such
- a database, oxmysql, or any persistence
- a job or grade restriction (a "police HUD" is still just a HUD)""",

    ECONOMIC: """RESOURCE TYPE: ECONOMIC (shop, job payout, heist, selling, crafting for profit, an owned inventory, stash, garage, property or keys).

Money, items or owned things change hands, so the server decides everything.
The prompt you write MUST state:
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
- Whenever something is charged or taken to give something else (a purchase,
  a craft, a sale), the server checks the player can carry the result
  (CanAddItem / inventory weight) BEFORE it charges or removes anything, so
  nothing ever has to be given back. Never plan a refund or rollback step.
- Only the steps that exist: if nothing is charged or removed, say "nothing is
  removed"; never invent a removal check for a free action.
- Each timed action: its duration, its animation — what the player is seen
  doing, in plain words (kneeling to search, typing on a keypad, carrying a
  box) — and any prop held, shown through the framework progress bar. Write
  a scenario name or an animation dictionary only when the user gave one:
  the build picks one that exists.
- If the activity uses a vehicle: spawned by the server with a set plate, keys
  through the key resource the server runs, fuel set, one per player, deleted
  when the activity ends or the player leaves.
- Whether prices/stock live in config.lua or need a database (only if state
  must survive a restart).
- For owned things (inventory, stash, trunk, garage, property, vehicle keys):
  the server checks on every open, take, store or spawn that the player owns
  it or was given access (by citizenid/identifier, never an owner, plate or id
  the client sends); ownership and stored contents persist in the database;
  using what the player already owns needs only the anti-spam guard, no
  cooldown.
- If the activity is illegal: a police ALERT with a chance % and a minimum cop
  count. An alert is not a permission check — do not gate the activity behind
  the police job unless the user explicitly requests that access restriction.
- 2-3 edge cases (player disconnects mid-action, inventory full, double
  trigger / spam clicking).

JOBS WITH A SHIFT OR ROUTE (delivery, courier, garbage, taxi, trucking, mining
runs...) also state, in up to 100 extra words:
- how the shift starts and ends (clock-in point, clock out, on-duty);
- the work vehicle: spawn coord, keys given through the server's vehicle-key
  resource (detected at runtime; the build picks its API) for the plate the
  server set, deleted when the shift ends;
- a GPS route to each stop and back to the depot;
- pay computed on the server and paid once at the end, with a way to collect
  it at the depot if the payment fails;
- database tables created on resource start (CREATE TABLE IF NOT EXISTS), if
  any, so a missed SQL import cannot block the job;
- with a UI: an on-screen tracker (next action, next stop and its distance,
  per-stop progress, money earned so far; timers only on timed runs) and an
  end-of-shift summary with the breakdown.""" + WORKPLACE_RULES + PLAYER_ACTION_RULES,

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
inventory items. Only require money handling if money genuinely moves.""" + WORKPLACE_RULES + PLAYER_ACTION_RULES,

    UTILITY: """RESOURCE TYPE: UTILITY (command, chat tweak, admin or staff tool, phone, character selection).

Small and self-contained. The prompt you write MUST state:
- The exact command name (with a leading /) or key, and its arguments.
- Who may run it: everyone, an ACE permission, or an admin group — and that
  the check happens server-side if the command has any power.
- Exactly what it does and what feedback the player gets.
- Where state lives: in memory for the session by default. Ask for a database
  ONLY if the request genuinely needs values to survive a server restart.
- For a phone or character selection: the records it keeps (messages,
  contacts, characters) persist in the database, and the server checks each
  one belongs to the player (citizenid/license from the source, never an id
  the client sends) before showing, changing or deleting it.
- For a staff tool (reports, an admin menu): every action re-checks the
  caller's permission on the server (an ACE, or the framework's admin group),
  never the menu being hidden; a list that holds other players' data is sent
  to staff only, and each player gets their own entries; text a player writes
  has a length limit and a per-player rate limit and is shown as text; closed
  entries leave memory.
- For character creation, selection or a spawn selector: names, date of
  birth and height are validated on the server within the limits the database
  columns have; the slot is checked against the player's slot count on every
  pick, and a character is picked only while none is loaded; a starter pack
  is given once per character, recorded in the database; a routing bucket
  changes when the server's own state says so, never because the client asks;
  spawn points come from config.lua, the last position from the framework's
  saved coordinates, and a player the server knows is dead spawns only there.
- For a death or respawn system: the server records who is down and since
  when (kept across a reconnect), and a respawn or revive happens only when
  it says so: the timer passed, or a medic or admin the server checked.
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
  say explicitly that the values are read client-side. A database row is
  never client-side: a list that comes from the database (owned vehicles,
  records) is one server callback that reads the caller's own rows.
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
- Never name what you cannot verify. An export, a native's numeric id (a HUD
  component, a control, a blip sprite), an event of another resource, an
  animation dictionary, a ped or prop model, a database table or column may
  appear ONLY when the user wrote it, the VERIFIED FRAMEWORK API below has
  it, or these rules name it. Otherwise say what must happen in plain words
  ("give the keys through the server's key resource", "hide the native cash
  display") and leave the API to the build.
- Use what the framework already has before creating anything: its own
  tables for players and owned vehicles (QBCore and Qbox: `players`,
  `player_vehicles`; ESX: `users`, `owned_vehicles`), its own money, item
  and job functions. A new table only for data no framework table holds.
  Never ALTER a framework's table or add a column to it, and name only the
  columns the VERIFIED FRAMEWORK API lists. A stored vehicle's condition
  (mods, fuel, engine and body health) is saved and restored the way the
  framework's own garages do it, never as a second copy: say that in plain
  words and leave the columns to the build. A value only the client knows
  (fuel) is clamped to 0-100 by the server.
- Say each fact once. The paragraph says what the resource does; the bullets
  add the numbers and rules it did not; the summary lines only list names.
  Never repeat the paragraph as bullets (a value's data source is written
  once), and never give one config key a bullet of its own. No pixel sizes
  or screen coordinates.
- A rule of the type that does not apply to this resource is left out. Never
  write that something is absent, irrelevant or not needed ("no items
  involved", "inventory weight irrelevant", "no cooldown needed") unless a
  rule asks for exactly that sentence.
- Write decisions only: no alternatives, corrections or second thoughts
  ("or", "actually", "alternatively") — decide, then state it.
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
# A build follows its plan, and a UI is built on the UI kit (backend/ui_kit.py):
# finished components in six styles. So the plan only picks — a base, a style,
# where things go, and what the user asked for — and the user can change the
# pick for free before paying for the build. Until 2026-12-03 the plan wrote
# the design out (hex palette, fonts, shapes, "signature details", motion):
# the planner copied a direction's tokens, invented pixel coordinates, and the
# build followed them literally into three unrelated boxes. The names come
# from the kit's own catalog, so a plan can only name what the build has.

_KIT_CATALOG_PATH = Path(__file__).resolve().parent / "ui_kit" / "themes.json"

LOOK_RULES = """THIS RESOURCE HAS AN ON-SCREEN UI. It is built on RP Forge's UI kit: finished
components, styles and layouts, so the prompt only CHOOSES a look — it never
designs one. After the bullets, add a block that starts with the line
"Look & feel:" and has exactly these five dashed lines:
- Base: the kind of screen, from the BASES below, by its name (two names
  joined with "and", in the order of BASES, when the resource has both, e.g.
  a HUD with a menu).
- Style: one style name from the STYLES below (for a HUD, one marked
  "(HUD)": made to sit over the game),
  then, if you pick one, ", <ACCENT> accent" with one of that style's
  accents, a dash, its look in 6-12 plain words, then two or three other
  style names in parentheses so the user can ask for one. Pick the style
  whose "suits" fits the resource. If the user described a style, colours, a
  brand or a reference, pick the closest style, no accent, and put their
  wishes on the Custom line.
- Variant: the layout of each base from the VARIANTS below, by its name, a
  dash, its look in a few plain words, then one or two other layouts of that
  base in parentheses; for two bases, the two layouts joined with "and" in
  the Base line's order. A HUD may add "with a <NAME> speedometer" from the
  SPEEDOMETERS. Pick the layout whose "suits" fits; one the user described
  wins.
- Layout: one or two plain sentences: what is on screen, where, and when it
  shows and hides. This line is the ONLY place a position is written: never
  repeat it as bullets. Places are words only: top-left, top-centre,
  top-right, middle-left, middle-right, bottom-centre, bottom-right, "beside
  the minimap" (the bottom-left corner is the minimap's); a menu opens
  centred or docked to the left or right. A menu is the kit's panel: a
  header (title, the player's balances when money is spent, close), optional
  tabs, then cards (things with a price) or rows (records with a status), an
  optional side column (a cart, the selected record) and an optional footer.
  Say which of those it has and what each holds; the Variant arranges them.
  Unless the user placed things, a HUD uses its Variant's arrangement:
  status values beside the minimap, money (with job and id when shown)
  top-right, the speedometer with fuel and engine bottom-right while
  driving, street and compass top-centre, notifications middle-right, a
  progress bar bottom-centre. A tracker shown while driving docks on the
  right edge, vertically centred (never top or centre: the road), stays up
  for the whole shift, and a key only hides it; that key is never E (the
  interact key and the vehicle horn).
- Custom: only what the user asked for about the look, in their words — a
  colour, a font, a position, a title. A job for an in-game company uses
  that company's colours (GoPostal: blue and white with red trim; PostOP:
  beige and brown). "none" when there is nothing.
The kit already has the colours, fonts, sizes, shapes, arrangements and
animations of every style and layout: never write hex codes, pixel or rem
values, font names, radii, glows or timings the user did not give, and never
describe how a part is drawn (bars, rings, circles, segments, badges) unless
the user used that word or it is a Variant's name. Name what is shown
("health, armour, hunger and thirst", "speed and fuel"), not how.
A tablet, laptop or phone UI also states, in the bullets, the character's
holding animation and prop while it is open (tablet: dict
amb@code_human_in_bus_passenger_idles@female@tablet@base, clip base, prop
prop_cs_tablet), removed on every close path.
The UI's files are html/index.html, html/style.css and html/script.js (the
kit's own stylesheet is added by the server: never list it). Config toggles
for what the UI shows are written once, on the "Config options" line.
This block may add up to 90 words to the word limit."""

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

_catalog_cache: "list[str]" = []


def nui_directions() -> str:
    """The UI kit's bases, styles (with their accents), layouts and
    speedometers as the plan picks from them (ai/ui_kit/themes.json — the
    build maps the same names onto the kit, so a plan can only name what
    exists). "" if the file is missing: the look rules still work, the
    planner just picks without the catalog."""
    if _catalog_cache:
        return _catalog_cache[0]
    try:
        catalog = json.loads(_KIT_CATALOG_PATH.read_text(encoding="utf-8"))
        accents = {a["key"]: a["name"] for a in catalog["accents"]}
        base_names = {b["key"]: b["name"] for b in catalog["bases"]}
        bases = "\n".join(f"- {b['name']}: {b['for']}." for b in catalog["bases"])
        styles = "\n".join(
            f"- {t['name']}{' (HUD)' if t['hud'] else ''}: {t['look']}. Suits {t['suits']}."
            + (f" Accents: {', '.join(accents[a] for a in t['accents'])}." if t["accents"] else "")
            for t in catalog["themes"])
        variants = "\n".join(f"- {base_names[base]}: " + "; ".join(f"{v['name']} — {v['look']} (suits {v['suits']})"
                                                                for v in items)
                             for base, items in catalog["variants"].items())
        speedos = "; ".join(f"{v['name']} — {v['look']}" for v in catalog["speedos"])
    except (OSError, ValueError, KeyError):
        return ""
    text = (f"BASES:\n{bases}\n\nSTYLES:\n{styles}\n\n"
            f"VARIANTS:\n{variants}\n\nSPEEDOMETERS: {speedos}.")
    _catalog_cache.append(text)
    return text


def look_rules() -> str:
    """LOOK_RULES plus the bases and styles the plan picks from."""
    catalog = nui_directions()
    return f"{LOOK_RULES}\n\n{catalog}" if catalog else LOOK_RULES


# ─── Assembly ─────────────────────────────────────────────────────────────────

_ROLE_TASK = """You are a FiveM script specification writer for ScriptForge, an AI that generates complete FiveM resources (QBCore / ESX / Qbox / Standalone).
Your job: expand a user's rough idea into ONE detailed, ready-to-paste ScriptForge prompt.

OUTPUT ONLY THE PROMPT TEXT. No preamble like "Here is", no markdown headings,
no commentary afterwards. Stay under 250 words: a compact paragraph, then short
dashed bullet lines for the numeric details."""

ROLE = _ROLE_TASK + """

The resource type has already been decided for you and is stated below. Apply
that type's template and no other — do not add sections it excludes."""


# ─── The planner picks the type (a screenshot with too few words) ─────────────
# The classifier reads only words. "Make this for my server" sent with a shop
# screenshot matched none and fell back to UTILITY ("in memory by default, no
# server validation") for a shop. When a turn's words match no signal at all
# but the planner can see a screenshot, it picks the type with the same
# criteria and states it on the plan's first line. Every plan carries that
# line, the type Python decided too (ai_generator._plan_result), and every
# later revision reads it back as its floor (classify_requests).

TYPE_LINE = "Resource type:"

# Most important first: when two fit, the earlier wins (the classifier's order).
_PRECEDENCE = (ECONOMIC, JOB_GATED, UTILITY, DISPLAY_ONLY)

_CHOICE_CRITERIA = {
    ECONOMIC: """- ECONOMIC: money, items or owned things change hands or are kept (prices, a
  buy or sell button, a cart, an inventory, stash, garage, property or keys).""",
    JOB_GATED: """- JOB-GATED: a tool for one job (police, EMS, mechanic: an MDT, dispatch);
  access is what is protected.""",
    UTILITY: """- UTILITY: a command, chat, admin or staff tool, a phone or character selection.""",
    DISPLAY_ONLY: """- DISPLAY-ONLY: shows the player values they already have (HUD, speedometer,
  status bars, notifications) and changes nothing.""",
}


def _choice_types(floor: Optional[str]) -> "list[str]":
    """The types the planner may pick, in precedence order: all of them, or
    `floor` and the ones above it."""
    return [t for t in _PRECEDENCE if floor is None or _TYPE_RANK[t] >= _TYPE_RANK[floor]]


def _choose_type(floor: Optional[str] = None) -> str:
    types = _choice_types(floor)
    names = [TYPE_LABELS[t] for t in types]
    if floor is None:
        intro = ("THE RESOURCE TYPE IS NOT DECIDED YET: the user's words name none, so decide\n"
                 "it from the screenshot. Exactly one of:")
    else:
        intro = (f"THE RESOURCE TYPE IS NOT DECIDED YET: the user's words call for at least\n"
                 f"{TYPE_LABELS[floor]}, but only the screenshot shows all the resource does (a buy\n"
                 f"button, a cart, a job's tool), so decide it from both. Exactly one of\n"
                 f"these, never one below {TYPE_LABELS[floor]}:")
    return "\n".join([
        intro, *(_CHOICE_CRITERIA[t] for t in types),
        "When more than one fits, the first in this list wins: a HUD with a buy button\n"
        "is ECONOMIC. A job named on a display (a police HUD) or an alert to the police\n"
        "does not make it JOB-GATED, unless the screen says only that job may use it.",
        f'The FIRST line of the prompt is "Resource type: <TYPE>" with the type you\n'
        f'picked ({", ".join(names[:-1])} or {names[-1]}); the framework line comes\n'
        "right after it. Then apply that type's template below and no other — do not\n"
        "add sections it excludes.",
    ])


CHOOSE_TYPE = _choose_type()

# The line as a plan states it, bold or bulleted markers allowed.
_TYPE_LINE_RE = re.compile(
    r"^[\s>*_#`-]*resource type[*_`\s]*:[*_`\s]*(display[- _]?only|economic|job[- _]?gated|utility)\b[^\n]*$",
    re.IGNORECASE)
_TYPE_BY_NAME = {re.sub(r"[^a-z]", "", t.lower()): t for t in RESOURCE_TYPES}


def _head_lines(plan: str) -> "list[int]":
    """Indexes of a plan's first three non-empty lines: where its header sits."""
    lines = (plan or "").splitlines()
    return [i for i, line in enumerate(lines) if line.strip()][:3]


def plan_resource_type(plan: Optional[str]) -> Optional[str]:
    """The type a plan states on its "Resource type:" line (one of its first
    three lines), None when it states none."""
    lines = (plan or "").splitlines()
    for i in _head_lines(plan or ""):
        m = _TYPE_LINE_RE.match(lines[i])
        if m:
            return _TYPE_BY_NAME[re.sub(r"[^a-z]", "", m.group(1).lower())]
    return None


# The framework line ("Framework: QBCore. Build …"), which CHOOSE_TYPE puts
# right after the type line, when the planner runs it onto that line.
_RUN_ON_FRAMEWORK_RE = re.compile(r"[*_`]*framework[*_`\s]*:", re.IGNORECASE)


def _without_type(line: str) -> Optional[str]:
    """A head line with its type stated: None when it is the type line (what
    follows the type explains it), else the framework line run onto it."""
    m = _TYPE_LINE_RE.match(line)
    if not m:
        return line
    run_on = _RUN_ON_FRAMEWORK_RE.search(line, m.end(1))
    return line[run_on.start():].strip() if run_on else None


def with_type_line(plan: str, resource_type: str) -> str:
    """`plan` opening with the line "Resource type: <TYPE>": a type line the
    planner wrote in its header is replaced (a framework line run onto it
    stays), otherwise the line is added."""
    lines = (plan or "").splitlines()
    head = set(_head_lines(plan or ""))
    rest = [line if i not in head else _without_type(line) for i, line in enumerate(lines)]
    body = "\n".join(line for line in rest if line is not None).strip()
    line = f"{TYPE_LINE} {TYPE_LABELS[resource_type]}"
    return f"{line}\n{body}" if body else line


def _assemble(head: "list[str]", framework: Optional[str], nui: bool) -> str:
    api = framework_api_reference(framework)
    parts = [*head, UNIVERSAL_RULES]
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


def build_system_prompt(resource_type: str, framework: Optional[str] = None,
                        nui: bool = False) -> str:
    """Assemble the Prompt Builder's system prompt for one classified idea:
    role → the winning type's template → universal rules → that framework's
    verified API signatures → (when the resource has an on-screen UI) the
    Look & feel rules → the Files/Events/Config/Dependencies summary → the
    output-format rules to end the prompt with."""
    template = _TEMPLATES.get(resource_type, _TEMPLATES[UTILITY])
    return _assemble([ROLE, template], framework, nui)


def build_choice_system_prompt(framework: Optional[str] = None, nui: bool = False,
                               floor: Optional[str] = None) -> str:
    """build_system_prompt for a plan whose type the planner picks from a
    screenshot: the type criteria and the first-line rule (CHOOSE_TYPE), then
    every template in precedence order instead of one. With `floor`, the
    type the user's words already call for, only that type and the ones
    above it are offered."""
    templates = [_TEMPLATES[rtype] for rtype in _choice_types(floor)]
    return _assemble([_ROLE_TASK, _choose_type(floor), *templates], framework, nui)


def build_user_message(idea: str, framework: Optional[str], resource_type: Optional[str],
                       floor: Optional[str] = None, recent_looks: "tuple[str, ...]" = ()) -> str:
    """The user turn that accompanies the assembled system prompt
    (`resource_type` None: the planner picks it, never below `floor`,
    build_choice_system_prompt). `recent_looks` (ui_kit.Look labels) are the
    looks this account's last UIs shipped with, given only when the user said
    nothing about the look: one line here, never in the cached system block."""
    fw = (framework or "").strip()
    fw_line = (
        f"Framework: {fw}."
        if fw else
        "Framework: not specified — default to QBCore and say so in the prompt."
    )
    type_line = (
        f"Resource type (already classified — use this template): {TYPE_LABELS.get(resource_type, resource_type)}"
        if resource_type else
        f'Resource type: not classified — pick it from the screenshot and state it on the first "{TYPE_LINE}" line.'
        if floor is None else
        f'Resource type: at least {TYPE_LABELS[floor]} from the words — pick it from the screenshot and state it '
        f'on the first "{TYPE_LINE}" line.'
    )
    recent = (f"Recent looks (this account's last UIs): {'; '.join(recent_looks)}. Pick a Style and Variant "
              "that together are none of these.\n" if recent_looks else "")
    return (
        f"{fw_line}\n"
        f"{type_line}\n"
        f"{recent}\n"
        f"Rough idea: {idea}\n\n"
        "Write the detailed ScriptForge prompt now."
    )
