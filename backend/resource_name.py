"""The one resource-folder name a generation is known by.

The README's `ensure <name>` line, the downloaded zip's folder and the Deploy
to Server folder all come from resource_name(), so the install instructions
always name the folder the user actually has. script_title() is the human
title that name falls back to. Pure — no I/O, no framework imports — so
readme_generator, chat_store and deploy can all share it.
"""
from __future__ import annotations

import re
import tomllib
from typing import Optional

from bg_translate import contains_cyrillic, to_english

# A real deployment failed with "SaveResourceFile refused" because the old
# rpforge_<48-char-title> scheme produced a 55+ char slug; the full write path
# (resources/rpforge_deploy/deployed/<slug>/fxmanifest.lua) pushed past
# Windows' ~260-char MAX_PATH. Keep names short and readable instead — the
# generated name should look like one a human would pick ("esx-custom-chat"),
# not a truncated title fragment.
SLUG_MAX_LEN = 24

_DECLARED_NAME_RE = re.compile(r"^[ \t]*name\s+['\"]([A-Za-z0-9_-]+)['\"]", re.MULTILINE)
_SAFE_NAME_RE = re.compile(rf"^[a-z0-9_-]{{1,{SLUG_MAX_LEN}}}$")


def truncate_at_word_boundary(s: str, max_len: int) -> str:
    """Cut `s` to max_len, preferring the last '-' so a slug reads like
    "esx-custom-chat" rather than stopping mid-word. Falls back to a hard cut
    when the nearest boundary would throw away more than half the budget
    (e.g. one very long first word, where a boundary cut would leave almost
    nothing)."""
    if len(s) <= max_len:
        return s
    cut = s[:max_len]
    boundary = cut.rfind("-")
    if boundary >= max_len // 2:
        return cut[:boundary]
    return cut


def slugify_resource(title: str) -> str:
    """Turn a generation title into a safe FiveM resource folder name: a
    single path segment of [a-z0-9_-], short, non-empty. No "rpforge_"
    prefix — a deployed resource already lives under
    resources/rpforge_deploy/deployed/<slug>/, so a prefix would only burn
    more of the same path-length budget for no benefit."""
    s = re.sub(r"[^a-z0-9]+", "-", (title or "").lower())
    s = re.sub(r"-{2,}", "-", s).strip("-_")
    s = truncate_at_word_boundary(s, SLUG_MAX_LEN).strip("-_")
    return s or "resource"


def _find_manifest(files: "list[dict]") -> Optional[dict]:
    """The resource's own fxmanifest.lua: the root one — or the shallowest, for
    a fix whose files keep the folder the user's zip had them in."""
    manifests = [f for f in files or [] if (f.get("name") or "").rsplit("/", 1)[-1].lower() == "fxmanifest.lua"]
    return min(manifests, key=lambda f: f["name"].count("/"), default=None)


# A SixM resource's id is also its folder's name: "forge.taxi" (sixm_check).
_SIXM_ID_RE = re.compile(r"[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_-]*)*")


def _sixm_id(files: "list[dict]") -> Optional[str]:
    """The id resource.toml declares, for a GTA VI (SixM) resource."""
    manifest = next((f for f in files or [] if (f.get("name") or "").lower() == "resource.toml"), None)
    if manifest is None:
        return None
    try:
        head = tomllib.loads(manifest.get("content") or "").get("resource")
    except tomllib.TOMLDecodeError:
        return None
    declared = head.get("id") if isinstance(head, dict) else None
    return declared if isinstance(declared, str) and len(declared) <= 64 and _SIXM_ID_RE.fullmatch(declared) else None


def declared_resource_name(files: "list[dict]") -> Optional[str]:
    """The `name '...'` the generated fxmanifest.lua declares, when it is
    already a safe, short folder name — the resource's own identity beats a
    slug invented from the title. A SixM resource's is its resource.toml id."""
    manifest = _find_manifest(files)
    if manifest is None:
        return _sixm_id(files)
    m = _DECLARED_NAME_RE.search((manifest or {}).get("content") or "")
    if m and _SAFE_NAME_RE.match(m.group(1)):
        return m.group(1)
    return None


def resource_name(title: str, files: "Optional[list[dict]]" = None) -> str:
    return declared_resource_name(files or []) or slugify_resource(title)


# ─── Generation title ─────────────────────────────────────────────────────────
#
# The human title a ScriptForge generation is known by: the README's H1, the
# Dashboard/admin history label and the input to resource_name()'s fallback
# slug. It comes from the text the resource was built from — a raw description
# (/generate/script) or a Prompt Builder plan (the chat), and a plan opens with
# a "Framework: …" line by design (prompt_builder_spec.UNIVERSAL_RULES). A plain
# description[:80] made that header the title and cut the request mid-word:
# "# Framework: ESX (es_extended, …).\n\nBuild a premi".

DEFAULT_SCRIPT_TITLE = "Generated Resource"
SCRIPT_TITLE_MAX_LEN = 80

# _build_user_prompt's request line, below its Integrations/flags/IMPORTANT blocks.
_REQUEST_LABEL_RE = re.compile(r"^Script description:\s*(\S.*)$", re.MULTILINE)
_MARKDOWN_RE = re.compile(r"^\s*#{1,6}\s+|\*\*|`")
# A spec header, not the request: "Framework: ESX (es_extended, …)." or
# "Resource type (already classified …): DISPLAY-ONLY". The clause runs to the
# first '.'/';' that ends a sentence outside parentheses, else to the line end,
# so a request after it on the same line survives.
_META_CLAUSE_RE = re.compile(
    r"^(?:framework|resource type\b[^:]{0,60})\s*:(?:\([^)]*\)|.)*?(?:[.;](?=\s|$)|$)\s*", re.IGNORECASE)
# An instruction is not a name: "Build a …", "Make me a …", "I need a …". The
# weak verbs only count before "me"/an article, so "Code lock system" stays.
# Then the planner's own lead-in: "QBCore FiveM resource: Drug lab …".
_LEAD_IN_RE = re.compile(
    r"^(?:(?:build|create|make|write|generate"
    r"|(?:code|design|i want|i need)(?=\s+(?:me|a|an|the)\s))\s+(?:me\s+)?)?"
    r"(?:(?:a|an|the)\s+)?"
    r"(?:(?:(?:complete|full|new|simple|custom|standalone|qbcore|qb-core|esx|qbox|fivem|lua)\s+){0,4}"
    r"(?:resource|script)\s*:\s*)?",
    re.IGNORECASE)
# "client.lua" and "v1.10" do not end a sentence.
_SENTENCE_END_RE = re.compile(r"[.!?](?=\s|$)")
_CLAUSE_BREAK_RE = re.compile(r"[,;]\s|\s\(|\s[—–-]\s")
_TRAILING_PUNCT = " ,;:.!?-—–(/&+"
# Words a cut for length can leave hanging ("… status shapes, a"). Lowercase
# only, so "Heist plan A" keeps its A.
_DANGLING_WORDS = frozenset(
    "a an the and or with of for to in on at by from that which plus including".split())


def _request_line(text: str) -> str:
    """The first line of `text` that states the request, with markdown
    markers and leading spec headers removed."""
    labelled = _REQUEST_LABEL_RE.search(text)
    for line in (labelled.group(1) if labelled else text).splitlines():
        line = _MARKDOWN_RE.sub("", line).strip()
        while _META_CLAUSE_RE.match(line):
            line = _META_CLAUSE_RE.sub("", line, count=1)
        if line:
            return " ".join(line.split())
    return ""


def _shorten(s: str, max_len: int) -> str:
    """The first sentence; past max_len, cut at the last clause break in the
    budget (unless that leaves under a third of it) or else the last word
    boundary, then drop whatever the cut left hanging."""
    end = _SENTENCE_END_RE.search(s)
    if end:
        s = s[:end.start()]
    cut = len(s) > max_len
    if cut:
        head = s[:max_len + 1]
        breaks = [m.start() for m in _CLAUSE_BREAK_RE.finditer(head) if max_len // 3 <= m.start() <= max_len]
        s = head[:breaks[-1]] if breaks else head.rsplit(" ", 1)[0] if " " in head else head[:max_len]
    if s.count("(") > s.count(")"):
        s = s[:s.rfind("(")]
    s = s.rstrip(_TRAILING_PUNCT)
    while cut:
        rest, _, last = s.rpartition(" ")
        if not rest or last not in _DANGLING_WORDS:
            break
        s = rest.rstrip(_TRAILING_PUNCT)
    return s


def script_title(text: Optional[str], max_len: int = SCRIPT_TITLE_MAX_LEN) -> str:
    """A short single-line title for a generated resource, from the
    description or plan it was built from: spec headers ("Framework: …")
    skipped, Bulgarian rendered in English like every other output, the
    instruction verb dropped ("Build a premium HUD" -> "Premium HUD"), then the
    first sentence cut to max_len at a clause or word boundary — never
    mid-word, never ending on punctuation. DEFAULT_SCRIPT_TITLE when nothing
    usable is left."""
    text = text or ""
    if contains_cyrillic(text):
        text = to_english(text)["text"]
    line = _request_line(text)
    stripped = _LEAD_IN_RE.sub("", line, count=1)
    if len(stripped.split()) >= 2:      # "Create a HUD" stays rather than becoming "HUD"
        line = stripped
    title = _shorten(line, max_len)
    return title[:1].upper() + title[1:] if title else DEFAULT_SCRIPT_TITLE
