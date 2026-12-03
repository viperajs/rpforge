"""Fix my script — what a fix request sends to the model, and what it refuses.

The browser reads the user's resource zip (frontend-react/src/lib/fix.ts
applies these same rules for instant feedback, and keeps the zip to rebuild it
afterwards); this module is the server's own check of the files it receives,
so a hand-made request gets no further than the page would.

Only source code goes to the model — .lua/.js/.html/.css/.json, so
fxmanifest.lua too. Everything else (stream/ assets, images, sounds, SQL,
node_modules, minified bundles) stays in the user's zip, untouched, and only
its name is sent. A resource with Cfx Asset Escrow files is refused outright:
nothing here ever tries to decode one.

Pure functions, no I/O — unit-testable like script_validator.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Optional

import ui_kit
from model_tiers import FIX_EXCERPTS_MAX_BYTES, FIX_HEADERS_MAX_BYTES, FIX_MAX_CODE_BYTES
from zip_extract import _is_safe_member_name, resource_root_prefix

ESCROW_MESSAGE = "This resource is encrypted (Asset Escrow). Only its author can edit it."

CODE_EXTENSIONS = frozenset({"lua", "js", "html", "htm", "css", "json"})
# Folders whose files are never the user's code: build tooling, VCS and OS
# junk, and the game assets FXServer streams.
IGNORED_DIRS = frozenset({"node_modules", ".git", "__macosx", "stream"})
# A .js/.css/.json with a line this long is a minified bundle or data dump: the
# model can't usefully edit it, and it would eat the size cap.
MINIFIED_LINE_CHARS = 3000
_MINIFIABLE = ("js", "css", "json")
MAX_CODE_BYTES = FIX_MAX_CODE_BYTES
MAX_CODE_FILES = 300
MAX_OTHER_FILES = 5000
MAX_PATH_CHARS = 300
ENCODINGS = ("utf-8", "windows-1252")
MAX_ERROR_LOCATIONS = 6
_EXCERPT_RADIUS = 4
_EXCERPT_LINE_CHARS = 200
# Bytes each file adds to the request besides its name: '=== ', ' ===\n' and
# the blank line before the next header (ai_generator.build_fix_message).
HEADER_OVERHEAD_BYTES = 12


class FixInputError(ValueError):
    """A fix request refused before any credit is held. The message is
    user-facing; `status` is the HTTP status, `code` the error key."""

    def __init__(self, message: str, status: int = 400, code: str = "fix_input"):
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass
class PreparedFix:
    files: "list[dict]"                     # [{name, content, encoding}] — what the model sees
    other_files: "list[str]" = field(default_factory=list)   # names only, kept as they are
    code_bytes: int = 0                     # UTF-8 bytes of every file's content (the price input)
    root_prefix: str = ""                   # the wrapper folder stripped from every name


def _ext(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[-1].lower() if "." in base else ""


def _in_ignored_dir(name: str) -> bool:
    return any(seg.lower() in IGNORED_DIRS for seg in name.split("/")[:-1])


def is_minified(name: str, content: Optional[str]) -> bool:
    lower = name.lower()
    if lower.endswith((".min.js", ".min.css")):
        return True
    if _ext(name) in _MINIFIABLE and content:
        return any(len(line) > MINIFIED_LINE_CHARS for line in content.split("\n"))
    return False


def is_ui_kit(name: str, content: Optional[str]) -> bool:
    """RP Forge's own stylesheet in a resource it built (ui_kit): the same
    file in every such resource, 60 KB of it, and never where a bug is — sent,
    it alone would fill the first price bracket."""
    return ui_kit.is_kit({"name": name, "content": content})


def classify(name: str, content: Optional[str] = None) -> str:
    """'code' (sent to the model) or 'other' (kept in the zip, not sent)."""
    if _in_ignored_dir(name) or _ext(name) not in CODE_EXTENSIONS or is_minified(name, content) \
            or is_ui_kit(name, content):
        return "other"
    return "code"


def is_escrow_name(name: str) -> bool:
    return name.rsplit("/", 1)[-1].lower().endswith(".fxap")


def looks_utf16(content: str) -> bool:
    """Text saved as UTF-16. The page decodes bytes as UTF-8 or windows-1252,
    so its BOM arrives as 'ÿþ'/'þÿ', and Latin text has a NUL in every other
    place — where an escrow file's NULs fall anywhere, about one byte in 256."""
    if content[:2] in ("\u00ff\u00fe", "\u00fe\u00ff"):
        return True
    sample = content[:2000]
    nuls = [i for i, ch in enumerate(sample) if ch == "\x00"]
    if len(nuls) < max(2, len(sample) // 4):
        return False
    odd = sum(i % 2 for i in nuls)
    return odd >= 0.9 * len(nuls) or odd <= 0.1 * len(nuls)


def utf16_message(name: str) -> str:
    return (f"{name} is saved as UTF-16 text. Save it as UTF-8 (in VS Code: the encoding in the status bar → "
            "Save with Encoding → UTF-8) and try again.")


def _content_problem(name: str, content: str) -> "Optional[FixInputError]":
    """Asset Escrow output (an 'FXAP' header, or binary bytes), compiled Lua,
    or a file saved as UTF-16 (whose NULs would otherwise read as escrow)."""
    head = content[1:5] if content.startswith("\ufeff") else content[:4]
    if head == "\x1bLua":
        return FixInputError(f"{name} is compiled Lua bytecode, not source code. Only its source can be fixed.",
                             code="bytecode")
    if head == "FXAP":
        return FixInputError(ESCROW_MESSAGE, code="escrow")
    if looks_utf16(content):
        return FixInputError(utf16_message(name), code="utf16")
    if "\x00" in content:
        return FixInputError(ESCROW_MESSAGE, code="escrow")
    return None


def _kb(n: int) -> str:
    # Rounded up: a size over a cap must never read as the cap ("has 250 KB of
    # code. Fix takes up to 250 KB" for 250 001 B). lib/fix.ts sizeText agrees.
    return f"{(n + 999) // 1000} KB" if n >= 1000 else f"{n} B"


def prepare_fix_files(files: "list[dict]", other_files: "Iterable[str]" = ()) -> PreparedFix:
    """Check and normalise the files of a fix request. Raises FixInputError
    (message safe to show) for anything the page should already have refused."""
    if not files:
        raise FixInputError("Attach the resource (a .zip) or paste its files first.", code="no_files")
    if len(files) > MAX_CODE_FILES:
        raise FixInputError(f"That's more than {MAX_CODE_FILES} code files. Fix takes one resource at a time.",
                            status=413, code="too_many_files")
    others_in = [str(o or "") for o in other_files]
    if len(others_in) > MAX_OTHER_FILES:
        raise FixInputError(f"The resource has more than {MAX_OTHER_FILES} files. Fix takes one resource at a time.",
                            status=413, code="too_many_files")

    names = []
    for item in files:
        name = str(item.get("name") or "").strip()
        if not name or len(name) > MAX_PATH_CHARS or not _is_safe_member_name(name) \
                or any(seg in ("", ".", "..") for seg in name.split("/")):
            raise FixInputError(f"'{name[:80]}' isn't a valid file path inside a resource.", code="bad_path")
        names.append(name)
    others = [o for o in (x.strip() for x in others_in)
              if o and len(o) <= MAX_PATH_CHARS and _is_safe_member_name(o)]
    # Escrow first: one .fxap anywhere means the whole resource is encrypted.
    if any(is_escrow_name(n) for n in names + others):
        raise FixInputError(ESCROW_MESSAGE, code="escrow")

    prefix = resource_root_prefix(names + others)
    strip = (lambda n: n[len(prefix):]) if prefix else (lambda n: n)

    out, seen, total, sizes, kit_names = [], set(), 0, [], []
    for item, name in zip(files, names):
        name = strip(name)
        content = item.get("content")
        content = content if isinstance(content, str) else ""
        encoding = item.get("encoding") or "utf-8"
        if encoding not in ENCODINGS:
            raise FixInputError(f"{name}: unknown text encoding '{str(encoding)[:20]}'.", code="bad_encoding")
        if name.lower() in seen:
            raise FixInputError(f"{name} is in the resource twice.", code="duplicate")
        seen.add(name.lower())
        problem = _content_problem(name, content)
        if problem:
            raise problem
        if is_ui_kit(name, content):     # a page from before lib/fix.ts kept it back: not an error
            kit_names.append(name)
            continue
        if classify(name, content) != "code":
            raise FixInputError(f"{name} can't be sent to Fix — only .lua, .js, .html, .css and .json source "
                                f"files are (not minified bundles, node_modules or stream/).", code="not_code")
        size = len(content.encode("utf-8"))
        total += size
        sizes.append((size, name))
        out.append({"name": name, "content": content, "encoding": encoding})

    headers = sum(len(x["name"].encode("utf-8")) + HEADER_OVERHEAD_BYTES for x in out)
    if headers > FIX_HEADERS_MAX_BYTES:
        raise FixInputError(f"The file paths alone add up to {_kb(headers)} — Fix takes up to "
                            f"{_kb(FIX_HEADERS_MAX_BYTES)} of them. Send fewer files.", status=413,
                            code="too_many_files")
    if total > MAX_CODE_BYTES:
        biggest = ", ".join(f"{n} ({_kb(s)})" for s, n in sorted(sizes, reverse=True)[:3])
        raise FixInputError(
            f"This resource has {_kb(total)} of code. Fix takes up to {_kb(MAX_CODE_BYTES)} — leave out files "
            f"that have nothing to do with the error and try again. Biggest: {biggest}.",
            status=413, code="too_large")
    out.sort(key=lambda x: (x["name"].lower() != "fxmanifest.lua", x["name"].lower()))
    if not out:
        raise FixInputError("Attach the resource (a .zip) or paste its files first.", code="no_files")
    return PreparedFix(files=out, other_files=[strip(o) for o in others] + kit_names, code_bytes=total,
                       root_prefix=prefix)


# ─── Framework ────────────────────────────────────────────────────────────────

# Most specific first: a Qbox resource often keeps a qb-core line for the
# bridge, and ESX/Qbox never name each other.
_MANIFEST_SIGNALS = (
    ("Qbox", re.compile(r"""['"]qbx_core['"]|@qbx_core/""")),
    ("ESX", re.compile(r"""['"]es_extended['"]|@es_extended/""")),
    ("QBCore", re.compile(r"""['"]qb-core['"]|@qb-core/""")),
)
_CODE_SIGNALS = (
    ("Qbox", re.compile(r"""\bexports\.qbx_core\b|\bexports\[\s*['"]qbx_core['"]\s*\]|\bQBX\.PlayerData\b""")),
    ("ESX", re.compile(r"""\bexports\[\s*['"]es_extended['"]\s*\]|esx:getSharedObject|\bESX\.(?:GetPlayerFromId|"""
                       r"""GetPlayerData|RegisterServerCallback|TriggerServerCallback|ShowNotification|"""
                       r"""RegisterUsableItem|GetExtendedPlayers)\b|\bxPlayer\.(?:addAccountMoney|removeAccountMoney|"""
                       r"""getAccount|addInventoryItem|removeInventoryItem|job)\b""")),
    ("QBCore", re.compile(r"""\bexports\[\s*['"]qb-core['"]\s*\]|\bQBCore\.(?:Functions|Shared|Commands|Player)\b|"""
                          r"""\bQBCore:(?:Client|Server):""")),
)
_MANIFESTS = ("fxmanifest.lua", "__resource.lua")


def detect_framework(files: "list[dict]") -> "tuple[str, str]":
    """(framework, why) — the framework the resource runs on, from its manifest
    when it names one, else from the code (most uses wins), else Standalone."""
    manifest = next((x for x in files if (x.get("name") or "").lower() in _MANIFESTS), None)
    if manifest is not None:
        text = manifest.get("content") or ""
        for fw, pattern in _MANIFEST_SIGNALS:
            m = pattern.search(text)
            if m:
                return fw, f"{manifest['name']} names {m.group(0).strip(chr(39) + chr(34))}"
    best = None
    for fw, pattern in _CODE_SIGNALS:
        hits = [(x["name"], m) for x in files if _ext(x.get("name") or "") == "lua"
                for m in pattern.finditer(x.get("content") or "")]
        if hits and (best is None or len(hits) > len(best[1])):
            best = (fw, hits)
    if best:
        name, m = best[1][0]
        return best[0], f"{name} uses {m.group(0)}"
    return "Standalone", "no framework found in fxmanifest.lua or the code"


# ─── Where the console error points ───────────────────────────────────────────

# '@qb-shop/client/main.lua:42', 'nui://qb-shop/html/script.js:12', 'client/main.lua:7'
# The path is bounded: unbounded, a long run of path characters with no file
# in it was re-read from every one of its characters (an 8000-character error
# of them took 0.8 s on the event loop).
_LOCATION_RE = re.compile(r"([A-Za-z0-9_\-./\[\]@]{1,260}\.(?:lua|js|html?))\s*:\s*(\d+)", re.IGNORECASE)
_AT_LINE_RE = re.compile(r"\bat line (\d+)", re.IGNORECASE)


def _match_file(path: str, names: "list[str]") -> Optional[str]:
    path = path.lstrip("@/").lower()
    best = None
    for name in names:
        low = name.lower()
        if (path == low or path.endswith("/" + low)) and (best is None or len(name) > len(best)):
            best = name
    return best


def error_locations(error_text: str, names: "list[str]") -> "list[tuple[str, int]]":
    """(file, line) pairs the console error points at, in the order they
    appear, de-duplicated, only for files of this resource, at most
    MAX_ERROR_LOCATIONS. "(to close 'function' at line 10)" after a file:line
    belongs to that file."""
    out: "list[tuple[str, int]]" = []
    for line in (error_text or "").splitlines():
        last = None
        events = sorted([(m.start(), "file", m) for m in _LOCATION_RE.finditer(line)]
                        + [(m.start(), "at", m) for m in _AT_LINE_RE.finditer(line)], key=lambda e: e[0])
        for _, kind, m in events:
            if kind == "file":
                last = _match_file(m.group(1), names)
                found = (last, int(m.group(2))) if last else None
            else:
                found = (last, int(m.group(1))) if last else None
            if found and found not in out:
                out.append(found)
                if len(out) >= MAX_ERROR_LOCATIONS:
                    return out
    return out


def error_excerpts(files: "list[dict]", locations: "list[tuple[str, int]]") -> str:
    """The numbered lines around each location ('>' marks the line itself),
    for the model to start from — at most FIX_EXCERPTS_MAX_BYTES, the first
    locations first. '' when no location is inside its file."""
    by_name = {x["name"]: x.get("content") or "" for x in files}
    blocks, size = [], 0
    for name, target in locations:
        lines = by_name.get(name, "").split("\n")
        if not 1 <= target <= len(lines):
            continue
        lo, hi = max(1, target - _EXCERPT_RADIUS), min(len(lines), target + _EXCERPT_RADIUS)
        rows = [f"{'>' if n == target else ' '}{n:>5} | {lines[n - 1].rstrip()[:_EXCERPT_LINE_CHARS]}"
                for n in range(lo, hi + 1)]
        block = f"{name}, line {target}:\n" + "\n".join(rows)
        size += len(block.encode("utf-8")) + 2
        if size > FIX_EXCERPTS_MAX_BYTES:
            break
        blocks.append(block)
    return "\n\n".join(blocks)
