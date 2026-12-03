"""The RP Forge UI kit: the ready-made look a generated NUI starts from.

Standard and Advanced wrote a whole stylesheet from a paragraph of design
advice, and the result was small, flat and badly placed (2026-12-03: a HUD of
three unrelated boxes, one of them at the left edge's middle because the plan
gave it pixel coordinates). The kit is that stylesheet written once, by hand:
six themes as CSS tokens, an icon set, and the components of three bases — a
HUD, a menu panel and a tablet app (ai/ui_kit/). A build links it, writes the
markup the base documents, and keeps style.css for what is its own.

The kit is one file, `kit.css` beside the page, the same in every resource.
No model ever writes or reads it: `attach` adds it to a build whose page links
it (and lists it in the manifest), every flow that sends a resource's files
to a model leaves it out (`without`), and an update gets back the copy it
started from (`attach(existing=)`), so a kit its owner edited stays edited.

Pure: file reads and string work, no model call.
"""
import json
import posixpath
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import manifest_scan

KIT_DIR = Path(__file__).resolve().parent.parent / "ai" / "ui_kit"
_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "nui_kit.md"
KIT_NAME = "kit.css"
VERSION = 1
# The first line of every kit file: how a kit is told from a stylesheet that
# happens to share its name.
MARKER = "/* RP Forge UI kit"
_HEADER = (f"{MARKER} {VERSION} - the base look of this resource's UI: themes, icons and components.\n"
           "   Yours to edit. Pick a theme with <html data-theme=\"...\">, change a colour by overriding its\n"
           "   token in style.css (:root { --accent: #ff2d55; }), and keep what is specific to this resource there. */\n")

# The parts of the kit file, in order. core.css opens with the font @import,
# which CSS only honours before every other rule.
_PARTS = ("core.css", "hud.css", "panel.css", "app.css")


@dataclass(frozen=True)
class Theme:
    key: str    # <html data-theme="...">
    name: str   # what a plan calls it
    look: str   # what a person sees, in one phrase
    suits: str  # the resources it is the natural pick for


@dataclass(frozen=True)
class Base:
    key: str
    name: str   # what a plan calls it
    use: str    # what it is for


def _catalog() -> dict:
    return json.loads((KIT_DIR / "themes.json").read_text(encoding="utf-8"))


# The six looks, the default first. `name` is the style a plan's Look & feel block names.
THEMES: "dict[str, Theme]" = {t["key"]: Theme(t["key"], t["name"], t["look"], t["suits"])
                              for t in _catalog()["themes"]}
DEFAULT_THEME = next(iter(THEMES))
# The three bases a UI is built from.
BASES: "dict[str, Base]" = {b["key"]: Base(b["key"], b["name"], b["for"]) for b in _catalog()["bases"]}

_FENCE_RE = re.compile(r"```html\n(.*?)```", re.DOTALL)


@lru_cache(maxsize=None)
def base_doc(base: str) -> str:
    """What a build is told about a base: its markup and the rules for it."""
    return (KIT_DIR / f"{base}.md").read_text(encoding="utf-8").strip()


def samples(base: str) -> "list[str]":
    """The markup a base documents, one page each, as the gallery shows it
    (a menu starts hidden; here it is open)."""
    return [m.group(1).replace(' id="app" hidden>', ' id="app">') for m in _FENCE_RE.finditer(base_doc(base))]


# ─── The kit file ─────────────────────────────────────────────────────────────

_SVG = "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E{body}%3C/svg%3E"
_FILL = "%3Cpath d='{d}'/%3E"
_STROKE = ("%3Cpath d='{d}' fill='none' stroke='%23000' stroke-width='2' stroke-linecap='round' "
           "stroke-linejoin='round'/%3E")


@lru_cache(maxsize=1)
def icons() -> "dict[str, dict]":
    """name -> {'fill': path data, 'stroke': path data} (either or both)."""
    data = json.loads((KIT_DIR / "icons.json").read_text(encoding="utf-8"))
    return {name: shape for name, shape in data.items() if not name.startswith("_")}


def icon_names() -> "list[str]":
    return sorted(icons())


def _icons_css() -> str:
    lines = ["/* ---------- the icon set: .ico-<name> ---------- */"]
    for name in icon_names():
        shape = icons()[name]
        body = "".join(tpl.format(d=quote(shape[key], safe=" ,.-"))
                       for key, tpl in (("fill", _FILL), ("stroke", _STROKE)) if shape.get(key))
        lines.append(f".ico-{name} {{ --i: url(\"data:image/svg+xml,{_SVG.format(body=body)}\"); }}")
    return "\n".join(lines) + "\n"


@lru_cache(maxsize=1)
def kit_css() -> str:
    """The kit file as every resource ships it."""
    parts = [(KIT_DIR / name).read_text(encoding="utf-8").strip() + "\n" for name in _PARTS]
    return _HEADER + "\n" + "\n".join([parts[0], _icons_css(), *parts[1:]])


# ─── The kit in a resource's files ────────────────────────────────────────────

def is_kit(f: dict) -> bool:
    """A resource's kit file: named kit.css and opening with the kit's marker
    (a stylesheet of the user's own that is merely called kit.css is theirs)."""
    name = (f.get("name") or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name == KIT_NAME and (f.get("content") or "").lstrip("﻿ \t\r\n").startswith(MARKER)


def find(files: "Optional[list[dict]]") -> Optional[dict]:
    return next((f for f in files or [] if is_kit(f)), None)


def without(files: "list[dict]") -> "list[dict]":
    """A resource as a model sees it: every file but the kit."""
    return [f for f in files if not is_kit(f)]


_LINK_RE = re.compile(r"<link\b[^>]*?\bhref\s*=\s*[\"']([^\"'>]*)[\"']", re.IGNORECASE)


def linked(files: "list[dict]") -> Optional[str]:
    """The path a page loads the kit from ('html/kit.css'), None when no page
    links one. Only a file inside the resource counts."""
    for f in files:
        name = (f.get("name") or "").replace("\\", "/")
        if not name.lower().endswith((".html", ".htm")):
            continue
        for href in _LINK_RE.findall(f.get("content") or ""):
            ref = href.split("?", 1)[0].split("#", 1)[0].strip()
            if ref.rsplit("/", 1)[-1].lower() != KIT_NAME or "://" in ref or ref.startswith(("/", "nui:")):
                continue
            path = posixpath.normpath(posixpath.join(posixpath.dirname(name), ref))
            if not path.startswith(".."):
                return path
    return None


_FILES_HEAD = manifest_scan.head_pattern(r"files?")
_QUOTED_RE = re.compile(r"['\"]([^'\"]*)['\"]")


def _glob_matches(pattern: str, path: str) -> bool:
    """fxmanifest's globs: `*` within a folder, `**` across folders."""
    out = []
    for piece in re.split(r"(\*\*/?|\*)", pattern):
        if piece in ("**", "**/"):
            out.append(".*")
        elif piece == "*":
            out.append("[^/]*")
        else:
            out.append(re.escape(piece))
    return re.fullmatch("".join(out), path, re.IGNORECASE) is not None


def manifest_lists(manifest: str, path: str) -> bool:
    """Whether fxmanifest.lua's `files` entries already cover `path`."""
    return any(_glob_matches(entry.strip().lstrip("./"), path)
               for d in manifest_scan.directives(_FILES_HEAD, manifest)
               for entry in _QUOTED_RE.findall(d.value))


def _with_manifest_entry(manifest: str, path: str) -> str:
    """The manifest with `path` among its files: a `files` block of its own at
    the end (fxmanifest adds up repeated directives), so nothing the model
    wrote is edited."""
    if manifest_lists(manifest, path):
        return manifest
    return (manifest.rstrip("\n") + "\n\n-- The UI kit the page links (RP Forge adds the file).\n"
            f"files {{ '{path}' }}\n")


def attach(files: "list[dict]", existing: Optional[dict] = None) -> "list[dict]":
    """The files with the kit a page links: the copy the resource already had
    (`existing`, an update) or the current kit, placed after the page, and
    listed in the manifest. A kit.css the model wrote itself is replaced —
    it is told never to write one. Files no page links a kit from come back
    as they are."""
    path = linked(files)
    if path is None:
        return files
    content = (existing or {}).get("content") or kit_css()
    out, placed = [], False
    for f in files:
        name = (f.get("name") or "").replace("\\", "/")
        if name.lower() == path.lower():
            continue
        if name.lower() == "fxmanifest.lua":
            f = dict(f, content=_with_manifest_entry(f.get("content") or "", path))
        out.append(f)
        if (not placed and name.lower().endswith((".html", ".htm"))
                and posixpath.dirname(name) == posixpath.dirname(path)):
            out.append({"name": path, "content": content, "language": "css"})
            placed = True
    if not placed:
        out.append({"name": path, "content": content, "language": "css"})
    return out


# ─── Which base a build starts from ───────────────────────────────────────────

# A plan names its base ("- Base: HUD"); a description is read for what it
# asks for. Bulgarian words too: a Plan-off request reaches this untranslated.
_BASE_LINE_RE = re.compile(r"^[ \t]*[-*]?[ \t]*\**Base\**[ \t]*:[ \t]*\**(.+)$", re.IGNORECASE | re.MULTILINE)
_BASE_WORDS = {
    "hud": re.compile(r"\b(?:hud|speedo(?:meter)?|status bars?|compass|minimap|notif\w*|notify|progress ?bar|overlay|"
                      r"tracker|scoreboard|killfeed|watermark|street name|carhud)\b|худ|скоростомер|нотификац|известия",
                      re.IGNORECASE),
    "app": re.compile(r"\b(?:tablet|mdt|laptop|computer|terminal|dispatch|dashboard|admin (?:panel|menu)|"
                      r"multi-?page|sidebar)\b|таблет|лаптоп|компютър", re.IGNORECASE),
    "panel": re.compile(r"\b(?:menu|shop|store|garage|inventory|stash|craft\w*|bank|atm|boss menu|dealership|form|"
                        r"dialog|selector|selection|picker|market|clothing|outfits?|billing|invoice|cart|"
                        r"character creat\w+|panel)\b|меню|магазин|гараж|инвентар|банк", re.IGNORECASE),
}
_BASE_NAMES = {"hud": re.compile(r"\bhud\b", re.IGNORECASE),
               "panel": re.compile(r"\b(?:menu|panel)\b", re.IGNORECASE),
               "app": re.compile(r"\b(?:tablet|app)\b", re.IGNORECASE)}


def bases_for(text: str, default: "tuple[str, ...]" = ("hud", "panel")) -> "tuple[str, ...]":
    """The bases a build is shown, in the kit's order. The plan's `Base:` line
    decides; else what the words ask for; with no sign either way `default`:
    the HUD and the menu panel (everything but a tablet is one of the two)."""
    text = text or ""
    named = _BASE_LINE_RE.findall(text)
    if named:
        found = {key for line in named for key, rx in _BASE_NAMES.items() if rx.search(line)}
    else:
        found = {key for key, rx in _BASE_WORDS.items() if rx.search(text)}
    if "app" in found:
        found.add("panel")          # a tablet's pages are built from the panel's parts
    if not found:
        found = set(default)
    return tuple(key for key in BASES if key in found)


# ─── The plan as a build reads it ─────────────────────────────────────────────

# The plan's Style line shows the user what a style looks like ("NEON ESPORTS —
# navy-black panels, electric blue, heavy uppercase type (CLEAN MINIMAL,
# TACTICAL also available)"). A build read that phrase as work to do: Standard
# wrote `text-transform: uppercase`, Advanced a new `--accent` over the theme's
# own. The theme already is that look, so the build gets the name alone. Words
# the catalog does not have are the user's and stay.
_STYLE_LINE_RE = re.compile(r"^([ \t]*[-*]?[ \t]*\**Style\**[ \t]*:[ \t]*)(.+)$", re.IGNORECASE | re.MULTILINE)
_OTHERS_RE = re.compile(r"\(([^()]*)\)[ \t.]*$")
_WORD_RE = re.compile(r"[a-z]{4,}")
_OTHERS_FILLER = {"other", "others", "options", "option", "styles", "style", "also", "available", "choices",
                  "alternatives", "instead"}


def _named_theme(text: str) -> "tuple[Optional[Theme], str]":
    """The style a Style line names first, and what the line says after it."""
    body = text.lstrip("*_` \t")
    for theme in sorted(THEMES.values(), key=lambda t: -len(t.name)):
        if body[:len(theme.name)].lower() == theme.name.lower():
            return theme, body[len(theme.name):].lstrip("*_` \t")
    return None, text


def _catalog_words() -> "set[str]":
    return {w for t in THEMES.values() for w in _WORD_RE.findall(t.name.lower())}


def plan_for_build(text: str) -> str:
    """`text` with a plan's Style line cut down to the style's name, when the
    rest of the line is the catalog's own description of that style and the
    list of the other styles. Anything else on the line is left as written."""
    def cut(m: "re.Match[str]") -> str:
        theme, rest = _named_theme(m.group(2))
        if theme is None or not rest:
            return m.group(0)
        others = _OTHERS_RE.search(rest)
        if others:
            listed = set(_WORD_RE.findall(others.group(1).lower())) - _OTHERS_FILLER
            if listed - _catalog_words():
                return m.group(0)               # a note of the user's, not the other styles
            rest = rest[:others.start()]
        phrase = rest.strip(" \t—–-:;,.")
        if rest.strip() and rest.strip()[0] not in "—–-:":
            return m.group(0)                   # "NEON ESPORTS with pink accents"
        words = _WORD_RE.findall(phrase.lower())
        own = set(_WORD_RE.findall(theme.look.lower()))
        if words and sum(w in own for w in words) * 5 < len(words) * 3:
            return m.group(0)                   # the user's own words about the look
        return m.group(1) + theme.name
    return _STYLE_LINE_RE.sub(cut, text) if text else text


_CLASS_RE = re.compile(r"class\s*=\s*[\"']([^\"']*)[\"']", re.IGNORECASE)
_BASE_CLASSES = {"hud": {"hud", "hud-zone"}, "panel": {"screen", "panel"}, "app": {"device", "app"}}


def bases_in(files: "list[dict]") -> "tuple[str, ...]":
    """The bases a built page uses, read off its class names."""
    classes = {c for f in files if (f.get("name") or "").lower().endswith((".html", ".htm"))
               for group in _CLASS_RE.findall(f.get("content") or "") for c in group.split()}
    found = {key for key, names in _BASE_CLASSES.items() if classes & names}
    if "app" in found:
        found.add("panel")
    return tuple(key for key in BASES if key in found) or ("hud", "panel")


@lru_cache(maxsize=None)
def build_prompt(bases: "tuple[str, ...]") -> str:
    """The build's system block for a UI on the kit: how to wire and use it,
    the FiveM facts, and the markup of each base in `bases`."""
    template = _PROMPT_PATH.read_text(encoding="utf-8")
    return (template
            .replace("{theme_map}", ", ".join(f"{t.name} = `{t.key}`" for t in THEMES.values()))
            .replace("{theme_suits}", "; ".join(f"`{t.key}` for {t.suits}" for t in THEMES.values()))
            .replace("{icons}", " ".join(icon_names()))
            .replace("{bases}", "\n\n".join(base_doc(b) for b in bases if b in BASES))).rstrip() + "\n"


# The note a Design mode job gets about a page built on the kit: the model
# sees the page and style.css, never the kit itself.
DESIGN_NOTE = (
    "This page is built on RP Forge's UI kit: `kit.css`, linked before style.css, styles most of its classes "
    "(hud-zone, stat, speedo, card, panel, tabs, btn, item, row, pill, meter, bar, ico-*...). The kit is not shown "
    "and is never edited or written out. Change the look by overriding in style.css: a theme with <html "
    "data-theme=\"" + " | ".join(THEMES) + "\">, a colour or shape with a token (:root { --accent --accent-hi "
    "--on-accent --panel --panel-2 --solid --line --track --text --text-2 --muted --ok --warn --bad --r --r-lg "
    "--font-head --font-body --font-num --c-health --c-armor --c-hunger --c-thirst --c-fuel --c-cash --c-bank }), "
    "a size or place with a rule on the element's class or id in rem (the kit makes 1rem = 16px at 1080p). A "
    "level is the CSS variable --v (0-100) on the element. Keep kit.css linked first."
)
