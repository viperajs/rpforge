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

import nui_contract
import nui_lua
import nui_samples
import security_scan
import ui_kit
from model_tiers import UI_EDIT_MAX_CODE_BYTES, UI_REDESIGN_LUA_BYTES

PAGE_EXTENSIONS = ("html", "htm")
NUI_EXTENSIONS = ("html", "htm", "css", "js")
MANIFEST_NAMES = ("fxmanifest.lua", "__resource.lua")

MAX_EVENTS = 40
MAX_SCREENS = 12
MAX_CALLBACKS = 40
MAX_PER_GROUP = 8
MAX_NOTIFICATIONS_SHOWN = 3
MAX_PAYLOAD_BYTES = 20_000

_SEND = ("SendNUIMessage", "SendNuiMessage")
_NUI_LUA_RE = re.compile(r"\b(?:SendNUIMessage|SendNuiMessage|RegisterNUICallback|RegisterNuiCallback(?:Type)?|"
                         r"RegisterRawNuiCallback|SetNuiFocus(?:KeepInput)?)\b")

# A message that opens the UI: its dispatch value, or a field set to true.
_OPEN_VALUE_RE = re.compile(r"open|show|display|visible|toggle|enable|start|init|setup", re.IGNORECASE)
_CLOSE_VALUE_RE = re.compile(r"close|hide|exit|disable|stop|remove|destroy|clear", re.IGNORECASE)
_OPEN_FIELDS = frozenset({"show", "display", "visible", "open", "status", "state", "enable", "enabled",
                          "toggle", "active", "isopen", "isvisible", "shown"})
# A state message that sets the page up: played before the others.
_CONFIGURE_RE = re.compile(r"config|setting|setup|init|locale|lang|layout|theme|pref|translat|strings|labels",
                           re.IGNORECASE)
_NOTIFY_WORDS = frozenset({"notify", "notification", "notifications", "notif", "toast", "alert", "alerts"})
# A field that says the page (or a part of it) is shown: showPhone, isOpen, displayHud.
_SHOWN_FIELD_RE = re.compile(r"^(?i:show|display|visible|open|is_?open|is_?visible|is_?shown|enabled?)(?:[A-Z_]\w*)?$")
# A command, event or callback that closes something names no screen.
_MODE_FIELD_RE = re.compile(r"^(?:mode|panel|view|tab|page|screen|section|menu|app)$", re.IGNORECASE)
# A callback or event that only says the page is ready names no screen.
_HANDSHAKE_WORDS = frozenset({"ui", "nui", "ready", "loaded", "init", "initialized", "mounted", "booted"})
_CLOSING_WORDS = frozenset({"close", "hide", "exit", "remove", "delete", "cancel", "disconnect", "stop", "end", "quit"})
_SCREEN_VERBS = frozenset({"open", "show", "display", "toggle", "start", "enable", "init", "setup", "launch",
                           "enter", "set", "send", "update", "refresh", "load"})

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
    'x.js' runs in FiveM's JS runtime, not on the page), and never the UI kit
    (ui_kit): no model edits or rewrites that file, a job changes the look
    in the resource's own stylesheet."""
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
        if name == page or _ext(name) not in NUI_EXTENSIONS or ui_kit.is_kit(f):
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


def _page_text(files: "list[dict]") -> str:
    found = _by_lower(files)
    return "\n".join(found[n.lower()].get("content") or "" for n in nui_files(files))


_INLINE_SCRIPT_RE = re.compile(r"<script\b(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)


def page_scripts(files: "list[dict]") -> str:
    """The page's JavaScript — its .js files and inline <script>s — without
    its CSS, whose `.visible .menu` reads like a field of a field."""
    found = _by_lower(files)
    parts = []
    for name in nui_files(files):
        text = found[name.lower()].get("content") or ""
        if _ext(name) == "js":
            parts.append(text)
        elif _ext(name) in PAGE_EXTENSIONS:
            parts.extend(m.group(1) for m in _INLINE_SCRIPT_RE.finditer(text))
    return "\n".join(parts)


def sample_value(field: str, page_js: str):
    """A stand-in for a field the Lua fills at run time (nui_samples.sample)."""
    return nui_samples.sample_value(field, page_js)


def _opens(key_value: str, payload: dict) -> bool:
    if _OPEN_VALUE_RE.search(key_value) and not _CLOSE_VALUE_RE.search(key_value):
        return True
    return any(v is True and k.lower() in _OPEN_FIELDS for k, v in payload.items())


# ─── what the Lua sends, as Design mode plays it ──────────────────────────────

class _Message:
    """One distinct payload and every place it was sent from."""

    def __init__(self, rec):
        self.first = rec
        self.payload = rec.payload
        self.text = rec.text
        self.records: "list[int]" = []
        self.focus = self.free = self.opener = False
        self.key = next((k for k in nui_contract.DISPATCH_KEYS if isinstance(rec.payload.get(k), str)
                         and k not in rec.sampled), None)
        self.value = rec.payload.get(self.key) if self.key else None
        self.leaves = _leaves(rec.payload)
        self.known = self.leaves - rec.samples
        self.role = "state"
        self.notification = False
        self.screen: Optional[str] = None
        self.position = (rec.index, rec.line, rec.order)


def _leaves(value, budget=None) -> int:
    budget = budget if budget is not None else [5000]
    budget[0] -= 1
    if budget[0] < 0:
        return 0
    if isinstance(value, dict):
        return sum(_leaves(v, budget) for v in value.values())
    if isinstance(value, list):
        return sum(_leaves(v, budget) for v in value)
    return 1


def _closes(m: _Message) -> bool:
    """A closer: its value closes (`close`, `hideMenu`), or a field that says
    the page is shown is literally false (`{ showPhone = false }`)."""
    if isinstance(m.value, str) and _CLOSE_VALUE_RE.search(m.value):
        return True
    sampled = set(m.first.sampled)
    if any(v is False and k.lower() in _OPEN_FIELDS and k not in sampled for k, v in m.payload.items()):
        return True
    # No dispatch value, nothing but "shown" flags, all false: `{ showPhone = false }`.
    # (A config's `showHealth = false` sits beside other fields and stays state.)
    known = {k: v for k, v in m.payload.items() if k not in sampled}
    return m.key is None and bool(known) and all(v is False and _SHOWN_FIELD_RE.match(k) for k, v in known.items())


def _notifies(value) -> bool:
    """A notification's message: notify, showNotification, PhoneNotification,
    toast, AddPoliceAlert — never isMapNotifChecked."""
    words = _words(value).lower().split() if isinstance(value, str) else []
    return bool(words) and (words[-1] in _NOTIFY_WORDS or words[0] in _NOTIFY_WORDS)


def _configures(m: _Message) -> bool:
    if isinstance(m.value, str) and _CONFIGURE_RE.search(m.value):
        return True
    return any(_CONFIGURE_RE.fullmatch(k) for k in m.payload if k != m.key)


_CONFIGURE_ORDER = ("config", "setting", "setup", "init", "locale", "lang", "translat", "strings", "labels",
                    "layout", "theme", "pref")


def _configure_rank(m: _Message) -> int:
    """config before settings before … layout before theme: what a page sets
    itself up with first."""
    words = [str(m.value or "")] + [k for k in m.payload if k != m.key]
    ranks = [i for i, word in enumerate(_CONFIGURE_ORDER) for w in words if word in w.lower()]
    return min(ranks) if ranks else len(_CONFIGURE_ORDER)


def _words(text: str) -> str:
    """Words in lower case — an acronym kept (openATM → open ATM, unless the
    whole value shouts: OPEN_MENU → open menu)."""
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text or "")
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text)
    words = re.sub(r"[_\-.:/+]+", " ", text).split()
    if all(w.isupper() for w in words if w.isalpha()):
        return " ".join(words).lower()
    return " ".join(w if len(w) >= 2 and w.isupper() else w.lower() for w in words)


def _without_verbs(words: str) -> str:
    parts = words.split()
    while parts and parts[0].lower() in _SCREEN_VERBS:
        parts.pop(0)
    while parts and parts[-1] in ("ui", "nui", "screen", "page", "panel"):
        parts.pop()
    return " ".join(parts)


def _title(words: str) -> str:
    return words[:1].upper() + words[1:] if words else words


def _screen_label(run, opener: "Optional[_Message]") -> str:
    """Plain words for a screen: the argument that picks it (openUI('settings')
    → Settings), else the command or event that opens it (/mdt, Start
    minigame), else its message (openMenu → Menu)."""
    frame = run.frame
    values = {v for v in (opener.payload.values() if opener else ()) if isinstance(v, str)}
    params = [p for p in (frame.fn.params if frame.fn is not None else []) if p in frame.bound]
    for p in params:
        if frame.bound[p] in values and _words(frame.bound[p]):
            return _title(_words(frame.bound[p]))[:40]
    if params and _words(frame.bound[params[0]]):
        return _title(_words(frame.bound[params[0]]))[:40]
    mode = _mode_word(opener)
    if mode:
        return mode
    kind, name = run.root
    if isinstance(name, str) and name.strip():
        if kind == "command":
            return "/" + name.strip().lstrip("/+")[:40]
        if kind == "option":
            # An interaction's own words: ox_target's "Buy coffee ($5)".
            text = " ".join(name.split())
            return _title(text)[:40] if text else _message_label(opener)
        words = _words(name.rsplit(":", 1)[-1])
        if words.split()[:1] and words.split()[0].lower() in _CLOSING_WORDS | _HANDSHAKE_WORDS:
            return _message_label(opener)
        if kind in ("event", "export") and _without_verbs(words):
            return _title(words)[:40]
        if kind == "nui" and _without_verbs(words):
            return _title(_without_verbs(words))[:40]
    return _message_label(opener)


def _mode_word(m: "Optional[_Message]") -> Optional[str]:
    """The word in the screen's message that picks what it shows (mode:
    'butcher' → Butcher), when the Lua wrote it."""
    if m is None:
        return None
    sampled = set(m.first.sampled)
    for field, value in m.payload.items():
        if field != m.key and field not in sampled and _MODE_FIELD_RE.match(field) and isinstance(value, str) \
                and _words(value) and len(value) <= 40:
            return _title(_words(value))[:40]
    return None


# A screen nothing names: its message has no words (`action = 'open'`).
_UNNAMED = "Main screen"


def _message_label(m: "Optional[_Message]") -> str:
    words = _without_verbs(_words(m.value)) if m is not None and isinstance(m.value, str) else ""
    return _title(words)[:40] if words else _UNNAMED


def ui_messages(files: "list[dict]", steps: int = nui_lua.MAX_STEPS) -> dict:
    """What Design mode plays the page (nui_lua reads it; nothing runs):

      events     every distinct message the client Lua sends, in the order to
                 play them — the state messages that configure the page, the
                 other state, the screens, the closers — each {key, value,
                 payload, opens, role, screen, file, line, sample}. role:
                 'state' (the page's own look: stats, visibility, config),
                 'screen' (sent by code that takes NUI focus, a message such
                 a screen opens with, or a notification) or 'close' (never
                 sent by itself). `opens` is the older contract, kept for a
                 frontend from before.
      screens    [{label, events: [indexes]}]: each screen the Lua can open,
                 in plain words, with every message its code sends, in order.
      callbacks  [{name, response, sample, file, line}]: what each NUI
                 callback answers the page — from the server and its
                 database when it asks them.
    """
    m = manifest(files)
    lua = lua_files(files, m)
    program = nui_lua.analyse(lua, page_scripts(files), steps=steps)
    records = program.records

    by_text: "dict[str, _Message]" = {}
    of_record: "dict[int, _Message]" = {}
    for i, rec in enumerate(records):
        msg = by_text.get(rec.text)
        if msg is None:
            msg = by_text[rec.text] = _Message(rec)
        msg.records.append(i)
        msg.focus |= rec.screen is not None
        msg.free |= rec.screen is None
        msg.opener |= rec.opener
        of_record[i] = msg

    # The same message with less known (a screen re-sent with its panel
    # unknown, the settings before the server answered): the fuller one.
    groups: "dict[tuple, list[_Message]]" = {}
    for msg in by_text.values():
        groups.setdefault((msg.key, msg.value, tuple(sorted(msg.payload))), []).append(msg)

    def modes(m: _Message) -> dict:
        return {k: v for k, v in m.payload.items() if k != m.key and isinstance(v, str) and _MODE_FIELD_RE.match(k)
                and k not in m.first.sampled}

    def same_screen(a: _Message, b: _Message) -> bool:
        """A different mode both know (rental / market) is another screen,
        never a fuller copy; an unknown mode is covered by a known one."""
        ma, mb = modes(a), modes(b)
        return all(mb[k] == v for k, v in ma.items() if k in mb)

    kept: "list[_Message]" = []
    instead: "dict[int, _Message]" = {}
    for group in groups.values():
        alive = []
        for msg in group:
            better = next((o for o in group if o is not msg and o.known >= msg.known and o.leaves >= msg.leaves
                           and (o.known > msg.known or o.leaves > msg.leaves) and same_screen(msg, o)), None)
            if better is None:
                alive.append(msg)
            else:
                instead[id(msg)] = better
        alive.sort(key=lambda x: x.position)
        for msg in alive[MAX_PER_GROUP:]:
            instead[id(msg)] = alive[0]
        kept.extend(alive[:MAX_PER_GROUP])

    def live(msg: _Message) -> _Message:
        hops = 0
        while id(msg) in instead and hops < 10:
            msg, hops = instead[id(msg)], hops + 1
        return msg

    # A message dropped for a fuller one counts where it was sent from.
    for msg in by_text.values():
        if id(msg) in instead:
            target = live(msg)
            target.focus |= msg.focus
            target.free |= msg.free

    openers = {(msg.key, msg.value) for msg in by_text.values() if msg.opener and msg.key}
    for msg in kept:
        if _closes(msg):
            msg.role = "close"
        elif _notifies(msg.value):
            msg.role, msg.notification, msg.screen = "screen", True, "Notification"
        elif msg.focus and not msg.free:
            msg.role = "screen"
        elif msg.key and (msg.key, msg.value) in openers:
            msg.role = "screen"

    # The page keeps the last state message of a kind, so of an `update` sent
    # with and without the player's job (after a logout), only the fuller one.
    by_kind: "dict[tuple, list[_Message]]" = {}
    for msg in kept:
        if msg.role == "state" and msg.key:
            by_kind.setdefault((msg.key, msg.value), []).append(msg)
    for group in by_kind.values():
        for msg in group:
            better = next((o for o in group if o is not msg and o.known >= msg.known and o.leaves >= msg.leaves
                           and (o.known > msg.known or o.leaves > msg.leaves)), None)
            if better is not None:
                instead[id(msg)] = better
    kept = [msg for msg in kept if id(msg) not in instead]

    kept_ids = {id(x) for x in kept}
    screens: "list[dict]" = []
    seen_lists: "dict[tuple, dict]" = {}
    for run in program.screens:
        messages: "list[_Message]" = []
        for i in run.records:
            msg = live(of_record[i])
            if id(msg) in kept_ids and msg not in messages:
                messages.append(msg)
        screen_role = [x for x in messages if x.role == "screen"]
        if not screen_role:
            continue
        openers_here: "list[_Message]" = []
        for i in run.openers:
            msg = live(of_record[i])
            if msg.role == "screen" and msg not in openers_here:
                openers_here.append(msg)
        # One opener sent for each word its mode can be (butcher, license):
        # a screen for each, with the rest of what the code sends.
        variants = [o for o in openers_here if o.key and sum(1 for x in openers_here if x.key == o.key
                                                               and x.value == o.value) > 1]
        for opener in variants or [openers_here[0] if openers_here else screen_role[0]]:
            listed = [x for x in messages if x is opener or x not in variants]
            label = _screen_label(run, opener)
            weak = label == _UNNAMED
            fingerprint = tuple(id(x) for x in listed)
            same = seen_lists.get(fingerprint)
            if same is not None:
                # One screen opened from two places (an interaction and a
                # ready callback): named by the one that says what it is.
                if same["weak"] and not weak:
                    same["label"], same["weak"] = label, False
                continue
            screen = {"label": label, "weak": weak, "messages": listed, "position": opener.position}
            seen_lists[fingerprint] = screen
            screens.append(screen)
    notes = sorted((x for x in kept if x.notification), key=lambda x: x.position)
    if notes:
        # One notification of each shape, at most three at once.
        shapes, shown = set(), []
        for x in notes:
            shape = tuple(sorted(x.payload))
            if shape not in shapes and len(shown) < MAX_NOTIFICATIONS_SHOWN:
                shapes.add(shape)
                shown.append(x)
        screens.append({"label": "Notification", "messages": shown, "position": notes[0].position})
    for msg in sorted(kept, key=lambda x: x.position):
        if msg.role == "screen" and not msg.notification and not any(msg in s["messages"] for s in screens):
            screens.append({"label": _message_label(msg), "messages": [msg], "position": msg.position})
    screens.sort(key=lambda s: s["position"])
    used: "dict[str, int]" = {}
    for s in screens:
        base = s["label"]
        used[base] = used.get(base, 0) + 1
        if used[base] > 1:
            s["label"] = f"{base} {used[base]}"
    screens = screens[:MAX_SCREENS]
    for s in screens:
        for msg in s["messages"]:
            if msg.role == "screen" and msg.screen is None:
                msg.screen = s["label"]

    def ordered(role: str, configure: Optional[bool] = None) -> "list[_Message]":
        return sorted((x for x in kept if x.role == role and (configure is None or _configures(x) == configure)),
                      key=lambda x: x.position)

    configure = sorted(ordered("state", True), key=lambda x: (_configure_rank(x), x.position))
    order = (configure + ordered("state", False) + ordered("screen") + ordered("close"))[:MAX_EVENTS]
    events_out, index_of = [], {}
    for msg in order:
        rec = msg.first
        if len(msg.text.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            continue
        index_of[id(msg)] = len(events_out)
        events_out.append({"key": msg.key, "value": msg.value, "payload": msg.payload,
                           "opens": _opens(str(msg.value or ""), msg.payload), "role": msg.role,
                           "screen": msg.screen, "file": rec.file, "line": rec.line, "sample": list(rec.sampled)})
    screens_out = []
    for s in screens:
        indexes = [index_of[id(x)] for x in s["messages"] if id(x) in index_of]
        if any(events_out[i]["role"] == "screen" for i in indexes):
            screens_out.append({"label": s["label"], "events": indexes})

    callbacks_out, names = [], set()
    for c in sorted(program.callbacks, key=lambda c: (c["file"], c["line"])):
        name = c["name"]
        if not isinstance(name, str) or not name or name in names or not c["sink"].answers:
            continue
        value = nui_lua.choose(c["sink"].answers)
        if value is None or isinstance(value, nui_lua.Unknown) or nui_lua.failure(value):
            continue                                  # the page gets {"ok":true}, as before
        response, sampled, _count = nui_lua.finalize(value, program.usage, name)
        if response is None or len(json.dumps(response).encode("utf-8")) > MAX_PAYLOAD_BYTES:
            continue
        names.add(name)
        callbacks_out.append({"name": name, "response": response, "sample": sampled, "file": c["file"],
                              "line": c["line"]})
        if len(callbacks_out) >= MAX_CALLBACKS:
            break
    return {"events": events_out, "screens": screens_out, "callbacks": callbacks_out}


def events(files: "list[dict]") -> "list[dict]":
    """The messages the client Lua sends, in the order Design mode plays them
    (ui_messages)."""
    return ui_messages(files)["events"]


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
