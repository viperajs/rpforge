"""Typographic punctuation in generated Lua, put right before it is checked (2026-12-06).

A model writes prose and code in one answer, and the prose habit leaks into
the code: an em dash where a comment's `--` belongs, curly quotes around a
string. Lua knows neither. Generation #266 failed with "output.lua line 7:
Lua 5.4 compile error: unexpected symbol near '—'" and its correction retry
wrote the em dash again; a curly quote next to a straight one leaves a string
open to the end of the file, which reads as "ends mid-construct (unterminated
string)". So these characters are put right deterministically, before the
validator, the compiler and the verification stages ever see the files.

Only characters in code are touched — never inside a string literal, a long
string, a comment or a CfxLua backtick hash — and no ASCII character is ever
changed, so CfxLua's `+=`, `?.`, backtick hashes, `//` and `/* */` comments,
`local a, b in t` and `each` stay exactly as written:

  — –        the `--` of a comment where they start one — first on their line,
             or followed by words — else a minus `-`. A run of dashes that
             holds at least one of them (`—-`, `——`) is a comment's `--`.
  “ ” ‘ ’    the delimiters of the string they open: up to its closer on the
             same line, with straight quotes; the text between is left as it
             is (an apostrophe in "don’t" stays). A straight-quoted string that
             runs to the end of its line — Lua refuses it — is closed at its
             last curly quote of the same kind.

Everything else (another non-ASCII character in code, a curly quote with no
closer on its line) is left for the compiler and the correction retry. One
pass, linear in the text; nothing here reads or writes anything but strings.
"""
from __future__ import annotations

import difflib

DASHES = "—–"          # — em dash, – en dash
DOUBLE_CURLY = "“”"    # “ ”
SINGLE_CURLY = "‘’"    # ‘ ’
_CURLY = {'"': DOUBLE_CURLY, "'": SINGLE_CURLY}
_ALL = DASHES + DOUBLE_CURLY + SINGLE_CURLY

# Lua's keywords: a word that ends an operand is a name, a number or one of
# true/false/nil — after any other keyword a `//` is a comment (lua_ast.tokenize).
_KEYWORDS = frozenset({
    "and", "break", "do", "else", "elseif", "end", "false", "for", "function", "goto", "if", "in",
    "local", "nil", "not", "or", "repeat", "return", "then", "true", "until", "while",
})
_VALUE_KEYWORDS = frozenset({"true", "false", "nil"})
# How far after a single dash the words that make it a comment are looked for.
_PROSE_WINDOW = 200


def _is_word(c: str) -> bool:
    return c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9")


def _long_bracket(text: str, i: int) -> int:
    """The level of a long bracket opening at `i` (`[[` is 0, `[==[` is 2), or -1."""
    j = i + 1
    while j < len(text) and text[j] == "=":
        j += 1
    return j - i - 1 if j < len(text) and text[j] == "[" else -1


def _long_end(text: str, i: int, level: int) -> int:
    """Where a long string or comment whose bracket opens at `i` ends (past its `]=*]`)."""
    close = "]" + "=" * level + "]"
    end = text.find(close, i + level + 2)
    return len(text) if end == -1 else end + len(close)


def _line_end(text: str, i: int) -> int:
    end = text.find("\n", i)
    return len(text) if end == -1 else end


def _comment_body_end(text: str, i: int) -> int:
    """Where a `--` comment whose body starts at `i` ends: a long comment when
    a long bracket opens right there, else the end of the line."""
    if i < len(text) and text[i] == "[":
        level = _long_bracket(text, i)
        if level >= 0:
            return _long_end(text, i, level)
    return _line_end(text, i)


def _short_end(text: str, i: int, quote: str) -> "tuple[int, bool]":
    """(where a short string opened by `quote` at `i` ends, whether it is closed
    on its line). An escape skips the next character; `\\z` skips the
    whitespace after it, newlines included, as Lua does."""
    j, n = i + 1, len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            if j + 1 < n and text[j + 1] == "z":
                j += 2
                while j < n and text[j] in " \t\r\n\f\v":
                    j += 1
                continue
            j += 2
            continue
        if c == quote:
            return j + 1, True
        if c == "\n":
            return j, False
        j += 1
    return n, False


def _right_closer(text: str, i: int, quote: str, end: int) -> int:
    """Where the string a curly quote opens at `i` closes before `end` (its
    line's end): the first straight `quote` or right-hand curly quote (” ’) —
    for single quotes one not followed by a letter, since the apostrophe of
    "don’t" closes nothing. -1 when there is none."""
    right = _CURLY[quote][1]
    j = i + 1
    while j < end:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == quote or (c == right and (quote == '"' or not text[j + 1:j + 2].isalpha())):
            return j
        j += 1
    return -1


def _last_closing_curly(body: str, quote: str) -> int:
    """The last curly quote of `quote`'s kind in an unclosed string's `body`
    that can close it (for single quotes, one not followed by a letter), or -1."""
    for j in range(len(body) - 1, -1, -1):
        if body[j] in _CURLY[quote] and (quote == '"' or not body[j + 1:j + 2].isalpha()):
            return j
    return -1


def _prose_follows(text: str, i: int) -> bool:
    """Whether words follow `i` on its line — at least two of letters, as a
    comment's text has: "— the price in dollars" yes, "— discount" no."""
    end = text.find("\n", i, i + _PROSE_WINDOW)
    end = min(len(text), i + _PROSE_WINDOW) if end == -1 else end
    words = 0
    j = i
    while j < end:
        while j < end and text[j] in " \t,;:":
            j += 1
        start = j
        while j < end and (text[j].isalpha() or text[j] in "'’-"):
            j += 1
        if j == start:
            return False
        words += 1
        if words >= 2:
            return True
        if j < end and text[j] not in " \t,;:":
            return False
    return False


def straighten(source: str) -> "tuple[str, int]":
    """(`source` with the typographic punctuation in its code put right, how
    many places changed). The same string back when there is nothing to do."""
    if not source or not any(c in source for c in _ALL):
        return source, 0
    out: "list[str]" = []
    changes = 0
    i, n = 0, len(source)
    # Per line: whether code came before (a dash first on its line opens a
    # comment), and the last code token, for `//`: "operand" when it can end a
    # left operand (a name, a number, a string, `)`, `]`, `}`), else "other".
    code_seen = False
    prev: "str | None" = None
    eol = -1  # the end of the line being read, found once per line
    # Per quote kind, the end of a line already searched in vain from an
    # earlier point: a later curly quote on it finds nothing either, so a line
    # of lone quotes is read once, not once per quote.
    no_right: "dict[str, int]" = {}
    no_left: "dict[str, int]" = {}

    def line_end(at: int) -> int:
        nonlocal eol
        if at > eol:
            eol = _line_end(source, at)
        return eol

    def new_line() -> None:
        nonlocal code_seen, prev
        code_seen, prev = False, None

    def emit_verbatim(start: int, end: int) -> None:
        out.append(source[start:end])
        if source.find("\n", start, end) != -1:
            new_line()

    while i < n:
        c = source[i]
        if c == "\n":
            out.append(c)
            i += 1
            new_line()
            continue
        if c in " \t\r\f\v":
            out.append(c)
            i += 1
            continue
        # Comments, copied as they are.
        if c == "-" and source.startswith("--", i):
            end = _comment_body_end(source, i + 2)
            emit_verbatim(i, end)
            i = end
            continue
        if c == "/" and source.startswith("/*", i):
            end = source.find("*/", i + 2)
            end = n if end == -1 else end + 2
            emit_verbatim(i, end)
            i = end
            continue
        if c == "/" and source.startswith("//", i) and prev != "operand":
            end = line_end(i)
            emit_verbatim(i, end)
            i = end
            continue
        # Long strings, copied as they are.
        if c == "[":
            level = _long_bracket(source, i)
            if level >= 0:
                end = _long_end(source, i, level)
                emit_verbatim(i, end)
                i = end
                code_seen, prev = True, "operand"
                continue
        # Short strings and hashes: copied as they are — unless a straight
        # quote runs to the end of its line and a curly one of its kind in
        # it was meant to close it.
        if c in "'\"`":
            end, closed = _short_end(source, i, c)
            code_seen = True
            if not closed and c in _CURLY:
                at = _last_closing_curly(source[i + 1:end], c)
                if at != -1:
                    out.append(source[i:i + 1 + at] + c)
                    changes += 1
                    i = i + 1 + at + 1
                    prev = "operand"
                    continue
            emit_verbatim(i, end)
            i = end
            prev = "operand"
            continue
        # A curly quote in code opens a string: up to its closer on the line,
        # a right-hand one first, else the next left-hand one (“x“).
        if c in DOUBLE_CURLY or c in SINGLE_CURLY:
            quote = '"' if c in DOUBLE_CURLY else "'"
            end = line_end(i)
            close = -1
            if no_right.get(quote) != end:
                close = _right_closer(source, i, quote, end)
                if close == -1:
                    no_right[quote] = end
            if close == -1 and no_left.get(quote) != end:
                close = source.find(_CURLY[quote][0], i + 1, end)
                if close == -1:
                    no_left[quote] = end
            code_seen = True
            if close != -1:
                out.append(quote + source[i + 1:close] + quote)
                changes += 1
                i = close + 1
                prev = "operand"
                continue
            out.append(c)
            i += 1
            prev = "other"
            continue
        # Dashes: a comment's opener or a minus.
        if c in DASHES or (c == "-" and i + 1 < n and source[i + 1] in DASHES):
            j = i
            while j < n and (source[j] == "-" or source[j] in DASHES):
                j += 1
            run = j - i
            if run >= 2:
                opener = "-" * run
                body = j if run == 2 else None
            elif not code_seen or _prose_follows(source, j):
                opener, body = "--", j
            else:
                out.append("-")
                changes += 1
                i = j
                code_seen, prev = True, "other"
                continue
            changes += 1
            end = _comment_body_end(source, body) if body is not None else line_end(j)
            out.append(opener)
            emit_verbatim(j, end)
            i = end
            continue
        code_seen = True
        # Names, keywords and numbers.
        if _is_word(c):
            j = i
            while j < n and _is_word(source[j]):
                j += 1
            word = source[i:j]
            out.append(word)
            i = j
            prev = "other" if word in _KEYWORDS and word not in _VALUE_KEYWORDS else "operand"
            continue
        out.append(c)
        i += 1
        prev = "operand" if c in ")]}" else "other"
    return "".join(out), changes


def straighten_files(files: "list[dict]") -> "tuple[list[dict], dict[str, int]]":
    """Every `.lua` file of a resource straightened (straighten): (the files —
    new dicts where one changed, the input list left as it is — and {name:
    changes} for each file that changed)."""
    out: "list[dict]" = []
    changed: "dict[str, int]" = {}
    for f in files or []:
        name = f.get("name") or ""
        if name.lower().endswith(".lua") and isinstance(f.get("content"), str):
            text, count = straighten(f["content"])
            if count:
                changed[name] = count
                out.append({**f, "content": text})
                continue
        out.append(f)
    return out, changed


def straighten_written(before: str, after: str) -> "tuple[str, int]":
    """`after` (a file an edit changed) straightened on the lines the edit
    wrote only: (the text, how many lines changed). A line `before` already had
    stays as it is — Fix my script puts right its own lines, never the user's.
    The whole file is read, so a string or comment the edit opened or closed is
    seen in its context; the pass never adds or removes a line, so its lines
    pair one to one with `after`'s."""
    fixed, changes = straighten(after)
    if not changes:
        return after, 0
    old = before.splitlines(keepends=True)
    new = after.splitlines(keepends=True)
    straight = fixed.splitlines(keepends=True)
    if len(straight) != len(new):  # never: the pass keeps every newline
        return after, 0
    keep = [False] * len(new)
    for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            keep[j1:j2] = [True] * (j2 - j1)
    out = [line if keep[k] else straight[k] for k, line in enumerate(new)]
    return "".join(out), sum(1 for k in range(len(new)) if out[k] != new[k])
