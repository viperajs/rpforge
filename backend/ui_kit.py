"""The RP Forge UI kit: the ready-made look a generated NUI starts from.

Standard and Advanced wrote a whole stylesheet from a paragraph of design
advice, and the result was small, flat and badly placed (2026-12-03: a HUD of
three unrelated boxes, one of them at the left edge's middle because the plan
gave it pixel coordinates). The kit is that stylesheet written once, by hand:
six themes as CSS tokens, an icon set, and the components of three bases — a
HUD, a menu panel and a tablet app (ai/ui_kit/). A build links it, writes the
markup the base documents, and keeps style.css for what is its own.

Kit 2 (2026-12-11, docs/handoff/design-variety.md): builds had all come out
alike — six themes and one arrangement per base. The catalog (themes.json)
now has eighteen themes, accents a theme allows (`data-accent` on <html>),
and layouts of each base (`data-layout` on the base's root: a catalog, a
side drawer, a dock...) with the same class names, so a page's script is
the same in every one. Each layout's markup is a block of its own in
<base>.md and a build is shown only the one it uses. Everything kit 2 adds
applies only under those attributes: a page written for kit 1 names none
and looks exactly as it did. A plan names its look on the Look & feel
block's Style and Variant lines; with none named the server picks one
(`pick_look`) that fits and, when the user said nothing about the look,
is none of the account's last three (`avoid`).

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
from typing import Optional, Sequence
from urllib.parse import quote

import manifest_scan

KIT_DIR = Path(__file__).resolve().parent.parent / "ai" / "ui_kit"
_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "nui_kit.md"
KIT_NAME = "kit.css"
VERSION = 2
# The first line of every kit file: how a kit is told from a stylesheet that
# happens to share its name.
MARKER = "/* RP Forge UI kit"
_HEADER = (f"{MARKER} {VERSION} - the base look of this resource's UI: themes, icons and components.\n"
           "   Yours to edit. Pick a theme with <html data-theme=\"...\">, change a colour by overriding its\n"
           "   token in style.css (:root { --accent: #ff2d55; }), and keep what is specific to this resource there. */\n")

# The parts of the kit file, in order. core.css opens with the font @import,
# which CSS only honours before every other rule; kit 2's states and motion
# (v2.css) and each theme's signature (looks.css) come after the components
# they dress.
_PARTS = ("core.css", "hud.css", "panel.css", "app.css", "v2.css", "looks.css")


@dataclass(frozen=True)
class Theme:
    key: str    # <html data-theme="...">
    name: str   # what a plan calls it
    look: str   # what a person sees, in one phrase
    suits: str  # the resources it is the natural pick for
    hud: bool = True                    # right for a HUD over the game
    accents: "tuple[str, ...]" = ()     # the accents it allows (<html data-accent>)


@dataclass(frozen=True)
class Base:
    key: str
    name: str   # what a plan calls it
    use: str    # what it is for


@dataclass(frozen=True)
class Accent:
    key: str    # <html data-accent="...">
    name: str


@dataclass(frozen=True)
class Variant:
    base: str
    key: str    # data-layout="..." on the base's root; unique across bases
    name: str   # what a plan's Variant line calls it
    look: str
    suits: str
    speedo: Optional[str] = None    # a HUD layout's own speedometer


@dataclass(frozen=True)
class Speedo:
    key: str    # data-speedo="..." on .speedo
    name: str
    look: str


def _catalog() -> dict:
    return json.loads((KIT_DIR / "themes.json").read_text(encoding="utf-8"))


_CAT = _catalog()
# The looks, the default first. `name` is the style a plan's Look & feel block names.
THEMES: "dict[str, Theme]" = {t["key"]: Theme(t["key"], t["name"], t["look"], t["suits"], bool(t.get("hud", True)),
                                              tuple(t.get("accents") or ()))
                              for t in _CAT["themes"]}
DEFAULT_THEME = next(iter(THEMES))
# The three bases a UI is built from.
BASES: "dict[str, Base]" = {b["key"]: Base(b["key"], b["name"], b["for"]) for b in _CAT["bases"]}
ACCENTS: "dict[str, Accent]" = {a["key"]: Accent(a["key"], a["name"]) for a in _CAT["accents"]}
# Each base's layouts, its default (the kit 1 arrangement) first.
VARIANTS: "dict[str, dict[str, Variant]]" = {
    base: {v["key"]: Variant(base, v["key"], v["name"], v["look"], v["suits"], v.get("speedo")) for v in vs}
    for base, vs in _CAT["variants"].items()}
DEFAULT_VARIANT: "dict[str, str]" = {base: next(iter(vs)) for base, vs in VARIANTS.items()}
SPEEDOS: "dict[str, Speedo]" = {v["key"]: Speedo(v["key"], v["name"], v["look"]) for v in _CAT["speedos"]}
DEFAULT_SPEEDO = next(iter(SPEEDOS))
_VARIANT_BASE = {key: base for base, vs in VARIANTS.items() for key in vs}


@dataclass(frozen=True)
class Look:
    """A kit page's look: its theme, the layout of each base it uses, its
    accent (None: the theme's own colour) and its speedometer."""
    theme: str
    variants: "tuple[tuple[str, str], ...]" = ()    # (base, layout), in the kit's base order
    accent: Optional[str] = None
    speedo: Optional[str] = None

    def variant(self, base: str) -> Optional[str]:
        return dict(self.variants).get(base)

    def record(self) -> dict:
        """The look as a generation's input_params keep it."""
        return {"theme": self.theme, "variants": dict(self.variants), "accent": self.accent,
                "speedo": self.speedo}

    @staticmethod
    def from_record(rec: object) -> "Optional[Look]":
        if not isinstance(rec, dict) or rec.get("theme") not in THEMES:
            return None
        raw = rec.get("variants") if isinstance(rec.get("variants"), dict) else {}
        variants = tuple((b, raw[b]) for b in BASES if raw.get(b) in VARIANTS.get(b, {}))
        accent = rec.get("accent") if rec.get("accent") in ACCENTS else None
        speedo = rec.get("speedo") if rec.get("speedo") in SPEEDOS else None
        return Look(rec["theme"], variants, accent, speedo)

    def label(self) -> str:
        """"PAPER · LIST + DETAIL" — what a person is told the look is."""
        parts = [THEMES[self.theme].name]
        if self.accent:
            parts[0] += f", {ACCENTS[self.accent].name} accent"
        parts += [VARIANTS[b][v].name for b, v in self.variants]
        return " · ".join(parts)


_FENCE_RE = re.compile(r"```html\n(.*?)```", re.DOTALL)


# A layout's markup and notes in <base>.md sit between these two comments; a
# build is shown its own layout's block alone.
_LAYOUT_BLOCK_RE = re.compile(r"<!-- layout: ([a-z-]+) -->\n(.*?)<!-- /layout -->\n?", re.DOTALL)


@lru_cache(maxsize=None)
def _doc(base: str) -> str:
    return (KIT_DIR / f"{base}.md").read_text(encoding="utf-8")


def doc_layouts(base: str) -> "dict[str, str]":
    """layout -> its block of <base>.md, in the file's order."""
    return {m.group(1): m.group(2) for m in _LAYOUT_BLOCK_RE.finditer(_doc(base))}


@lru_cache(maxsize=None)
def base_doc(base: str, variant: Optional[str] = None) -> str:
    """What a build is told about a base: the markup of its layout
    (`variant`, the base's default when None, none at all when "") and the
    rules and parts every layout shares."""
    key = variant if variant in VARIANTS.get(base, {}) else ("" if variant == "" else DEFAULT_VARIANT.get(base))
    text = _LAYOUT_BLOCK_RE.sub(lambda m: m.group(2) if m.group(1) == key else "", _doc(base))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def samples(base: str) -> "list[tuple[str, str]]":
    """(layout, markup) for every layout a base documents, one page each, as
    the gallery shows it (a menu starts hidden; here it is open)."""
    out = []
    for key, block in doc_layouts(base).items():
        m = _FENCE_RE.search(block)
        if m:
            out.append((key, re.sub(r'(<div class="screen[^>]*?) hidden>', r"\1>", m.group(1), count=1)))
    return out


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
# the catalog does not have are the user's and stay. The Variant line (kit 2)
# is read the same way: "CATALOG — categories down the left (CARD GRID,
# SHOWCASE also available)" reaches the build as "CATALOG".
_STYLE_LINE_RE = re.compile(r"^([ \t]*[-*]?[ \t]*\**Style\**[ \t]*:[ \t]*)(.+)$", re.IGNORECASE | re.MULTILINE)
_VARIANT_LINE_RE = re.compile(r"^([ \t]*[-*]?[ \t]*\**Variant\**[ \t]*:[ \t]*)(.+)$", re.IGNORECASE | re.MULTILINE)
_OTHERS_RE = re.compile(r"\(([^()]*)\)[ \t.]*$")
_PARENS_RE = re.compile(r"\(([^()]*)\)")
_WORD_RE = re.compile(r"[a-z]{4,}")
_OTHERS_FILLER = {"other", "others", "options", "option", "styles", "style", "also", "available", "choices",
                  "alternatives", "instead", "variants", "variant", "layouts", "layout", "speedometer",
                  "speedometers", "accent", "accents", "with"}


def _name_re(name: str) -> str:
    """A catalog name as a pattern: any case, any spacing ("LIST + DETAIL",
    "list+detail"), never inside a longer word."""
    words = name.split()
    out = ""
    for i, word in enumerate(words):
        if i:
            out += r"[ \t]*" if "+" in (word, words[i - 1]) else r"[ \t]+"
        out += re.escape(word)
    return r"(?<![A-Za-z0-9])" + out + r"(?![A-Za-z0-9])"


def _alternation(names: "list[str]") -> str:
    return "|".join(_name_re(n) for n in sorted(names, key=len, reverse=True))


_ACCENT_BY_NAME = {a.name.lower(): a.key for a in ACCENTS.values()}
_ACCENT_AFTER_RE = re.compile(r"[ \t]*(?:[,·+/&]|with|and|in)?[ \t]*(?:an?[ \t]+|the[ \t]+)?(" +
                              _alternation([a.name for a in ACCENTS.values()]) + r")[ \t]+accents?(?![a-z])[ \t]*",
                              re.IGNORECASE)
_LAYOUT_BY_NAME = {v.name.lower(): v for vs in VARIANTS.values() for v in vs.values()}
_SPEEDO_BY_NAME = {v.name.lower(): v for v in SPEEDOS.values()}
_LAYOUT_NAMES_RE = re.compile(_alternation([v.name for vs in VARIANTS.values() for v in vs.values()]), re.IGNORECASE)
_SPEEDO_NAMES_RE = re.compile("(" + _alternation([v.name for v in SPEEDOS.values()]) + r")(?=[ \t]+speed)",
                              re.IGNORECASE)


_THEME_MARK_RE = re.compile(r"^\([^()\n]{1,24}\)[ \t]*")


def _named_theme(text: str) -> "tuple[Optional[Theme], str]":
    """The style a Style line names first, and what the line says after it."""
    body = text.lstrip("*_` \t")
    for theme in sorted(THEMES.values(), key=lambda t: -len(t.name)):
        if body[:len(theme.name)].lower() == theme.name.lower():
            return theme, body[len(theme.name):].lstrip("*_` \t")
    return None, text


def _style_parts(text: str) -> "tuple[Optional[Theme], Optional[str], str]":
    """(the theme a Style line names, the accent written after it, the rest)."""
    theme, rest = _named_theme(text)
    if theme is None:
        return None, None, text
    # The planner copies the catalog's "(HUD)" mark after a theme's name:
    # "NEON ESPORTS (HUD), CYAN accent" names the accent all the same.
    rest = _THEME_MARK_RE.sub("", rest, count=1)
    m = _ACCENT_AFTER_RE.match(rest)
    if m is None:
        return theme, None, rest
    return theme, _ACCENT_BY_NAME[re.sub(r"\s+", " ", m.group(1).lower())], rest[m.end():].lstrip("*_` \t")


def _catalog_words() -> "set[str]":
    names = [t.name for t in THEMES.values()] + [a.name for a in ACCENTS.values()]
    names += [v.name for vs in VARIANTS.values() for v in vs.values()] + [v.name for v in SPEEDOS.values()]
    return {w for n in names for w in _WORD_RE.findall(n.lower())}


def _variant_parts(text: str) -> "tuple[dict[str, str], Optional[str], str]":
    """({base: layout}, speedometer, the line without the names and the others
    in parentheses) for a Variant line. The first name of each base counts."""
    body = _PARENS_RE.sub(" ", text)
    found: "dict[str, str]" = {}
    for m in _LAYOUT_NAMES_RE.finditer(body):
        v = _LAYOUT_BY_NAME[re.sub(r"\s*\+\s*", " + ", re.sub(r"[ \t]+", " ", m.group(0).lower()))]
        found.setdefault(v.base, v.key)
    sm = _SPEEDO_NAMES_RE.search(body)
    speedo = _SPEEDO_BY_NAME[sm.group(1).lower()].key if sm else None
    rest = _SPEEDO_NAMES_RE.sub(" ", _LAYOUT_NAMES_RE.sub(" ", body))
    return found, speedo, rest


def _own_words(rest: str, catalog_looks: "list[str]") -> bool:
    """Whether what a Style or Variant line says besides its names is the
    user's: more than two in five of its words are not the catalog's own
    description of what it names."""
    words = _WORD_RE.findall(rest.lower())
    own = {w for look in catalog_looks for w in _WORD_RE.findall(look.lower())} | _OTHERS_FILLER
    own |= {"speedometer", "speedo", "layout", "with", "beside", "plus"}
    return bool(words) and sum(w in own for w in words) * 5 < len(words) * 3


def _others_are_catalog(rest: str) -> bool:
    for group in _PARENS_RE.findall(rest):
        if set(_WORD_RE.findall(group.lower())) - _OTHERS_FILLER - _catalog_words():
            return False
    return True


def plan_for_build(text: str) -> str:
    """`text` with a plan's Style line cut down to the style's name (and the
    accent written after it), and its Variant line to the layout names,
    when the rest of each line is the catalog's own description and the list
    of the others. Anything else on a line is left as written."""
    def cut_style(m: "re.Match[str]") -> str:
        theme, accent, rest = _style_parts(m.group(2))
        if theme is None or not rest:
            return m.group(0)
        name = theme.name + (f", {ACCENTS[accent].name} accent" if accent else "")
        others = _OTHERS_RE.search(rest)
        if others:
            listed = set(_WORD_RE.findall(others.group(1).lower())) - _OTHERS_FILLER
            if listed - _catalog_words():
                return m.group(0)               # a note of the user's, not the other styles
            rest = rest[:others.start()]
        phrase = rest.strip(" \t—–-:;,.")
        if rest.strip() and rest.strip()[0] not in "—–-:":
            return m.group(0)                   # "NEON ESPORTS with pink trim"
        if _own_words(phrase, [theme.look]):
            return m.group(0)                   # the user's own words about the look
        return m.group(1) + name

    def cut_variant(m: "re.Match[str]") -> str:
        line = m.group(2)
        found, speedo, rest = _variant_parts(line)
        if not found or not _others_are_catalog(line):
            return m.group(0)
        looks = [VARIANTS[b][k].look for b, k in found.items()] + ([SPEEDOS[speedo].look] if speedo else [])
        phrase = re.sub(r"(?<![a-z])and(?![a-z])", " ", rest.strip(" \t—–-:;,.*_`"))
        if _own_words(phrase, looks):
            return m.group(0)
        names = [VARIANTS[b][found[b]].name + (f" with a {SPEEDOS[speedo].name} speedometer"
                                                if b == "hud" and speedo else "")
                 for b in BASES if b in found]
        return m.group(1) + " and ".join(names)
    if not text:
        return text
    return _VARIANT_LINE_RE.sub(cut_variant, _STYLE_LINE_RE.sub(cut_style, text))


# ─── A look: what a plan names, what the words ask for, what the server picks ─

@dataclass(frozen=True)
class Named:
    """The parts of a look a plan or the user's words name; None / missing
    where they say nothing."""
    theme: Optional[str] = None
    accent: Optional[str] = None
    variants: "tuple[tuple[str, str], ...]" = ()
    speedo: Optional[str] = None

    def __bool__(self) -> bool:
        return bool(self.theme or self.accent or self.variants or self.speedo)

    def over(self, other: "Named") -> "Named":
        """This, with what it leaves unsaid taken from `other`."""
        variants = dict(other.variants)
        variants.update(dict(self.variants))
        theme = self.theme or other.theme
        accent = self.accent if (self.accent or self.theme) else other.accent
        return Named(theme, accent, tuple((b, variants[b]) for b in BASES if b in variants),
                     self.speedo or other.speedo)


_REQUESTED_CHANGE_RE = re.compile(r"(?im)^[ \t]*Requested change:[ \t]*")
_STYLE_WORDS = r"(?:style|theme|look|skin|design)"
_LAYOUT_WORDS = r"(?:layout|variant|view|arrangement|menu|hud|tablet)"


def _plan_lines(text: str) -> Named:
    """What a plan's Look & feel block names on its Style and Variant lines."""
    theme = accent = speedo = None
    variants: "dict[str, str]" = {}
    m = _STYLE_LINE_RE.search(text)
    if m:
        t, accent, _ = _style_parts(m.group(2))
        theme = t.key if t else None
    m = _VARIANT_LINE_RE.search(text)
    if m:
        variants, speedo, _ = _variant_parts(m.group(2))
    return Named(theme, accent, tuple((b, variants[b]) for b in BASES if b in variants), speedo)


def _words_named(text: str) -> Named:
    """What free words name, read carefully: a style's name next to a word
    like "style" or "theme" (a police "terminal" or "department" is not a
    style), a layout's name of two words anywhere or of one word next to
    "layout" or after "like a" / "as a" ("a police dashboard" is a resource,
    "the boss menu as a dashboard" a layout), an accent as "<colour> accent"."""
    theme = accent = speedo = None
    variants: "dict[str, str]" = {}
    for t in sorted(THEMES.values(), key=lambda t: -len(t.name)):
        name = _name_re(t.name)
        pat = (name if " " in t.name else
               rf"{name}[ \t]+{_STYLE_WORDS}|{_STYLE_WORDS}[ \t]*(?:[:=]|of|like)?[ \t]*{name}")
        if re.search(pat, text, re.IGNORECASE):
            theme = t.key
            break
    m = re.search(r"(" + _alternation([a.name for a in ACCENTS.values()]) + r")[ \t]+accents?(?![a-z])",
                  text, re.IGNORECASE)
    if m:
        accent = _ACCENT_BY_NAME[m.group(1).lower()]
    for base, vs in VARIANTS.items():
        for v in sorted(vs.values(), key=lambda v: -len(v.name)):
            name = _name_re(v.name)
            pat = name if " " in v.name else (rf"{name}[ \t]+{_LAYOUT_WORDS}|{_LAYOUT_WORDS}[ \t]*[:=][ \t]*{name}"
                                              rf"|(?<![a-z])(?:like|as)[ \t]+(?:an?|the)[ \t]+{name}")
            if re.search(pat, text, re.IGNORECASE):
                variants.setdefault(base, v.key)
                break
    m = _SPEEDO_NAMES_RE.search(text)
    if m:
        speedo = _SPEEDO_BY_NAME[m.group(1).lower()].key
    return Named(theme, accent, tuple((b, variants[b]) for b in BASES if b in variants), speedo)


def named_look(text: str) -> Named:
    """The look a plan or a description names: the Style and Variant lines of
    its Look & feel block (else what its words name), then each
    "Requested change:" after it, the newest last — a change that asks for
    another style wins over the plan it changes."""
    pieces = _REQUESTED_CHANGE_RE.split(text or "")
    head = pieces[0]
    named = _plan_lines(head)
    if not (_STYLE_LINE_RE.search(head) or _VARIANT_LINE_RE.search(head)):
        named = _words_named(head)
    for change in pieces[1:]:
        named = _words_named(change).over(named)
    return named


# Words about how a UI looks — a colour, an arrangement, a style — beyond the
# catalog's names. "User said nothing about the look" is decided on these and
# never asked of a model. Bulgarian too: a request may reach this untranslated.
_COLOUR_RE = re.compile(
    r"(?<![a-z])(?:red|blue|green|yellow|orange|purple|violet|pink|cyan|teal|gold(?:en)?|black|white|gr[ae]y|lime|"
    r"amber|navy|magenta|turquoise|beige|brown|silver)(?![a-z])"
    r"|#[0-9a-f]{3,8}(?![0-9a-z])|\brgba?\(|(?<![a-z])colou?rs?(?![a-z])"
    r"|червен|син[ия]?\b|зелен|жълт|оранжев|лилав|розов|черен|черн[ия]|бял|бели|сив|златист|цвят|цветов",
    re.IGNORECASE)
_NOT_A_COLOUR_RE = re.compile(r"(?<![a-z])(?:black[ -]?(?:market|money|list)|gold[ -]?(?:bars?|chains?|rings?|"
                              r"coins?|nuggets?|ore|watch(?:es)?)|green[ -]?zones?|red[ -]?light|white[ -]?list(?:ed)?|"
                              r"blue[ -]?prints?|red[ -]?zones?|orange[ -]?juice|grey[ -]?market)(?![a-z])",
                              re.IGNORECASE)
_LOOK_WORDS_RE = re.compile(
    r"(?<![a-z])(?:layout|theme[sd]?|styled?|styling|design(?:ed)?|look(?:s| like)?|aesthetic|vibe|skin|font|"
    r"neon|minimal(?:ist)?|futuristic|retro|modern|sleek|glass(?:y|morphism)?|dark mode|light mode|"
    r"sidebar|side bar|drawer|full[ -]?screen|on the (?:left|right)|(?:left|right|top|bottom)[ -](?:side|corner|edge)|"
    r"at the (?:top|bottom)|cent(?:er|re)d?|corner|grid view|list view|tabs?|rounded|square corners|"
    r"like (?:the|a|an) (?:screenshot|image|picture))(?![a-z])"
    r"|стил|дизайн|изглед|шрифт|отляво|отдясно|вляво|вдясно|в ъгъла|отгоре|отдолу|в средата|оформлени",
    re.IGNORECASE)


def says_look(text: str) -> bool:
    """Whether the user's own words say anything about the look: a style,
    layout, accent or speedometer by name, a colour, an arrangement or a
    style word. A "black market" or a "gold bar" is not a colour."""
    text = text or ""
    if _words_named(text):
        return True
    return bool(_COLOUR_RE.search(_NOT_A_COLOUR_RE.sub(" ", text)) or _LOOK_WORDS_RE.search(text))


_STOP = {"the", "and", "with", "for", "any", "anything", "that", "from", "into", "your", "their", "servers",
         "server", "look", "like", "part", "itself", "should", "everyday", "things", "thing", "picking", "one",
         "few", "classic", "light", "simple", "big", "quick", "modern", "premium", "single"}


def _stems(text: str) -> "set[str]":
    words = re.findall(r"[a-z0-9]{3,}", (text or "").lower())
    return {w[:-1] if w.endswith("s") and len(w) > 3 else w for w in words} - _STOP


def _fit(suits: str, stems: "set[str]") -> int:
    return len(_stems(suits) & stems)


def theme_order(bases: "tuple[str, ...]", text: str) -> "list[str]":
    """Themes by how well their "suits" fit `text`, then in the catalog's
    order; for a page with a HUD, only the themes right over the game."""
    stems = _stems(text)
    keys = [k for k, t in THEMES.items() if t.hud or "hud" not in bases]
    return sorted(keys, key=lambda k: (-_fit(THEMES[k].suits, stems), list(THEMES).index(k)))


def variant_order(base: str, text: str) -> "list[str]":
    stems = _stems(text)
    keys = list(VARIANTS[base])
    return sorted(keys, key=lambda k: (-_fit(VARIANTS[base][k].suits, stems), keys.index(k)))


def repeats(look: Look, other: Look) -> bool:
    """Whether `look` is `other` again: the same theme and the same layout on
    every base both use (one base in common at least). An accent alone does
    not make a look new."""
    if look.theme != other.theme:
        return False
    common = [b for b, _ in look.variants if other.variant(b)]
    return bool(common) and all(look.variant(b) == other.variant(b) for b in common)


# The base whose layout changes first when a look must move: the one the
# player works in.
_MAIN_ORDER = ("app", "panel", "hud")


def _with_layout(look: Look, base: str, key: str, named_speedo: Optional[str]) -> Look:
    variants = tuple((b, key if b == base else v) for b, v in look.variants)
    speedo = look.speedo
    if base == "hud" and not named_speedo:
        speedo = VARIANTS["hud"][key].speedo or DEFAULT_SPEEDO
    return Look(look.theme, variants, look.accent, speedo)


def _allowed(theme: str, accent: Optional[str]) -> Optional[str]:
    return accent if accent in THEMES[theme].accents else None


def avoid(look: Look, text: str, recent: "Sequence[Look]", named: Named = Named()) -> Look:
    """`look`, or the nearest look that is none of `recent`: another layout
    of the main base first, then of the others, then another theme — each in
    the order of how well it fits `text`. What `named` names never moves (the
    user's words win). Deterministic."""
    if not any(repeats(look, r) for r in recent):
        return look
    fixed = dict(named.variants)
    bases = tuple(b for b, _ in look.variants)
    for base in (b for b in _MAIN_ORDER if b in bases and b not in fixed):
        for key in variant_order(base, text):
            cand = _with_layout(look, base, key, named.speedo)
            if not any(repeats(cand, r) for r in recent):
                return cand
    if named.theme is None:
        for theme in theme_order(bases, text):
            cand = Look(theme, look.variants, _allowed(theme, look.accent), look.speedo)
            if not any(repeats(cand, r) for r in recent):
                return cand
    return look


def pick_look(bases: "tuple[str, ...]", text: str, recent: "Sequence[Look]" = (),
              named: Optional[Named] = None) -> Look:
    """The look of a page on `bases`: what `named` names (a plan's lines, the
    user's words), the rest picked by how well it fits `text` and, when
    `recent` is given (the user said nothing about the look), so that the
    whole is none of those looks. A tablet's menus take its parts, not a
    layout of their own, unless one is named."""
    named = named or Named()
    chosen = dict(named.variants)
    variants = tuple((b, chosen.get(b) or variant_order(b, text)[0]) for b in BASES
                     if b in bases and (b != "panel" or "app" not in bases or "panel" in chosen))
    theme = named.theme or theme_order(bases, text)[0]
    speedo = None
    if "hud" in bases:
        speedo = named.speedo or VARIANTS["hud"][dict(variants)["hud"]].speedo or DEFAULT_SPEEDO
    look = avoid(Look(theme, variants, _allowed(theme, named.accent), speedo), text, recent, named)
    if look.accent is None and named.accent is None and named.theme is None:
        # The same theme again (with another layout): an accent of its own
        # the last looks with it did not use, so it reads as new too.
        used = {r.accent for r in recent if r.theme == look.theme}
        if look.theme in {r.theme for r in recent}:
            accent = next((a for a in THEMES[look.theme].accents if a not in used), None)
            look = Look(look.theme, look.variants, accent, look.speedo)
    return look


def another_look(current: Look, text: str, used: "Sequence[Look]", recent: "Sequence[Look]" = (),
                 layout: bool = True) -> Look:
    """Design mode's "Try another look": a theme and main layout this resource
    has not had (`used`, oldest first), right for its bases and its words,
    and where possible none of the account's last looks (`recent`); a pair
    unlike the current one in both its parts first. Once every pair has been
    used, the oldest comes round again. Other bases keep their layouts.
    `layout` False (a UI too big to rewrite): the theme and accent alone."""
    bases = tuple(b for b, _ in current.variants) or ("panel",)
    main = next((b for b in _MAIN_ORDER if b in bases), "panel")
    stems = _stems(text)
    used_pairs = {(u.theme, u.variant(main)) for u in used} | {(current.theme, current.variant(main))}
    themes = theme_order(bases, text)
    layouts = variant_order(main, text) if layout else [current.variant(main) or DEFAULT_VARIANT[main]]
    if not layout:
        used_pairs = {(u.theme, layouts[0]) for u in used if u.variant(main) == layouts[0]} | {
            (current.theme, layouts[0])}
    cands = sorted(((t, v) for t in themes for v in layouts),
                   key=lambda p: (p[0] == current.theme or p[1] == current.variant(main),
                                  -(_fit(THEMES[p[0]].suits, stems) + _fit(VARIANTS[main][p[1]].suits, stems)),
                                  themes.index(p[0]), layouts.index(p[1])))

    def make(pair: "tuple[str, str]") -> Look:
        look = _with_layout(Look(pair[0], current.variants or ((main, pair[1]),), None, current.speedo),
                            main, pair[1], None)
        if pair[0] in {u.theme for u in used} | {current.theme}:
            taken = {u.accent for u in [*used, current] if u.theme == pair[0]}
            look = Look(look.theme, look.variants, next((a for a in THEMES[pair[0]].accents if a not in taken), None),
                        look.speedo)
        return look
    fresh = [p for p in cands if p not in used_pairs]
    for pair in fresh:
        if not any(repeats(make(pair), r) for r in recent):
            return make(pair)
    if fresh:
        return make(fresh[0])
    oldest = next((u for u in used if (u.theme, u.variant(main)) != (current.theme, current.variant(main))), None)
    return oldest or make(cands[0])


def main_base(look: Look) -> Optional[str]:
    """The base whose layout a look is known by: a tablet's app, else the
    menu, else the HUD."""
    return next((b for b in _MAIN_ORDER if look.variant(b)), None)


def as_named(look: Optional[Look]) -> Named:
    """A look as the parts it names (all of them)."""
    return Named(look.theme, look.accent, look.variants, look.speedo) if look else Named()


def _others(chosen: Optional[str], ordered: "list[str]", names: "dict[str, str]", count: int) -> str:
    return ", ".join([names[k] for k in ordered if k != chosen][:count])


def style_line_text(look: Look, text: str, bases: "tuple[str, ...]") -> str:
    """A Style line's value for `look`, as the planner writes one: the name
    (and accent), a dash, its look, two other styles in parentheses."""
    theme = THEMES[look.theme]
    name = theme.name + (f", {ACCENTS[look.accent].name} accent" if look.accent else "")
    others = _others(look.theme, theme_order(bases, text), {k: t.name for k, t in THEMES.items()}, 2)
    return f"{name} — {theme.look} ({others} also available)"


def variant_line_text(look: Look, text: str) -> str:
    """A Variant line's value for `look`: each base's layout, a dash, its
    look; the HUD's speedometer; one other layout of the main base."""
    parts = []
    for base, key in look.variants:
        v = VARIANTS[base][key]
        part = f"{v.name} — {v.look}"
        if base == "hud" and look.speedo:
            part += f", with a {SPEEDOS[look.speedo].name} speedometer"
        parts.append(part)
    main = next((b for b in _MAIN_ORDER if look.variant(b)), None)
    if main:
        others = _others(look.variant(main), variant_order(main, text),
                         {k: v.name for k, v in VARIANTS[main].items()}, 2)
        parts[-1] += f" ({others} also available)"
    return " and ".join(parts)


def vary_plan(plan: str, recent: "Sequence[Look]", text: str = "") -> str:
    """A plan whose Look & feel block names a look one of `recent` already
    has, with its Style and Variant lines moved to the nearest look that is
    none of them (avoid: the main layout first, then the theme). Given only
    when the user said nothing about the look, so the plan's names are the
    planner's, not the user's. A block without a Variant line gets one; a
    plan without a Style line, or a look new already, is returned as it is.
    Deterministic, and never a model call: `text` (the user's words) only
    orders what fits — and when they do say something about the look, the
    plan is theirs and is returned as it is."""
    style = _STYLE_LINE_RE.search(plan or "")
    if style is None or (recent and says_look(text)):
        return plan
    bases = bases_for(plan, default=())
    if not bases:
        return plan
    fit = f"{text}\n{plan}"
    planned = pick_look(bases, fit, (), _plan_lines(plan))
    look = avoid(planned, fit, recent) if recent else planned
    if look.accent and look.theme != planned.theme and look.accent not in THEMES[look.theme].accents:
        look = Look(look.theme, look.variants, None, look.speedo)
    variant = _VARIANT_LINE_RE.search(plan)
    if look == planned and variant is not None and len(_variant_parts(variant.group(2))[0]) == len(look.variants):
        return plan
    if look.theme != planned.theme or look.accent != planned.accent:
        plan = plan[:style.start(2)] + style_line_text(look, fit, bases) + plan[style.end(2):]
    value = variant_line_text(look, fit)
    variant = _VARIANT_LINE_RE.search(plan)
    if variant is not None:
        return plan[:variant.start(2)] + value + plan[variant.end(2):]
    style = _STYLE_LINE_RE.search(plan)
    prefix = style.group(1).replace("Style", "Variant").replace("style", "Variant").replace("STYLE", "Variant")
    return plan[:style.end()] + "\n" + prefix + value + plan[style.end():]


# ─── A built page's look ──────────────────────────────────────────────────────

_HTML_TAG_RE = re.compile(r"<html\b([^>]*)>", re.IGNORECASE)
_OPEN_TAG_RE = re.compile(r"<[a-z][a-z0-9-]*\b([^>]*)>", re.IGNORECASE)


def _attr(attrs: str, name: str) -> Optional[str]:
    m = re.search(r"(?<![\w-])" + re.escape(name) + r"\s*=\s*[\"']([^\"']*)[\"']", attrs, re.IGNORECASE)
    return m.group(1).strip().lower() if m else None


def look_of(files: "Optional[list[dict]]") -> Optional[Look]:
    """The look a page on the kit was built with, read off its markup: the
    theme and accent on <html>, each base's layout on its root, the
    speedometer's style. None when the resource ships no kit page."""
    files = [f for f in files or [] if isinstance(f, dict)]
    if find(files) is None:
        return None
    pages = [f for f in files if (f.get("name") or "").lower().endswith((".html", ".htm"))]
    if not pages:
        return None
    theme = accent = speedo = None
    variants: "dict[str, str]" = {}
    for page in pages:
        text = page.get("content") or ""
        m = _HTML_TAG_RE.search(text)
        if m:
            theme = theme or _attr(m.group(1), "data-theme")
            accent = accent or _attr(m.group(1), "data-accent")
        for attrs in _OPEN_TAG_RE.findall(text):
            layout = _attr(attrs, "data-layout")
            if layout in _VARIANT_BASE:
                variants.setdefault(_VARIANT_BASE[layout], layout)
            speedo = speedo or (_attr(attrs, "data-speedo") if _attr(attrs, "data-speedo") in SPEEDOS else None)
    return Look(theme if theme in THEMES else DEFAULT_THEME,
                tuple((b, variants[b]) for b in BASES if b in variants),
                accent if accent in ACCENTS else None, speedo)


def page_look(files: "Optional[list[dict]]") -> Optional[Look]:
    """look_of with every base the page uses given a layout: a page from
    before kit 2 has no data-layout, and looks like its base's default one
    (a tablet's menus take its parts). None without a kit page."""
    look = look_of(files)
    if look is None:
        return None
    have = dict(look.variants)
    bases = bases_in(files or [])
    variants = tuple((b, have.get(b) or DEFAULT_VARIANT[b]) for b in BASES
                     if b in have or (b in bases and (b != "panel" or "app" not in bases)))
    speedo = look.speedo or (DEFAULT_SPEEDO if "hud" in dict(variants) else None)
    return Look(look.theme, variants, look.accent, speedo)


_KIT_VERSION_RE = re.compile(re.escape(MARKER) + r"[ \t]+(\d+)")


def kit_version(kit_file: Optional[dict]) -> int:
    """The kit version a resource's own kit.css was written as (1 before kit 2)."""
    m = _KIT_VERSION_RE.search(((kit_file or {}).get("content") or "")[:200])
    return int(m.group(1)) if m else 1


_ROOTS = {"hud": ("the HUD's root", '<div class="hud" data-layout="{key}">'),
          "panel": ("the menu's root", '<div class="screen" data-layout="{key}">'),
          "app": ("the tablet's root", '<div class="screen" data-layout="{key}">')}


def look_line(look: Optional[Look], first_kit: bool = False) -> str:
    """What a build is told, in its request, about the look it writes: the
    exact attributes, so no name is left to be mapped by the model."""
    if first_kit:
        return ("UI kit look: this page is on the first version of the UI kit. Keep its theme, markup and classes "
                "as they are; add no data-layout, data-accent or data-speedo.")
    if look is None:
        return ""
    html = f'<html lang="en" data-theme="{look.theme}"' + (f' data-accent="{look.accent}"' if look.accent else "") + ">"
    parts = [f"`{html}`"]
    for base, key in look.variants:
        what, tag = _ROOTS[base]
        parts.append(f"{what} `{tag.format(key=key)}`")
    if look.speedo and look.variant("hud"):
        parts.append(f'a speedometer, when it has one, `<div class="speedo" data-speedo="{look.speedo}">`')
    return f"UI kit look ({look.label()}), write exactly: " + "; ".join(parts) + "."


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


def prompt_layouts(bases: "tuple[str, ...]", look: Optional[Look]) -> "tuple[tuple[str, str], ...]":
    """(base, layout) for each base a build is shown: the look's layout, the
    default where it names none, and "" (its parts, no markup of a layout of
    its own) for the menu parts a tablet is built from."""
    chosen = dict(look.variants) if look else {}
    return tuple((b, chosen.get(b) or ("" if b == "panel" and "app" in bases else DEFAULT_VARIANT[b]))
                 for b in BASES if b in bases)


@lru_cache(maxsize=None)
def build_prompt(bases: "tuple[str, ...]", layouts: "tuple[tuple[str, str], ...]" = ()) -> str:
    """The build's system block for a UI on the kit: how to wire and use it,
    the FiveM facts, and for each base in `bases` the markup of its layout
    (`layouts`, from prompt_layouts; a base's default when it has none) and
    its parts. Cached per bases and layouts: every build of the same shape
    shares the prompt cache."""
    template = _PROMPT_PATH.read_text(encoding="utf-8")
    chosen = dict(layouts)
    shown = [b for b in bases if b in BASES]
    return (template
            .replace("{theme_map}", ", ".join(f"{t.name} = `{t.key}`" for t in THEMES.values()))
            .replace("{accents}", " ".join(ACCENTS))
            .replace("{layout_map}", "; ".join(f"{v.name} = `{v.key}`" for b in shown for v in VARIANTS[b].values()))
            .replace("{icons}", " ".join(icon_names()))
            .replace("{bases}", "\n\n".join(base_doc(b, chosen.get(b)) for b in shown))).rstrip() + "\n"


# The note a Design mode job gets about a page built on the kit: the model
# sees the page and style.css, never the kit itself.
DESIGN_NOTE = (
    "This page is built on RP Forge's UI kit: `kit.css`, linked before style.css, styles most of its classes "
    "(hud-zone, stat, speedo, card, panel, tabs, btn, item, row, pill, meter, bar, ico-*...). The kit is not shown "
    "and is never edited or written out. Change the look by overriding in style.css: a theme with <html "
    "data-theme=\"" + " | ".join(THEMES) + "\"> and an accent with data-accent=\"" + " | ".join(ACCENTS) + "\", "
    "a layout with data-layout on the base's root (.screen, .hud; keep the one it has unless asked), a colour or "
    "shape with a token (:root { --accent --accent-hi --on-accent --panel --panel-2 --solid --line --track --text "
    "--text-2 --muted --ok --warn --bad --r --r-lg --font-head --font-body --font-num --c-health --c-armor "
    "--c-hunger --c-thirst --c-fuel --c-cash --c-bank }), a size or place with a rule on the element's class or "
    "id in rem (the kit makes 1rem = 16px at 1080p). A level is the CSS variable --v (0-100) on the element. "
    "Keep kit.css linked first."
)
