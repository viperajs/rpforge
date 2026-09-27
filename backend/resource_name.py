"""The one resource-folder name a generation is known by.

The README's `ensure <name>` line, the downloaded zip's folder and the Deploy
to Server folder all come from resource_name(), so the install instructions
always name the folder the user actually has. Pure — no I/O, no framework
imports — so readme_generator, chat_store and deploy can all share it.
"""
from __future__ import annotations

import re
from typing import Optional

# A real deployment failed with "SaveResourceFile refused" because the old
# rpforge_<48-char-title> scheme produced a 55+ char slug; the full write path
# (resources/rpforge_deploy/deployed/<slug>/fxmanifest.lua) pushed past
# Windows' ~260-char MAX_PATH. Keep names short and readable instead — the
# generated name should look like one a human would pick ("esx-custom-chat"),
# not a truncated title fragment.
SLUG_MAX_LEN = 24

_DECLARED_NAME_RE = re.compile(r"^\s*name\s+['\"]([A-Za-z0-9_-]+)['\"]", re.MULTILINE)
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
    return next((f for f in files or [] if (f.get("name") or "").lower() == "fxmanifest.lua"), None)


def declared_resource_name(files: "list[dict]") -> Optional[str]:
    """The `name '...'` the generated fxmanifest.lua declares, when it is
    already a safe, short folder name — the resource's own identity beats a
    slug invented from the title."""
    manifest = _find_manifest(files)
    m = _DECLARED_NAME_RE.search((manifest or {}).get("content") or "")
    if m and _SAFE_NAME_RE.match(m.group(1)):
        return m.group(1)
    return None


def resource_name(title: str, files: "Optional[list[dict]]" = None) -> str:
    return declared_resource_name(files or []) or slugify_resource(title)
