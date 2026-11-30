"""A build written in parts (2026-11-30).

A build the size estimate says does not fit one generation (build_size) is
never run as one: 17 of the 29 real-user failures between 10 September and
30 November 2026 were builds cut off at their tier's output budget, each paid
in full to Anthropic and delivered to nobody. It is written in steps instead:

  step 1   fxmanifest.lua and config.lua — the manifest declaring every file
           the finished resource will have — plus two blocks that are never
           delivered: CONTRACT (the events, callbacks, exports, NUI messages,
           tables and element ids the files share) and PARTS (every remaining
           file with its line budget and what it holds).
  step 2…  one file a call, in order — shared, server, client, the NUI page,
           its stylesheet, its script — each with every file before it as
           context, so a later file conforms to the ones already written.
  then     the files are put together and go through the same validation and
           verification as any build. A file with a problem is written again
           on its own (one correction a file, at most MAX_CORRECTED_FILES),
           never the whole resource.

The model is told how many lines the build's price pays for before it plans the
files (model_tiers.staged_code_tokens), and every call's output is capped by
its file's budget and by what is left of the build's cost cap
(ai_generator.stream_build_in_parts does the calls). Everything here is pure:
the PARTS block, the order, the budgets and the words of each step.
"""
from __future__ import annotations

import re
from typing import Iterable, NamedTuple, Optional

from model_tiers import TOKENS_PER_LINE

# The two blocks of step 1 that are the build's own notes, never files.
CONTRACT_NAME = "CONTRACT"
PARTS_NAME = "PARTS"
NOTE_NAMES = (CONTRACT_NAME, PARTS_NAME)
# What step 1 writes besides them.
MANIFEST_NAME = "fxmanifest.lua"

# A file's output ceiling over its line budget: the model keeps to a budget
# loosely, and its reasoning shares the call's max_tokens.
PART_SLACK = 1.75
PART_THINKING_TOKENS = 3000
PART_MIN_TOKENS = 4000
# A file without a budget of its own (the manifest declares it, PARTS forgot it).
DEFAULT_PART_LINES = 250
# Files written again because the checks found a problem in them: the ones
# that stop the resource from running first.
MAX_CORRECTED_FILES = 3
# More files than this is not a resource one build writes.
MAX_PARTS = 40

_LEFT_OUT_RE = re.compile(r"^[ \t>*_`#-]*LEFT OUT[*_` \t]*:[ \t]*(.*)$", re.IGNORECASE | re.MULTILINE)
_PART_LINE_RE = re.compile(r"^[ \t>*`-]*([^\s|`*][^|\n]*?)[`* \t]*\|[ \t~≈]*(\d{1,6})[^|\n]*(?:\|(.*))?$")
_SAFE_PART_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./@ -]*\.[A-Za-z0-9]{1,8}$")
# What a step can write: text. An image, a font or a sound the manifest
# declares is nobody's to write (the checks then say it is missing, as they
# do for one generation).
_WRITABLE = frozenset({"lua", "js", "mjs", "ts", "jsx", "tsx", "html", "htm", "css", "json", "sql", "md", "txt",
                       "xml", "yml", "yaml", "cfg", "svg", "vue"})


class Part(NamedTuple):
    """One file of a build in parts."""
    name: str
    lines: int      # its line budget
    purpose: str    # what it holds, in the planner's words ("" when PARTS did not say)


def _clean(name: str) -> Optional[str]:
    """A file name as a path inside the resource, or None when it is not one
    a step may write: absolute, climbing out, with a drive, or not text."""
    name = (name or "").replace("\\", "/").strip()
    while name.startswith("./"):
        name = name[2:]
    if not _SAFE_PART_RE.match(name) or ".." in name.split("/") or "//" in name:
        return None
    return name if name.rsplit(".", 1)[-1].lower() in _WRITABLE else None


def _key(name: str) -> str:
    name = (name or "").replace("\\", "/").strip()
    while name.startswith("./"):
        name = name[2:]
    return name.lower()


def is_note(name: str) -> bool:
    """Whether a block of step 1 is one of the build's notes (CONTRACT, PARTS)."""
    return (name or "").strip().upper() in NOTE_NAMES


def is_file_name(name: str) -> bool:
    """Whether a block's name is a file a step can have written: a plain
    relative path with a text extension. A sub-heading the model put inside
    its notes ('=== Events ===') parses as a block too, and is not one."""
    return _clean(name) is not None


def parse_parts(text: str) -> "list[Part]":
    """The PARTS block: `path | lines | what it holds`, one file a line. Lines
    that are not that — a heading, LEFT OUT, prose — are skipped, as is a
    path that is not a plain relative file name."""
    out: "list[Part]" = []
    seen: "set[str]" = set()
    for line in (text or "").splitlines():
        m = _PART_LINE_RE.match(line)
        if not m:
            continue
        name = _clean(m.group(1))
        if name is None or _key(name) in seen:
            continue
        seen.add(_key(name))
        out.append(Part(name, max(1, int(m.group(2))), (m.group(3) or "").strip(" .\t")))
    return out


def left_out(text: str) -> str:
    """What the PARTS block (or a core build's answer) says was left out for
    later, as one line; '' when it says nothing or "none"."""
    m = _LEFT_OUT_RE.search(text or "")
    said = m.group(1).strip(" .\t") if m else ""
    return "" if said.lower() in ("", "none", "nothing", "n/a", "-", "—") else said


def _rank(name: str, roles: "dict[str, str]") -> int:
    """Where a file comes in the writing order: data and shared code, server,
    client, then the page, its stylesheet and its script — each written with
    the ones before it in front of the model."""
    low = _key(name)
    ext = low.rsplit(".", 1)[-1] if "." in low else ""
    if ext in ("html", "htm"):
        return 4
    if ext == "css":
        return 5
    if ext in ("js", "mjs", "ts", "jsx", "tsx") and roles.get(low) not in ("server", "client", "shared"):
        return 6
    role = roles.get(low)
    if role == "shared":
        return 0
    if role == "server":
        return 1
    if role == "client":
        return 2
    if ext == "lua":
        # A Lua file the manifest does not place: by its folder or name.
        if "server" in low:
            return 1
        if "client" in low:
            return 2
        return 0
    return 3  # sql, json, md: data beside the code


def plan_parts(declared: "Iterable[str]", listed: "Iterable[Part]", written: "Iterable[str]",
               roles: "Optional[dict[str, str]]" = None) -> "list[Part]":
    """The files still to write after step 1, in writing order: every file the
    manifest declares (`declared`) and every file PARTS lists, without the
    ones step 1 already wrote. A PARTS line gives a file its budget and
    purpose; a declared file PARTS forgot gets DEFAULT_PART_LINES. `roles`
    maps a declared script to shared / server / client."""
    done = {_key(n) for n in written}
    roles = {_key(k): v for k, v in (roles or {}).items()}
    by_name: "dict[str, Part]" = {}
    for part in listed:
        if _key(part.name) not in done and not is_note(part.name):
            by_name.setdefault(_key(part.name), part)
    for name in declared:
        name = _clean(name)
        if name is not None and _key(name) not in done and _key(name) not in by_name:
            by_name[_key(name)] = Part(name, DEFAULT_PART_LINES, "")
    parts = list(by_name.values())
    order = {_key(p.name): i for i, p in enumerate(parts)}
    return sorted(parts, key=lambda p: (_rank(p.name, roles), order[_key(p.name)]))


def part_max_tokens(part: Part, ceiling: int) -> int:
    """The most one file's call may write: its line budget with PART_SLACK and
    room for the model's reasoning, never over the tier's part ceiling."""
    wanted = int(part.lines * TOKENS_PER_LINE * PART_SLACK) + PART_THINKING_TOKENS
    return max(min(PART_MIN_TOKENS, ceiling), min(ceiling, wanted))


def lines_for(code_tokens: int) -> int:
    """A token budget as the model is told it: lines, rounded down to 50."""
    return max(100, int(code_tokens / TOKENS_PER_LINE) // 50 * 50)


def file_lines_for(part_ceiling: int) -> int:
    """The longest file a part's ceiling writes comfortably, in lines."""
    return max(100, int((part_ceiling - PART_THINKING_TOKENS) / TOKENS_PER_LINE / PART_SLACK) // 50 * 50)


# ── The words of each step ────────────────────────────────────────────────────

UPDATE_OPENING = """Here is the current version of this FiveM resource:

{file_blocks}

It is being updated to match the revised specification below, one file at a time. Keep everything the specification does not change.

Revised specification:
{spec}"""


def frame_instructions(total_lines: int, file_lines: int) -> str:
    """Step 1: the manifest, the config, CONTRACT and PARTS."""
    return f"""This resource is too large to write in one answer, so it is written in steps, one file per step. This is step 1.

Write ONLY these now, each complete:
1. fxmanifest.lua — declaring EVERY file the finished resource will have (every script, the ui_page and every entry under files), exactly as they will be named.
2. config.lua — every setting the other files will read. A locale file or another shared data file may follow it.
3. A block under the line `-- === {CONTRACT_NAME} ===`: the interface the files share, as a compact list — every net event (name, direction, arguments), server callback, export, NUI message (action and fields), NUI callback, database table with its columns, and element id the page's script reads. The later steps follow it exactly, so leave nothing out.
4. A block under the line `-- === {PARTS_NAME} ===`: one line for every file still to write, in the order to write them (shared files, then server, then client, then the NUI page, its stylesheet and its script):
   path | lines | what it holds
   where `lines` is that file's line budget.

Size: the whole resource has room for about {total_lines} lines of code, these files included. Plan inside that: give every file a budget so they add up to at most {total_lines}, and keep each file under about {file_lines} lines — split a bigger one into two files and declare both. If the specification asks for more than fits, build its most important features completely rather than all of them thinly, and end the {PARTS_NAME} block with one line `LEFT OUT: ...` naming what was left for a later change (`LEFT OUT: none` when nothing was).

Do not write any other file yet, and no INSTALLATION section."""


def part_instructions(part: Part, index: int, total: int, remaining: "list[str]") -> str:
    """Steps 2…: one file, with every file before it above."""
    holds = f" It holds: {part.purpose}." if part.purpose else ""
    if remaining:
        after = "Still to come after this file: " + ", ".join(remaining) + ". Do not write them now."
        ending = "Output this one file block and nothing else — no INSTALLATION section yet."
    else:
        after = "This is the last file."
        ending = ("Output this one file block, then finish with the INSTALLATION section for the whole resource, "
                  "as usual.")
    return f"""Step {index} of {total}. The files above are final: do not write them again and do not change them.

Write ONLY `{part.name}` now, complete from its first line to its last, under its delimiter line.{holds}
It has room for about {part.lines} lines. Follow {CONTRACT_NAME} and config.lua exactly: use only the events, callbacks, exports, NUI messages, element ids and config keys that they and the files above define, and implement everything they give to this file.
{after}
{ending}"""


def continue_instructions(name: Optional[str]) -> str:
    """After a call that stopped at its output limit: go on from the line it
    stopped at, never from the top."""
    if not name:
        return ("Your answer stopped at the output limit before any file was finished. Write the files again from "
                "the first one, more concisely, with the same '=== filename ===' delimiters, and finish as usual.")
    return (f"Your answer stopped at the output limit in the middle of `{name}`. Continue it: start with the "
            f"delimiter line of `{name}` and then the lines that come right after the last line above. Do not repeat "
            f"any line already written and do not start the file again. Then write every file that is still "
            f"missing, each in full, and finish as usual. Output only file blocks.")


def correction_instructions(name: str, problems: "list[str]") -> str:
    """A file the checks found a problem in, written again on its own."""
    listed = "\n".join(f"- {p}" for p in problems)
    return f"""Automated checks of the finished resource found these problems in `{name}`:
{listed}

Write `{name}` again in full, with every one of them fixed and everything else as it was. The other files above stay as they are, so keep every event, callback, export, NUI message, element id and config key it shares with them. Output this one file block and nothing else."""


def problems_by_file(names: "Iterable[str]", errors: "Iterable[str]", findings: "Iterable[dict]",
                     limit: int = MAX_CORRECTED_FILES) -> "list[tuple[str, list[str]]]":
    """Which files to write again and why: `errors` (validation and compile
    errors, each naming its file in words) first, then `findings` (the
    verification report's, each with its file). A problem that names no file
    of the resource is nobody's to fix alone and is left out. At most `limit`
    files, the ones with errors first."""
    by_key = {_key(n): n for n in names}
    # Longest names first, so "html/script.js" is not taken for "script.js".
    ordered = sorted(by_key, key=len, reverse=True)
    out: "dict[str, list[str]]" = {}
    errored: "list[str]" = []

    def owner(text: str) -> Optional[str]:
        low = (text or "").lower()
        return next((k for k in ordered if k and k in low), None)

    for error in errors:
        key = owner(error)
        if key:
            out.setdefault(key, []).append(error)
            if key not in errored:
                errored.append(key)
    for f in findings:
        key = _key(f.get("file") or "")
        if key not in by_key:
            continue
        where = f" (line {f['line']})" if f.get("line") else ""
        fix = f" Fix: {f['fix']}" if f.get("fix") else ""
        out.setdefault(key, []).append(f"[{f.get('severity', 'high')}] {f.get('rule', 'check')}{where}: "
                                       f"{f.get('message', '')}{fix}")
    keys = errored + [k for k in out if k not in errored]
    return [(by_key[k], out[k]) for k in keys[:limit]]


def assemble(files: "list[dict]", installation: str = "") -> str:
    """The finished resource as one model answer: every file under its
    delimiter, then the installation notes — what the parser, the validator
    and the stored `raw` read."""
    blocks = [f"=== {f['name']} ===\n{(f.get('content') or '').rstrip()}" for f in files]
    text = "\n\n".join(blocks)
    notes = (installation or "").strip()
    if notes:
        if not re.match(r"[ \t#*]*INSTALLATION", notes):
            notes = "INSTALLATION:\n" + notes
        text += "\n\n" + notes
    return text + "\n"
