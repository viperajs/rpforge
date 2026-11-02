"""UI Preview (2026-10-26): what the preview and its AI edits need from a
resource's files.

  page_name / nui_files  the NUI page (fxmanifest's ui_page) and the HTML, CSS
                         and JS it is made of
  events                 every SendNUIMessage({...}) the client Lua sends, as a
                         payload the preview can post to the page: literal
                         fields as written, Config.X resolved from the config's
                         literal tables, fields filled at run time given a
                         sample value
  relevant_files         what an element edit sends the model: the page, the
                         stylesheets and the scripts that name the element
  lua_excerpts           the client Lua's NUI lines, for a redesign
  contract               nui_contract.contract on the resource

The browser half (frontend-react/src/lib/nuiPreview.ts) assembles the page
from the same files; the two read ui_page and the page's references the same
way.

Pure: Lua through lua_ast, nothing executed.
"""
from __future__ import annotations

import json
import posixpath
import re
from typing import Optional

import lua_ast
import nui_contract
import security_scan
from model_tiers import UI_EDIT_MAX_CODE_BYTES, UI_REDESIGN_LUA_BYTES

PAGE_EXTENSIONS = ("html", "htm")
NUI_EXTENSIONS = ("html", "htm", "css", "js")
MANIFEST_NAMES = ("fxmanifest.lua", "__resource.lua")

MAX_EVENTS = 30
MAX_PAYLOAD_BYTES = 20_000
_MAX_LIST_ITEMS = 50
# How much a resource's names may copy out of its tables while they are read,
# and how deep a table a name may hold. Every table has its own limits, but a
# name reads a whole table: a0 = {…50…}, a1 = {a0, a0…} multiply by 50 a line,
# and four levels of it took 20 s and 2 GB on a 512 MB server. A real Config is
# a few KB; what is past this gets a sample value, like anything unreadable.
MAX_ENV_BYTES = 2_000_000
_MAX_NAME_NESTING = 32

_SEND = ("SendNUIMessage", "SendNuiMessage")
_NUI_LUA_RE = re.compile(r"\b(?:SendNUIMessage|SendNuiMessage|RegisterNUICallback|RegisterNuiCallback(?:Type)?|"
                         r"RegisterRawNuiCallback|SetNuiFocus(?:KeepInput)?)\b")

# A message that opens the UI: its dispatch value, or a field set to true.
_OPEN_VALUE_RE = re.compile(r"open|show|display|visible|toggle|enable|start|init|setup", re.IGNORECASE)
_CLOSE_VALUE_RE = re.compile(r"close|hide|exit|disable|stop|remove|destroy|clear", re.IGNORECASE)
_OPEN_FIELDS = frozenset({"show", "display", "visible", "open", "status", "state", "enable", "enabled",
                          "toggle", "active", "isopen", "isvisible", "shown"})

_LINK_RE = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_SCRIPT_SRC_RE = re.compile(r"<script\b[^>]*\bsrc\s*=\s*(['\"])(.*?)\1[^>]*>", re.IGNORECASE | re.DOTALL)
_ATTR_RE = re.compile(r"\b(rel|href)\s*=\s*(['\"])(.*?)\2", re.IGNORECASE | re.DOTALL)
_CLASS_RE = re.compile(r"^-?[A-Za-z_][\w-]{0,63}$")
_TAG_RE = re.compile(r"^[a-z][a-z0-9-]{0,31}$")


class TooLarge(ValueError):
    """The files an element edit needs are more than the model may be sent."""


def _ext(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[-1].lower() if "." in base else ""


def _by_lower(files: "list[dict]") -> "dict[str, dict]":
    return {(f.get("name") or "").lower(): f for f in files}


def manifest(files: "list[dict]") -> "Optional[security_scan.Manifest]":
    """fxmanifest.lua (or __resource.lua) at the resource's root."""
    found = _by_lower(files)
    for name in MANIFEST_NAMES:
        if name in found:
            return security_scan.Manifest(found[name].get("content") or "")
    return None


def local_path(ref: str, base_dir: str) -> Optional[str]:
    """The resource file a page reference names, or None when it names
    something outside the resource (another site, a data: URL) or nothing.
    `nui://<res>/x` and `https://cfx-nui-<res>/x` are the resource's own
    (what FiveM serves the page from); '/x' is from the resource's root."""
    ref = (ref or "").strip()
    if not ref or ref.startswith(("#", "data:", "blob:", "javascript:", "about:")):
        return None
    m = re.match(r"^(?:nui://[^/]+|https?://cfx-nui-[^/]+)/(.*)$", ref, re.IGNORECASE)
    if m:
        path, base_dir = m.group(1), ""
    elif re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", ref) or ref.startswith("//"):
        return None
    else:
        path = ref
    path = path.split("#", 1)[0].split("?", 1)[0]
    if path.startswith("/"):
        path, base_dir = path.lstrip("/"), ""
    if not path:
        return None
    joined = posixpath.normpath(posixpath.join(base_dir, path))
    if joined.startswith("../") or joined in (".", "..") or joined.startswith("/"):
        return None
    return joined


def page_refs(html: str, base_dir: str) -> "list[tuple[str, str, Optional[str]]]":
    """(kind, as written, local path or None) for every stylesheet and script
    the page loads by URL, in order."""
    refs = []
    for m in _LINK_RE.finditer(html or ""):
        attrs = {a.group(1).lower(): a.group(3) for a in _ATTR_RE.finditer(m.group(0))}
        if "stylesheet" in (attrs.get("rel") or "").lower() and attrs.get("href"):
            refs.append(("css", attrs["href"], local_path(attrs["href"], base_dir)))
    for m in _SCRIPT_SRC_RE.finditer(html or ""):
        refs.append(("js", m.group(2), local_path(m.group(2), base_dir)))
    return refs


def page_name(files: "list[dict]") -> Optional[str]:
    """fxmanifest's ui_page, else the resource's only (or index, or first) HTML file."""
    found = _by_lower(files)
    m = manifest(files)
    if m is not None and m.ui_page:
        path = local_path(m.ui_page, "")
        if path and path.lower() in found:
            return found[path.lower()]["name"]
    pages = sorted((f["name"] for f in files if _ext(f.get("name") or "") in PAGE_EXTENSIONS),
                   key=lambda n: (n.rsplit("/", 1)[-1].lower() != "index.html", n.count("/"), n.lower()))
    return pages[0] if pages else None


def has_ui(files: "list[dict]") -> bool:
    return page_name(files) is not None


def nui_files(files: "list[dict]") -> "list[str]":
    """The page first, then every HTML/CSS/JS file it loads or that sits under
    its folder — never a script fxmanifest runs in the game (client_script
    'x.js' runs in FiveM's JS runtime, not on the page)."""
    page = page_name(files)
    if page is None:
        return []
    found = _by_lower(files)
    m = manifest(files)
    base_dir = posixpath.dirname(page)
    html = found[page.lower()].get("content") or ""
    names = {path.lower() for _kind, _ref, path in page_refs(html, base_dir) if path}
    out = []
    for f in files:
        name = f.get("name") or ""
        low = name.lower()
        if name == page or _ext(name) not in NUI_EXTENSIONS:
            continue
        if m is not None and m.role_of(name):
            continue
        if low in names or (base_dir and low.startswith(base_dir.lower() + "/")):
            out.append(name)
    return [page] + sorted(out, key=str.lower)


# ─── Lua: what the client sends the page ──────────────────────────────────────

def lua_files(files: "list[dict]", m: "Optional[security_scan.Manifest]" = None) -> "list[security_scan.LuaFile]":
    """Every Lua file but the manifest, with the role fxmanifest gives it
    (security_scan's own rule)."""
    m = m if m is not None else manifest(files)
    out = []
    for f in files:
        name = f.get("name") or ""
        if not name.lower().endswith(".lua") or name.lower() in MANIFEST_NAMES:
            continue
        role = (m.role_of(name) if m else None) or security_scan._guess_role(name)
        out.append(security_scan.LuaFile(name, f.get("content") or "", role))
    return out


_UNKNOWN = object()


def _number(text: str):
    try:
        value = int(text, 0)
    except ValueError:
        try:
            value = float(text)
        except ValueError:
            return _UNKNOWN
    return value


class _Env(dict):
    """The tables read so far, by name, and how many bytes of them may still be
    copied out (MAX_ENV_BYTES)."""
    left = MAX_ENV_BYTES


def _too_deep(value) -> bool:
    level = [value]
    for _ in range(_MAX_NAME_NESTING):
        level = [v for x in level
                 for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else ())]
        if not level:
            return False
    return True


def _copied(value, env: _Env):
    """A copy of what a name holds (payloads never share objects), while
    MAX_ENV_BYTES lasts; else _UNKNOWN."""
    if env.left <= 0 or _too_deep(value):
        return _UNKNOWN
    text = json.dumps(value)
    env.left -= len(text)
    return json.loads(text) if env.left >= 0 else _UNKNOWN


def _literal(node, env: _Env, depth: int = 0):
    """The value of a Lua expression made of literals and names `env` knows
    (Config.X), else _UNKNOWN. Tables of named fields become objects, tables
    of positional fields lists (cut at _MAX_LIST_ITEMS); a sub-value that
    can't be read is left out."""
    if node is None or depth > 12:
        return _UNKNOWN
    kind = node.kind
    if kind == "String":
        return node.value
    if kind == "Number":
        return _number(node.value)
    if kind == "True":
        return True
    if kind == "False":
        return False
    if kind == "Nil":
        return None
    if kind == "Paren":
        return _literal(getattr(node, "expr", None), env, depth + 1)
    if kind == "UnOp" and node.op == "-":
        value = _literal(node.operand, env, depth + 1)
        return -value if isinstance(value, (int, float)) and not isinstance(value, bool) else _UNKNOWN
    if kind == "BinOp" and node.op == "..":
        left, right = _literal(node.left, env, depth + 1), _literal(node.right, env, depth + 1)
        if isinstance(left, (str, int, float)) and isinstance(right, (str, int, float)) \
                and not isinstance(left, bool) and not isinstance(right, bool):
            return f"{left}{right}"
        return _UNKNOWN
    if kind == "Table":
        named, positional = {}, []
        for field in node.fields:
            value = _literal(field.value, env, depth + 1)
            if field.named:
                key = _literal(field.key, env, depth + 1)
                if value is _UNKNOWN or not isinstance(key, (str, int)) or isinstance(key, bool):
                    continue
                named[str(key)] = value
            elif value is not _UNKNOWN and len(positional) < _MAX_LIST_ITEMS:
                positional.append(value)
        if named and positional:
            return {**{str(i + 1): v for i, v in enumerate(positional)}, **named}
        return named if named else positional
    if kind in ("Name", "Index"):
        path = lua_ast.dotted(node)
        if not path:
            return _UNKNOWN
        value = env
        for part in path.split("."):
            if not isinstance(value, dict) or part not in value:
                return _UNKNOWN
            value = value[part]
        return _copied(value, env)
    return _UNKNOWN


def _assign(env: dict, path: "list[str]", value) -> None:
    target = env
    for part in path[:-1]:
        nxt = target.get(part)
        if not isinstance(nxt, dict):
            nxt = target[part] = {}
        target = nxt
    if isinstance(value, dict) and isinstance(target.get(path[-1]), dict):
        target[path[-1]].update(value)
    else:
        target[path[-1]] = value


def config_env(lua: "list[security_scan.LuaFile]") -> _Env:
    """The literal tables the resource's top-level code assigns to global
    dotted names (Config = {...}, Config.Items = {...}), shared files first."""
    env = _Env()
    ordered = sorted(lua, key=lambda f: (f.role != "shared", f.name.lower()))
    for f in ordered:
        if f.ast is None:
            continue
        for stmt in f.ast.body:
            if stmt.kind == "Assign":
                pairs = zip(stmt.targets, stmt.values)
            elif stmt.kind == "Local" and not stmt.unpack:
                pairs = ((lua_ast.Node("Name", stmt.line, name=n), v) for n, v in zip(stmt.names, stmt.values))
            else:
                continue
            for target, value in pairs:
                path = lua_ast.dotted(target)
                literal = _literal(value, env)
                if path and literal is not _UNKNOWN:
                    _assign(env, path.split("."), literal)
    return env


def _page_text(files: "list[dict]") -> str:
    found = _by_lower(files)
    return "\n".join(found[n.lower()].get("content") or "" for n in nui_files(files))


def sample_value(field: str, page_js: str):
    """A stand-in for a field the Lua fills at run time: what the page does
    with data.<field> first (a list it loops over, a number it formats), then
    the field's name."""
    f = re.escape(field)
    if re.search(rf"\.{f}\s*(?:\?\.|\.)\s*(?:forEach|map|filter|reduce|some|every|find|length|slice|sort)\b"
                 rf"|\bof\s+[\w$.]*\.{f}\b|\.{f}\s*\[\s*\d", page_js):
        return []
    if re.search(rf"\.{f}\s*(?:\?\.|\.)\s*(?:toFixed|toLocaleString|toPrecision)\b", page_js):
        return 1000
    low = field.lower()
    if low in _OPEN_FIELDS or re.match(r"^(?:is|has|can|show)[A-Z_]", field):
        return True
    if re.search(r"health|armou?r|hunger|thirst|stamina|fuel|oxygen|stress|percent|progress|voice", low):
        return 75
    if re.search(r"money|cash|bank|price|amount|balance|cost|total|salary|black", low):
        return 1000
    if re.search(r"count|level|qty|quantity|amount|time|seconds|minutes|id$|index|max|min|speed|rpm|gear", low):
        return 1
    if low in ("data", "payload", "info", "player", "config", "options", "settings"):
        return {}
    if low.endswith("s") or re.search(r"list|items|entries|rows", low):
        return []
    return "Sample"


def _opens(key_value: str, payload: dict) -> bool:
    if _OPEN_VALUE_RE.search(key_value) and not _CLOSE_VALUE_RE.search(key_value):
        return True
    return any(v is True and k.lower() in _OPEN_FIELDS for k, v in payload.items())


def events(files: "list[dict]") -> "list[dict]":
    """Every SendNUIMessage({...}) the client Lua sends with a table literal:
    {key, value, payload, opens, file, line, sample: [fields given a sample
    value]}. `key`/`value` is its dispatch field (type, action, ...; None
    when it has none). Duplicates (same payload) are listed once."""
    m = manifest(files)
    lua = lua_files(files, m)
    env = config_env(lua)
    page_js = _page_text(files)
    out, seen = [], set()
    for f in lua:
        if f.ast is None or not f.client_side:
            continue
        for n in lua_ast.walk(f.ast):
            if not (n.kind == "Call" and lua_ast.final_name(n) in _SEND and n.args):
                continue
            table = n.args[0]
            if table.kind != "Table":
                continue
            payload, sample = {}, []
            for field in table.fields:
                if not field.named:
                    continue
                key = _literal(field.key, env)
                if not isinstance(key, str):
                    continue
                value = _literal(field.value, env)
                if value is _UNKNOWN:
                    value = sample_value(key, page_js)
                    sample.append(key)
                payload[key] = value
            key = next((k for k in nui_contract.DISPATCH_KEYS if isinstance(payload.get(k), str)
                        and k not in sample), None)
            text = json.dumps(payload, sort_keys=True)
            if text in seen or len(text.encode("utf-8")) > MAX_PAYLOAD_BYTES:
                continue
            seen.add(text)
            out.append({"key": key, "value": payload.get(key) if key else None, "payload": payload,
                        "opens": _opens(str(payload.get(key) or ""), payload), "file": f.name,
                        "line": n.line, "sample": sample})
            if len(out) >= MAX_EVENTS:
                return out
    return out


def lua_excerpts(files: "list[dict]", limit: int = UI_REDESIGN_LUA_BYTES) -> str:
    """The client Lua's NUI lines — every SendNUIMessage, RegisterNUICallback
    and SetNuiFocus with three lines either side, numbered — cut at `limit`
    bytes, for a redesign that must keep what the Lua sends and expects."""
    m = manifest(files)
    parts, size = [], 0
    for f in lua_files(files, m):
        if not f.client_side:
            continue
        lines = f.content.split("\n")
        hits = [i for i, line in enumerate(lines) if _NUI_LUA_RE.search(line)]
        if not hits:
            continue
        ranges: "list[list[int]]" = []
        for i in hits:
            lo, hi = max(0, i - 3), min(len(lines), i + 4)
            if ranges and lo <= ranges[-1][1]:
                ranges[-1][1] = max(ranges[-1][1], hi)
            else:
                ranges.append([lo, hi])
        block = [f"--- {f.name} ---"]
        for lo, hi in ranges:
            block += [f"{i + 1:>5} | {lines[i]}" for i in range(lo, hi)] + ["  ..."]
        text = "\n".join(block)
        if size + len(text.encode("utf-8")) > limit:
            room = limit - size
            if room > 200:
                parts.append(text.encode("utf-8")[:room].decode("utf-8", "ignore") + "\n  … (cut)")
            break
        parts.append(text)
        size += len(text.encode("utf-8")) + 1
    return "\n".join(parts)


def contract(files: "list[dict]") -> Optional[dict]:
    m = manifest(files)
    return nui_contract.contract(files, lua_files(files, m), m)


# ─── Element edits: what the model is sent ────────────────────────────────────

def _names_of(element: dict) -> "tuple[list[str], Optional[str], Optional[str]]":
    classes = [c for c in (element.get("classes") or []) if isinstance(c, str) and _CLASS_RE.match(c)]
    ident = element.get("id") if isinstance(element.get("id"), str) and _CLASS_RE.match(element["id"]) else None
    tag = element.get("tag") if isinstance(element.get("tag"), str) and _TAG_RE.match(element["tag"]) else None
    return classes, ident, tag


def _mentions(text: str, names: "list[str]") -> int:
    return sum(len(re.findall(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text)) for n in names)


def relevant_files(files: "list[dict]", elements, limit: int = UI_EDIT_MAX_CODE_BYTES) -> "list[dict]":
    """The files an element edit sends the model: the page each element is on,
    the stylesheets that name their ids, classes or tags, and the scripts that
    name their ids or classes (or a tag, when a script created that element) —
    most mentions first, while they fit in `limit` bytes. `elements` is one
    picked element or a list of them (Design mode's pins, sent as one edit).
    The page's first stylesheet goes too when none names them (the model needs
    somewhere to put a new rule). TooLarge when the pages alone don't fit."""
    if isinstance(elements, dict):
        elements = [elements]
    names = nui_files(files)
    if not names:
        return []
    found = _by_lower(files)
    pages, css_names, js_names, css_tags, built_tags = [], [], [], [], []
    for element in elements:
        hint = element.get("file")
        page = names[0]
        if isinstance(hint, str) and hint.lower() in found and _ext(hint) in PAGE_EXTENSIONS and hint in names:
            page = found[hint.lower()]["name"]
        if page not in pages:
            pages.append(page)
        classes, ident, tag = _names_of(element)
        css_names += [f".{c}" for c in classes] + ([f"#{ident}"] if ident else [])
        js_names += classes + ([ident] if ident else [])
        if tag:
            css_tags.append(tag)
            if hint is None:
                built_tags.append(tag)
    # One mention of a name counts once, however many pins share it.
    css_names, js_names = list(dict.fromkeys(css_names)), list(dict.fromkeys(js_names))
    css_tags, built_tags = list(dict.fromkeys(css_tags)), list(dict.fromkeys(built_tags))

    def size(f):
        return len((f.get("content") or "").encode("utf-8"))

    page_files = [found[page.lower()] for page in pages]
    total = sum(size(f) for f in page_files)
    if total > limit:
        raise TooLarge(f"{pages[0] if len(pages) == 1 else ', '.join(pages)} "
                       f"{'is' if len(pages) == 1 else 'are'} {total // 1000 + 1} KB — an element edit can send "
                       f"at most {limit // 1000} KB of code")
    scored = []
    for name in names:
        if name in pages:
            continue
        f = found[name.lower()]
        text = f.get("content") or ""
        ext = _ext(name)
        if ext == "css":
            score = sum(text.count(n) for n in css_names)
            score += sum(1 for tag in css_tags
                         if re.search(rf"(?:^|[\s,>+~}}(]){re.escape(tag)}(?![\w-])\s*[{{,:.\[#\s>+~]", text, re.M))
        elif ext == "js":
            score = _mentions(text, js_names)
            score += sum(1 for tag in built_tags
                         if re.search(rf"createElement\(\s*['\"`]{re.escape(tag)}['\"`]|<{re.escape(tag)}\b", text))
        else:
            continue
        if score:
            scored.append((-score, name.lower(), f))
    picked = list(page_files)
    for _score, _name, f in sorted(scored, key=lambda s: (s[0], s[1])):
        if total + size(f) <= limit:
            picked.append(f)
            total += size(f)
    if not any(_ext(f["name"]) == "css" for f in picked):
        linked = [path for kind, _ref, path in page_refs(page_files[0].get("content") or "",
                                                          posixpath.dirname(pages[0]))
                  if kind == "css" and path and path.lower() in found]
        for path in linked[:1]:
            f = found[path.lower()]
            if total + size(f) <= limit:
                picked.append(f)
                total += size(f)
    return picked
