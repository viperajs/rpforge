"""Shared by the Handling Tuner's suites (test_handling_meta, test_handling_tune,
test_handling_api) — a helper, not a suite: the fixtures, small files made on
the spot, and an oracle for "only these values changed" that reads the two
files as bytes and knows nothing of handling_meta.
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

import handling_meta as hm  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "handling"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def wrap(*items: str, head: str = '<?xml version="1.0" encoding="UTF-8"?>\n') -> bytes:
    return (head + "<CHandlingDataMgr>\n<HandlingData>\n" + "\n".join(items)
            + "\n</HandlingData>\n</CHandlingDataMgr>\n").encode("utf-8")


def car(name: str = "CAR", body: str = "", sub: str = "") -> str:
    """A small item: a name, three values, whatever `body` adds."""
    name_line = f"<handlingName>{name}</handlingName>\n" if name is not None else ""
    return (f'<Item type="CHandlingData">\n{name_line}<fMass value="1500.0" />\n'
            f'<fTractionCurveMax value="2.3" />\n<fTractionCurveMin value="2.1" />\n{body}'
            f"<SubHandlingData>{sub}</SubHandlingData>\n</Item>")


def line_of(data: bytes, needle: str, nth: int = 1) -> int:
    """The 1-based line of the nth place `needle` stands in the file."""
    pos = -1
    for _ in range(nth):
        pos = data.find(needle.encode(), pos + 1)
        assert pos >= 0, needle
    return data.count(b"\n", 0, pos) + 1


# ── an oracle that knows nothing of handling_meta ────────────────────────────

_ATTR_RE = re.compile(rb"""([A-Za-z_][\w.-]*)(\s*=\s*)("[^"]*"|'[^']*')""")


def _hollow(line: bytes) -> bytes:
    """A line with every quoted attribute value emptied, the quotes kept."""
    return _ATTR_RE.sub(lambda m: m.group(1) + m.group(2) + m.group(3)[:1] + m.group(3)[-1:], line)


def changed_values(before: bytes, after: bytes) -> dict:
    """{(line, attribute): (old, new)} for every quoted attribute value that
    differs between two files, compared line by line as bytes. Fails when
    anything else differs: a line count, a quote style, a space, a comment."""
    b_lines, a_lines = before.split(b"\n"), after.split(b"\n")
    assert len(b_lines) == len(a_lines), "the number of lines changed"
    out = {}
    for n, (b, a) in enumerate(zip(b_lines, a_lines), 1):
        if b == a:
            continue
        assert _hollow(b) == _hollow(a), f"line {n} changed outside a quoted value:\n{b!r}\n{a!r}"
        for mb, ma in zip(_ATTR_RE.finditer(b), _ATTR_RE.finditer(a)):
            if mb.group(3) != ma.group(3):
                out[(n, mb.group(1).decode())] = (mb.group(3)[1:-1].decode(), ma.group(3)[1:-1].decode())
    return out


def _in_comment(data: bytes, pos: int) -> bool:
    opened = data.rfind(b"<!--", 0, pos)
    return opened >= 0 and data.find(b"-->", opened) > pos


def value_line(data: bytes, handling_name: str, tag: str, attr: str = "value") -> int:
    """The line a field's attribute is on, found by searching the bytes: the
    first <tag after the item's handlingName that is not inside a comment."""
    pos = data.find(f"<handlingName>{handling_name}</handlingName>".encode())
    assert pos >= 0, handling_name
    while True:
        pos = data.find(f"<{tag}".encode(), pos + 1)
        assert pos >= 0, tag
        if not _in_comment(data, pos) and data[pos + len(tag) + 1:pos + len(tag) + 2] in b" \t\r\n/>":
            break
    at = re.compile(rb"\b" + attr.encode() + rb"\s*=").search(data, pos)
    return data.count(b"\n", 0, at.start()) + 1


def expected_changes(data: bytes, handling_name: str, pairs: dict) -> dict:
    """{field key: (old, new)} as changed_values would report it for that item."""
    out = {}
    for key, change in pairs.items():
        f = hm.FIELD_BY_KEY[key]
        out[(value_line(data, handling_name, f.tag, f.attr), f.attr)] = change
    return out
