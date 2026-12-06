"""Fix my script — reading the model's answer and applying it to the files.

The fixer answers (ai/prompts/scriptforge_fix.md):

    WHAT WAS WRONG
    - client.lua line 1: GetCoreObjet is not a qb-core export, so QBCore is nil.
    WHAT I CHANGED
    - client.lua: GetCoreObject.

    === client.lua ===
    <<<<<<< SEARCH
    local QBCore = exports['qb-core']:GetCoreObjet()
    =======
    local QBCore = exports['qb-core']:GetCoreObject()
    >>>>>>> REPLACE

A block with no SEARCH/REPLACE markers is a new file's full content — never
an existing file's (a whole-file rewrite would not keep its untouched lines,
and a garbled marker would turn an edit into one). Edits match whole lines —
exactly, then ignoring trailing whitespace, then ignoring indentation (the
replacement then takes the file's own indentation) — and must match exactly
one place; an empty REPLACE deletes the lines. Every line the fix doesn't touch
stays byte-for-byte, and each file keeps its own BOM and line endings — line by
line where they are mixed: the model sees LF text without a BOM, the file gets
its conventions back.

Pure functions, no I/O — unit-testable like script_validator.
"""
from __future__ import annotations

import difflib
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable, Optional

import lua_ascii
from fix_input import classify
from zip_extract import _is_safe_member_name

_HEADER_RE = re.compile(
    r"^(?:--|<!--|/\*|//)?[ \t]*===[ \t]*(?P<name>[^\s=](?:[^\n=]*[^\s=])?\.[A-Za-z0-9]{1,6})[ \t]*===[^\n]*$")
_SEARCH_RE = re.compile(r"^<{5,9}[ \t]*SEARCH[ \t]*$")
_DIVIDER_RE = re.compile(r"^={5,9}[ \t]*$")
_REPLACE_RE = re.compile(r"^>{5,9}[ \t]*REPLACE[ \t]*$")
_FENCE_RE = re.compile(r"^[ \t]*```[A-Za-z0-9_+-]*[ \t]*$")
# A line a SEARCH/REPLACE marker starts — also a garbled one ("<<<<<<< SEARCH
# (html/index.html)"): never part of a file's content.
_MARKER_LINE_RE = re.compile(r"^(?:<{5,9}|={5,9}|>{5,9})(?:[ \t]|$)", re.MULTILINE)
_HEADING_RE = re.compile(r"^[#*\s]*what\s+(was\s+wrong|i\s+changed)\b[\s:*#]*$", re.IGNORECASE)
_BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$")

MAX_DIFF_CHARS = 200_000


@dataclass
class Edit:
    search: str
    replace: str
    # The REPLACE part's lines as written: [] when it is empty — a deletion,
    # which "\n".join can't tell from one blank line.
    replace_lines: "Optional[list[str]]" = None


@dataclass
class FileBlock:
    name: str
    edits: "list[Edit]" = field(default_factory=list)
    content: Optional[str] = None           # the whole file, for a block without edits


@dataclass
class ParsedFix:
    wrong: "list[str]" = field(default_factory=list)
    changed: "list[str]" = field(default_factory=list)
    blocks: "list[FileBlock]" = field(default_factory=list)
    errors: "list[str]" = field(default_factory=list)


@dataclass
class AppliedFix:
    files: "list[dict]"                     # every file after the fix: originals in order, then new ones
    changed: "list[str]" = field(default_factory=list)
    added: "list[str]" = field(default_factory=list)
    errors: "list[str]" = field(default_factory=list)


# ─── Parsing ──────────────────────────────────────────────────────────────────

def _summary(lines: "list[str]") -> "tuple[list[str], list[str]]":
    sections = {"was wrong": [], "i changed": []}
    current = None
    for raw in lines:
        heading = _HEADING_RE.match(raw)
        if heading:
            current = sections["was wrong" if "wrong" in heading.group(1).lower() else "i changed"]
            continue
        if current is None or not raw.strip():
            continue
        bullet = _BULLET_RE.match(raw)
        if bullet:
            current.append(bullet.group(1).strip())
        elif current:
            current[-1] = f"{current[-1]} {raw.strip()}"
        else:
            current.append(raw.strip().lstrip("-*• ").strip())
    return sections["was wrong"], sections["i changed"]


def _whole_file(lines: "list[str]") -> str:
    body = [line for line in lines if not _FENCE_RE.match(line)]
    while body and not body[0].strip():
        body.pop(0)
    while body and not body[-1].strip():
        body.pop()
    return "\n".join(body)


def parse_fix_response(text: str) -> ParsedFix:
    """The summary lists and the file blocks of a fixer answer. Problems that
    make an answer unusable as written (an edit cut off before its REPLACE
    marker) are returned in `errors`, worded for the correction turn."""
    out = ParsedFix()
    summary: "list[str]" = []
    block: Optional[FileBlock] = None
    loose: "list[str]" = []
    state, search, replace = "summary", [], []

    def close_block():
        if block is None:
            return
        if not block.edits:
            block.content = _whole_file(loose)
        out.blocks.append(block)

    for line in (text or "").replace("\r\n", "\n").split("\n"):
        if state == "search":
            if _DIVIDER_RE.match(line):
                state = "replace"
            else:
                search.append(line)
            continue
        if state == "replace":
            if _REPLACE_RE.match(line):
                block.edits.append(Edit("\n".join(search), "\n".join(replace), list(replace)))
                state, search, replace = "file", [], []
            else:
                replace.append(line)
            continue
        header = _HEADER_RE.match(line)
        if header:
            close_block()
            block, loose, state = FileBlock(header.group("name").strip()), [], "file"
            continue
        if state == "summary":
            summary.append(line)
        elif _SEARCH_RE.match(line):
            state = "search"
        else:
            loose.append(line)
    if state in ("search", "replace"):
        out.errors.append(f"The edit for {block.name} stops before its >>>>>>> REPLACE line — the answer was "
                          "cut off. Give every edit in full.")
    else:
        close_block()
    out.wrong, out.changed = _summary(summary)
    return out


# ─── Applying ─────────────────────────────────────────────────────────────────

def split_conventions(text: str) -> "tuple[str, bool, bool]":
    """(LF text without a BOM, had a BOM, used CRLF line endings)."""
    bom = text.startswith("﻿")
    body = text[1:] if bom else text
    crlf = "\r\n" in body and body.count("\r\n") * 2 >= body.count("\n")
    return body.replace("\r\n", "\n"), bom, crlf


def restore_conventions(lf_text: str, bom: bool, crlf: bool) -> str:
    text = lf_text.replace("\n", "\r\n") if crlf else lf_text
    return ("﻿" + text) if bom else text


def restore_file(original: str, new_lf: str) -> str:
    """`new_lf` (the fixed file as LF text without a BOM) with `original`'s BOM
    and line endings. A file that mixes CRLF and LF keeps each untouched line's
    own ending; lines the fix wrote take the file's usual one."""
    lf, bom, crlf = split_conventions(original)
    body = original[1:] if bom else original
    lf_count = body.count("\n")
    crlf_count = body.count("\r\n")
    if not crlf_count or crlf_count == lf_count:          # one convention: nothing to keep line by line
        return restore_conventions(new_lf, bom, crlf)
    old_lines = body.split("\n")
    old_endings = ["\r\n" if line.endswith("\r") else "\n" for line in old_lines[:-1]]
    usual = "\r\n" if crlf else "\n"
    new_lines = new_lf.split("\n")
    endings = [usual] * (len(new_lines) - 1)
    matcher = difflib.SequenceMatcher(None, lf.split("\n"), new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                if i < len(old_endings) and j < len(endings):
                    endings[j] = old_endings[i]
    text = "".join(line + end for line, end in zip(new_lines, endings)) + new_lines[-1]
    return ("﻿" + text) if bom else text


def _indent(line: str) -> str:
    return line[:len(line) - len(line.lstrip(" \t"))]


def _reindent(replace: "list[str]", search: "list[str]", found: "list[str]") -> "list[str]":
    """Give the replacement the file's indentation where the SEARCH text's
    differed (tabs in the file, spaces in the answer, or the other way)."""
    mapping: "dict[str, str]" = {}
    for s, f in zip(search, found):
        if s.strip():
            mapping.setdefault(_indent(s), _indent(f))
    out = []
    for line in replace:
        ind = _indent(line)
        key = ind if ind in mapping else max((k for k in mapping if k and ind.startswith(k)), key=len, default=None)
        out.append(mapping[key] + line[len(key):] if key is not None else line)
    return out


def _find(lines: "list[str]", search: "list[str]", norm) -> "list[int]":
    want = [norm(s) for s in search]
    n = len(want)
    return [i for i in range(len(lines) - n + 1) if [norm(x) for x in lines[i:i + n]] == want]


def _trim_blank_edges(lines: "list[str]") -> "list[str]":
    start, end = 0, len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return lines[start:end]


def _apply_edit(text: str, edit: Edit) -> "tuple[Optional[str], Optional[str]]":
    """(new text, None) or (None, problem)."""
    lines = text.split("\n")
    search = edit.search.replace("\r\n", "\n").split("\n")
    replace = (list(edit.replace_lines) if edit.replace_lines is not None
               else edit.replace.replace("\r\n", "\n").split("\n"))
    if not "".join(search).strip():
        return None, "has an empty SEARCH part"
    attempts = [(search, replace)]
    trimmed = _trim_blank_edges(search)
    if trimmed != search:
        attempts.append((trimmed, _trim_blank_edges(replace)))
    for s, r in attempts:
        for norm, reindent in ((lambda x: x, False), (str.rstrip, False), (str.strip, True)):
            hits = _find(lines, s, norm)
            if len(hits) > 1:
                return None, (f"matches {len(hits)} places — include more of the surrounding lines so it "
                              "matches exactly one")
            if hits:
                i = hits[0]
                new = _reindent(r, s, lines[i:i + len(s)]) if reindent else r
                return "\n".join(lines[:i] + new + lines[i + len(s):]), None
    return None, "doesn't match the file — copy the current lines exactly as they are"


def _resolve(name: str, known: "dict[str, str]") -> Optional[str]:
    name = name.strip()
    if name.startswith("./"):
        name = name[2:]
    if name in known.values():
        return name
    low = name.lower()
    if low in known:
        return known[low]
    tails = [real for key, real in known.items() if low.endswith("/" + key)]
    return max(tails, key=len) if tails else None


def apply_fix(originals: "list[dict]", parsed: ParsedFix, other_files: "Iterable[str]" = ()) -> AppliedFix:
    """Apply a parsed answer to the original files ([{name, content, encoding}]).
    Untouched files come back as the very same content strings. `other_files`
    are the resource's files that weren't sent (assets, SQL, minified bundles):
    a new file may not take one's name — the download keeps the original."""
    known = {f["name"].lower(): f["name"] for f in originals}
    not_sent = {o.lower() for o in other_files}
    work: "dict[str, str]" = {}
    conventions = {f["name"]: split_conventions(f.get("content") or "") for f in originals}
    added: "list[str]" = []
    errors: "list[str]" = []

    for block in parsed.blocks:
        name = _resolve(block.name, known)
        if name is None:
            if block.edits:
                errors.append(f"{block.name} is not a file of this resource — edit only the files you were given "
                              "(their paths exactly as shown).")
                continue
            new = block.name.strip()
            if (not _is_safe_member_name(new) or any(seg in ("", ".", "..") for seg in new.split("/"))
                    or classify(new, block.content) != "code"):
                errors.append(f"{block.name} can't be added — a new file must be a .lua, .js, .html, .css or "
                              ".json file inside the resource.")
                continue
            if new.lower() in not_sent:
                errors.append(f"{new} is already in the resource (it wasn't sent: assets, SQL and minified bundles "
                              "aren't) — it can't be replaced by a new file. Change the code that uses it instead.")
                continue
            if not (block.content or "").strip():
                errors.append(f"The block for the new file {new} is empty.")
                continue
            if _MARKER_LINE_RE.search(block.content):
                errors.append(f"The block for the new file {new} contains SEARCH/REPLACE marker lines — a new "
                              "file is its full content, without markers.")
                continue
            known[new.lower()] = new
            work[new] = block.content.rstrip("\n") + "\n"
            added.append(new)
            continue
        text = work.get(name, conventions[name][0] if name in conventions else "")
        if not block.edits:
            if name in added:
                errors.append(f"{name} is given twice — write a new file once, in full.")
            else:
                errors.append(f"The block for {name} has no SEARCH/REPLACE edits — change an existing file only "
                              "with <<<<<<< SEARCH / ======= / >>>>>>> REPLACE blocks, each marker alone on its "
                              "line.")
            continue
        for n, edit in enumerate(block.edits, 1):
            # A REPLACE line that is a marker: the edit before it lost its
            # >>>>>>> REPLACE, and the next edit's markers became its code.
            if _MARKER_LINE_RE.search(edit.replace):
                errors.append(f"SEARCH block {n} for {name} has SEARCH/REPLACE marker lines in its replacement — "
                              "end every edit with its own >>>>>>> REPLACE line.")
                continue
            result, problem = _apply_edit(text, edit)
            if problem:
                errors.append(f"SEARCH block {n} for {name} {problem}.")
                continue
            text = result
        work[name] = text

    # The fixer's own Lua lines with typographic punctuation in code put right
    # (an em dash where `--` belongs, curly quotes around a string), before
    # any check reads them; the user's untouched lines stay as they were.
    for name, text in list(work.items()):
        if name.lower().endswith(".lua"):
            work[name] = (lua_ascii.straighten_written(conventions[name][0], text)[0] if name in conventions
                          else lua_ascii.straighten(text)[0])

    files, changed = [], []
    for f in originals:
        name = f["name"]
        lf, bom, crlf = conventions[name]
        if name in work and work[name] != lf:
            files.append({**f, "content": restore_file(f.get("content") or "", work[name])})
            changed.append(name)
        else:
            files.append(f)
    for name in added:
        files.append({"name": name, "content": work[name], "encoding": "utf-8"})
    return AppliedFix(files=files, changed=changed, added=added, errors=errors)


# ─── Diffs ────────────────────────────────────────────────────────────────────

def unified_diffs(originals: "list[dict]", applied: AppliedFix, name_prefix: str = "") -> "list[dict]":
    """One unified diff per changed or added file: {name, status, diff, added,
    removed}. Compared as LF text without a BOM, so a CRLF file's diff shows
    the real change, not every line. `name_prefix` goes in front of every name
    shown."""
    before = {f["name"]: split_conventions(f.get("content") or "")[0] for f in originals}
    after = {f["name"]: split_conventions(f.get("content") or "")[0] for f in applied.files}
    out = []
    for name in applied.changed + applied.added:
        a, b = before.get(name, ""), after.get(name, "")
        shown = name_prefix + name
        lines = list(difflib.unified_diff(a.splitlines(), b.splitlines(),
                                          fromfile=f"a/{shown}" if name in before else "/dev/null",
                                          tofile=f"b/{shown}", n=3, lineterm=""))
        body = lines[2:]
        diff = "\n".join(lines)
        out.append({
            "name": shown,
            "status": "modified" if name in before else "added",
            "diff": diff if len(diff) <= MAX_DIFF_CHARS else diff[:MAX_DIFF_CHARS] + "\n… (diff cut here)",
            "added": sum(1 for x in body if x.startswith("+")),
            "removed": sum(1 for x in body if x.startswith("-")),
        })
    return out


# ─── What the fix introduced ──────────────────────────────────────────────────

def _key(text: str) -> str:
    return re.sub(r"\d+", "#", text or "")


def new_errors(before: "Iterable[str]", after: "Iterable[str]") -> "list[str]":
    """The validator messages in `after` that `before` didn't have, ignoring
    line numbers (lines move when code is added above them)."""
    left = Counter(_key(e) for e in before)
    out = []
    for e in after:
        k = _key(e)
        if left[k]:
            left[k] -= 1
        else:
            out.append(e)
    return out


def new_findings(before_report: Optional[dict], after_report: Optional[dict],
                 changed: "Iterable[str]") -> "list[dict]":
    """Critical/high verification findings in the changed files that the
    original resource didn't have (same rule, file and message, line numbers
    aside). Compile errors are judged separately (verify_pipeline.blocking_errors)."""
    changed = set(changed)

    def key(f):
        return (f.get("rule"), f.get("file"), _key(f.get("message", "")))

    left = Counter(key(f) for f in (before_report or {}).get("findings", []))
    out = []
    for f in (after_report or {}).get("findings", []):
        if f.get("blocking") or f.get("severity") not in ("critical", "high") or f.get("file") not in changed:
            continue
        k = key(f)
        if left[k]:
            left[k] -= 1
        else:
            out.append(f)
    return out
