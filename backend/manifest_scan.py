"""Finding fxmanifest directives in linear time.

Every manifest reader used one regex of the shape

    ^\\s*(files|client_scripts|…)\\s*\\(?\\s*(\\{.*?\\}|'…')     MULTILINE | DOTALL

which is quadratic on text nobody writes by hand but anyone can upload: on a
file of blank lines `^\\s*` ran to the end from every line start, and on a file
of `files {` lines with no closing brace `.*?` did. 80 KB of the second held
the single worker for 15 seconds, and the free Script Checker takes such a file
without an account. `directives()` gives the same matches — a directive at the
start of a line (spaces and tabs before it), an optional `(`, then a `{ … }`
block up to the first `}` or one quoted string, the search going on after the
value — and looks for a closing brace that does not exist only once.

The head itself is `name\\s*(?:\\(\\s*)?` (2026-11-10): written as
`\\s*\\(?\\s*` a run of spaces after the name could be split between the two
halves in every way before the match was given up — 16,000 spaces took 1.2 s
and twice as many four times that. The readers of one-value directives
(fx_version, game, name, provide, dependency) use the same form.

Pure: no I/O.
"""
from __future__ import annotations

import re
from typing import Iterator, NamedTuple

_VALUE_QUOTED_RE = re.compile(r"['\"][^'\"]*['\"]")


class Directive(NamedTuple):
    name: str     # the directive as written: 'files', 'client_script', …
    value: str    # "{ … }" with its braces, or the quoted string with its quotes
    line: int     # 1-based line of the directive's name
    start: int    # offset of the name


def head_pattern(names: str) -> "re.Pattern[str]":
    """The compiled start of a directive. `names` is a regex alternation
    without a group: r"files?|ui_page"."""
    return re.compile(r"^[ \t]*(%s)\s*(?:\(\s*)?(?=[{'\"])" % names, re.MULTILINE)


def directives(head: "re.Pattern[str]", content: str) -> Iterator[Directive]:
    pos = 0
    line, counted = 1, 0          # lines counted up to offset `counted`
    brace_left = True             # False once a `{` found no `}` after it
    while True:
        m = head.search(content, pos)
        if m is None:
            return
        at = m.end()
        end = -1
        if content[at] == "{":
            if brace_left:
                close = content.find("}", at)
                if close < 0:
                    brace_left = False
                else:
                    end = close + 1
        else:
            quoted = _VALUE_QUOTED_RE.match(content, at)
            if quoted:
                end = quoted.end()
        if end < 0:
            pos = at
            continue
        start = m.start(1)
        line += content.count("\n", counted, start)
        counted = start
        yield Directive(m.group(1), content[at:end], line, start)
        pos = end
