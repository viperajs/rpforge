"""Where a file's trailing INSTALLATION notes begin — the one rule the parser
of model answers (ai_generator._split_installation, _code_complete) and the
validator's leak check (script_validator) share.

The model is told to put its installation notes after the last file. A line
shaped like their heading ('INSTALLATION:', 'INSTALLATION NOTES',
'## Installation', '**INSTALLATION**') starts them only when it is the file's
own text, not its code: outside every comment and string of the file's
language, and not where the file's code goes on after it. Until 2026-12-09
any such line cut the file — also inside a `--[[ … ]]` header comment, which
moved the code after it into the notes, so a resource with one could never be
converted (audit 2026-12-09, M2).

Pure and linear: one scan of the file, and for Lua at most one parse of the
text after the marker.
"""
from __future__ import annotations

import re
from typing import Optional

import lua_ast

# The heading's shapes. The plain one is the whole line — 'INSTALLATION', up
# to three more words ('NOTES', 'AND SETUP'), and ':' or a dash with anything
# after — so `INSTALLATION = {}` or `INSTALLATION:run()` is code, and a
# Markdown heading needs its space, so a CSS `#installation-steps {` is code.
MARKER_RE = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]+[Ii](?:NSTALLATION|nstallation)\b"
    r"|\*\*[ \t]*[Ii](?:NSTALLATION|nstallation)\b"
    r"|INSTALLATION(?:[ \t]+[A-Za-z&/]+){0,3}[ \t]*(?:(?::(?![A-Za-z_])|[-–—])[^\n]*)?$)",
    re.MULTILINE,
)

# Prose files: the heading is their own (a README's '## Installation').
_PROSE = {"md", "markdown", "txt"}
_LUA_OPEN = {"function", "if", "do", "repeat"}
_LUA_CLOSE = {"end", "until"}
_HTML_RAW = ("script", "style", "pre", "textarea", "template")
_HTML_RAW_RE = re.compile(r"<(/?)(" + "|".join(_HTML_RAW) + r")\b[^<>]*>", re.IGNORECASE)
_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMBER_RE = re.compile(r"[0-9A-Za-z_.]+")


def _ext(name: str) -> str:
    base = (name or "").rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[-1].lower() if "." in base else ""


def installation_start(content: str, name: str = "output.lua") -> Optional[int]:
    """Offset of the line where `content`'s installation notes start, or None.
    `name` decides the language (its extension; Lua when it has none)."""
    if not content or not MARKER_RE.search(content):
        return None
    ext = _ext(name) or "lua"
    if ext in _PROSE:
        return None
    candidates = [m.start() for m in MARKER_RE.finditer(content)]
    if ext == "lua":
        free = _lua_free_lines(content)
    elif ext in ("js", "mjs", "cjs", "ts", "jsx", "tsx"):
        free = _c_free_lines(content, line_comments=("//",), template=True)
    elif ext in ("css", "scss", "less", "json"):
        free = _c_free_lines(content, line_comments=())
    elif ext == "sql":
        free = _c_free_lines(content, line_comments=("--", "#"))
    elif ext in ("html", "htm"):
        free = _html_free_lines(content)
    else:
        return candidates[0]
    for at in candidates:
        if at in free:
            return None if _code_follows(content, at, ext) else at
    return None


def _code_follows(content: str, at: int, ext: str) -> bool:
    """The file's code goes on after the marker line at `at`."""
    end = content.find("\n", at)
    after = "" if end < 0 else content[end + 1:]
    if ext == "lua":
        try:
            return bool(lua_ast.parse(after).body)
        except (lua_ast.LuaSyntaxError, RecursionError):
            return False                  # prose (with or without a snippet): the notes
    if ext in ("html", "htm"):
        before = content[:at].lower()
        rest = after.lower()
        return any(f"<{tag}" in before and f"</{tag}" in rest for tag in ("html", "body"))
    return False


def _quoted(text: str, i: int, quote: str) -> int:
    """End of the quoted string opening at text[i]: past its closing quote,
    or at the end of the line when it has none (tolerant: prose has '-s)."""
    j = i + 1
    n = len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == quote:
            return j + 1
        if c == "\n":
            return j
        j += 1
    return n


def _lua_free_lines(text: str) -> set:
    """Line starts outside every comment and string, at block and bracket depth 0."""
    free = {0}
    depth = 0
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\n":
            if depth == 0:
                free.add(i + 1)
            i += 1
        elif c == "-" and text.startswith("--", i):
            level = lua_ast._long_bracket_level(text, i + 2) if text.startswith("[", i + 2) else -1
            if level >= 0:
                close = text.find("]" + "=" * level + "]", i + 4 + level)
                end = n if close < 0 else close + level + 2
                i = end                              # its lines are the comment's
            else:
                nl = text.find("\n", i)
                i = n if nl < 0 else nl
        elif c == "[" and lua_ast._long_bracket_level(text, i) >= 0:
            level = lua_ast._long_bracket_level(text, i)
            close = text.find("]" + "=" * level + "]", i + 2 + level)
            i = n if close < 0 else close + level + 2
        elif c in "\"'`":
            i = _quoted(text, i, c)
        elif c in "({[":
            depth += 1
            i += 1
        elif c in ")}]":
            depth = max(0, depth - 1)
            i += 1
        elif c.isalpha() or c == "_":
            m = _WORD_RE.match(text, i)
            word = m.group(0)                        # a keyword is never a field name in Lua
            if word in _LUA_OPEN:
                depth += 1
            elif word in _LUA_CLOSE:
                depth = max(0, depth - 1)
            i = m.end()
        elif c.isdigit():
            i = _NUMBER_RE.match(text, i).end()
        else:
            i += 1
    return free


def _c_free_lines(text: str, line_comments: "tuple[str, ...]", template: bool = False) -> set:
    """Line starts outside every comment, string and template literal (JS,
    CSS, JSON, SQL). No bracket depth: a JS regular expression can hold one
    brace alone, and a wrong depth would keep real notes in the file."""
    free = {0}
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\n":
            free.add(i + 1)
            i += 1
        elif text.startswith("/*", i):
            close = text.find("*/", i + 2)
            i = n if close < 0 else close + 2
        elif any(text.startswith(lc, i) for lc in line_comments):
            nl = text.find("\n", i)
            i = n if nl < 0 else nl
        elif template and c == "`":
            j = i + 1
            while j < n and text[j] != "`":
                j += 2 if text[j] == "\\" else 1
            i = min(n, j + 1)
        elif c in "\"'":
            i = _quoted(text, i, c)
        else:
            i += 1
    return free


def _html_free_lines(text: str) -> set:
    """Line starts outside comments and outside script, style, pre, textarea
    and template elements."""
    free = {0}
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\n":
            free.add(i + 1)
            i += 1
        elif text.startswith("<!--", i):
            close = text.find("-->", i + 4)
            i = n if close < 0 else close + 3
        elif c == "<":
            m = _HTML_RAW_RE.match(text, i)
            if m and not m.group(1):
                close = re.compile(rf"</{m.group(2)}\s*>", re.IGNORECASE).search(text, m.end())
                i = n if close is None else close.end()
            else:
                i += 1
        else:
            i += 1
    return free
