"""ScriptForge post-generation static validation.

Runs server-side after the model output is parsed into files. Each check
targets a known failure pattern that shipped broken scripts in the past:

1. fxmanifest.lua declares ``game 'gta5'`` — ``'gtav'`` breaks stable builds.
3. No duplicate module-level ``local QBCore/ESX/Framework =`` declarations in
   one file — the later one shadows the earlier and masks init bugs.
4. Every file referenced by fxmanifest.lua exists in the output — a missing
   html/script.js means the resource silently fails to start its UI.

Pure string analysis: no model calls, no I/O, fully unit-testable.
"""

from __future__ import annotations

import re
from typing import Optional

from script_preprocess import detect_needs

# Tokenize without executing generated code. Comments are discarded and strings
# remain single tokens, so examples inside strings cannot register fake events.
_LUA_TOKEN_RE = re.compile(
    r"--\[(?P<comment_eq>=*)\[.*?\](?P=comment_eq)\]|--[^\n]*"
    r"|\[(?P<string_eq>=*)\[.*?\](?P=string_eq)\]"
    r"|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\""
    r"|[A-Za-z_][A-Za-z_0-9]*|[^\s]", re.DOTALL
)
_LOCAL_EVENTS = {
    "playerDropped", "onResourceStop", "onResourceStart",
    "QBCore:Server:OnPlayerUnload",
}


def _lua_tokens(content: str) -> list[str]:
    return [m.group() for m in _LUA_TOKEN_RE.finditer(content)
            if not m.group().startswith("--")]


def _literal(token: str) -> Optional[str]:
    if token.startswith(("'", '"')):
        return token[1:-1]
    match = re.fullmatch(r"\[(=*)\[(.*?)\]\1\]", token, re.DOTALL)
    return match.group(2) if match else None


def validate_generation_contract(files: list[dict], description: str = "") -> list[str]:
    """Conservative lexical guards, not proof of runtime/economy correctness."""
    errors = []
    no_database = detect_needs(description)["database"] is False
    for file in files:
        name = file.get("name", "")
        if no_database and name.lower().endswith(".sql"):
            errors.append(f"{name}: request forbids SQL/database; remove SQL files and persistence.")
        if not name.lower().endswith(".lua"):
            continue
        tokens = _lua_tokens(file.get("content", ""))
        for index, token in enumerate(tokens[:-2]):
            if (token in {"RegisterNetEvent", "RegisterServerEvent"}
                    and tokens[index + 1] == "("
                    and _literal(tokens[index + 2]) in _LOCAL_EVENTS):
                errors.append(
                    f"{name}: server-only lifecycle event {_literal(tokens[index + 2])} "
                    "is network-registered. Use AddEventHandler and trusted lifecycle identity; "
                    "never expose another player's cleanup to clients."
                )
        if no_database and any(
            token == "MySQL" or _literal(token) in {"oxmysql", "mysql-async", "ghmattimysql"}
            or (_literal(token) or "").startswith(("@oxmysql/", "@mysql-async/", "@ghmattimysql/"))
            for token in tokens
        ):
            errors.append(f"{name}: request forbids SQL/database; remove database calls/imports/dependencies.")
    return errors

# game 'gta5' / game "gta5" — anything else (or absent) fails.
_GAME_GTA5_RE = re.compile(r"^\s*game\s+['\"]gta5['\"]", re.MULTILINE)
_GAME_ANY_RE = re.compile(r"^\s*game\s+['\"]([^'\"]+)['\"]", re.MULTILINE)

# Module-level framework-object declarations that must appear at most once.
_DUP_LOCAL_RE = re.compile(
    r"^\s*local\s+(QBCore|ESX|Framework)\s*=", re.MULTILINE
)

# Lua string literals that may carry SQL ('…', "…", [[…]]).
_LUA_STRING_RE = re.compile(
    r"'([^'\\]*(?:\\.[^'\\]*)*)'"
    r'|"([^"\\]*(?:\\.[^"\\]*)*)"'
    r"|\[\[(.*?)\]\]",
    re.DOTALL,
)

# UPDATE … SET col = col - …  → a decrement that must be guarded atomically.
_SQL_DECREMENT_RE = re.compile(
    r"UPDATE\s+\S+\s+SET\s+`?(\w+)`?\s*=\s*`?(\w+)`?\s*-", re.IGNORECASE
)

# Handler boundaries — a new event/command/callback resets remove-then-add
# tracking so a Remove in one handler doesn't taint an Add in the next.
_HANDLER_START_RE = re.compile(
    r"\b(?:RegisterNetEvent|RegisterServerEvent|AddEventHandler|RegisterCommand"
    r"|QBCore\.Functions\.CreateCallback|ESX\.RegisterServerCallback"
    r"|lib\.callback\.register)\s*\("
)
# QBCore / ESX inventory + money mutations.
_REMOVE_CALL_RE = re.compile(
    r"\b(?:Remove(?:Item|Money)|remove(?:InventoryItem|Money|AccountMoney))\s*\("
)
_ADD_CALL_RE = re.compile(
    r"\b(?:Add(?:Item|Money)|add(?:InventoryItem|Money|AccountMoney))\s*\("
)
# ESX's removal APIs return nothing at all (see FRAMEWORK API REFERENCE), so
# their return value can never be captured. The documented ESX guard is the
# other way round: read the account balance / item count first and gate on it.
_UNCHECKABLE_REMOVE_RE = re.compile(
    r"\b(?:removeAccountMoney|removeInventoryItem|removeMoney)\s*\("
)
# An `if` that reads a balance or item count — the ESX-shaped pre-gate.
_BALANCE_GATE_RE = re.compile(
    r"\bif\b[^\n]*(?:getAccount\s*\(|getMoney\s*\(|getInventoryItem\s*\("
    r"|\.money\b|\.count\b|\.amount\b)"
)

# ── Reasoning-artifact leakage (see CODE HYGIENE in the system prompt) ────────
# A block-opening `if … then` (nothing after `then`) whose body turns out to be
# only comments is a reasoning artifact: the model narrated a problem in place
# of handling it. `elseif … then` opens a branch the same way.
_IF_OPEN_RE = re.compile(r"^\s*(?:if|elseif)\b.*\bthen\s*$")
# A line that ends the current block/branch.
_BLOCK_TERMINATOR_RE = re.compile(r"^\s*(?:end\b|else\b|elseif\b|until\b)")
# Comment phrases that narrate the model's own thought process — usually
# hovering over a bug it then left in the code.
_REASONING_LEAK_RE = re.compile(
    r"\b(?:is nil here|we stored|capture it before)\b", re.IGNORECASE
)

# INSTALLATION section marker leaked into a code file (parser miss or a novel
# variant the parser's splitter didn't catch). Always a defect in .lua/.js/.html.
_INSTALLATION_LINE_RE = re.compile(
    r"^\s*(?:(?:#{1,6}|\*\*)\s*[Ii](?:NSTALLATION|nstallation)"
    r"(?:\s+[Nn](?:OTES|otes))?\b"
    r"|INSTALLATION(?:\s+NOTES)?\b)",
    re.MULTILINE,
)
_CODE_EXTENSIONS = (".lua", ".js", ".html")

_CURSOR_NONE_RE = re.compile(r"cursor\s*:\s*none", re.IGNORECASE)
_UI_PAGE_RE = re.compile(r"^\s*ui_page\b", re.MULTILINE)

# ─── Qbox (qbx_core) framework guards ─────────────────────────────────────────
# Qbox is the QBCore successor with NO core object — it exposes everything via
# exports.qbx_core / QBX.PlayerData / ox_inventory. The most common failure is
# the model reflexively emitting QBCore idioms, so each guard below flags a
# QBCore-ism that is simply wrong under Qbox.

# The old qb-core object: exports['qb-core'] / exports.qb-core / GetCoreObject.
_QB_CORE_EXPORT_RE = re.compile(
    r"exports\[['\"]qb-core['\"]\]|exports\[['\"]qb_core['\"]\]|\bGetCoreObject\b"
)
# QBCore.Functions.* / QBCore.Commands.* / QBCore.Shared.* method calls.
_QBCORE_OBJECT_RE = re.compile(r"\bQBCore\.\w+")
# qb-inventory usage — Qbox is ox_inventory only.
_QB_INVENTORY_RE = re.compile(r"['\"]qb-inventory['\"]|\bqb-inventory\b")
# QBX.PlayerData access requires the playerdata client module import.
_QBX_PLAYERDATA_RE = re.compile(r"\bQBX\.PlayerData\b")
_QBX_PLAYERDATA_IMPORT_RE = re.compile(r"@qbx_core/modules/playerdata\.lua")
# Job-grade compared to a STRING literal — grades are numbers in Qbox.
# Matches: job.grade == 'boss'  /  grade.name == "leader"  /  ['grade'] == 'x'
_QBX_QUOTED_GRADE_RE = re.compile(
    r"\bgrade(?:\.name|\.level|\[['\"]\w+['\"]\])?\s*[=~]=\s*['\"][^'\"]+['\"]"
    r"|['\"][^'\"]+['\"]\s*[=~]=\s*\w*\bgrade(?:\.name|\.level)?\b"
)

# fxmanifest directives whose arguments are file paths in this resource.
_MANIFEST_FILE_DIRECTIVES = (
    "client_scripts", "client_script",
    "server_scripts", "server_script",
    "shared_scripts", "shared_script",
    "files", "file",
    "ui_page",
)
_MANIFEST_DIRECTIVE_RE = re.compile(
    r"^\s*(%s)\s*(\{.*?\}|['\"][^'\"]*['\"])"
    % "|".join(_MANIFEST_FILE_DIRECTIVES),
    re.MULTILINE | re.DOTALL,
)
_QUOTED_RE = re.compile(r"['\"]([^'\"]+)['\"]")


def _is_lua(f: dict) -> bool:
    return f.get("name", "").lower().endswith(".lua")


def find_non_atomic_decrements(content: str) -> "list[str]":
    """Return column names decremented via UPDATE without an atomic
    ``col >= ?`` guard in the same SQL string.

    Scans SQL carried in Lua string literals. ``SET balance = balance - ?``
    with no ``balance >=`` in the same statement is the read-check-write race
    that lets balances go negative under concurrent requests.
    """
    offenders: "list[str]" = []
    for m in _LUA_STRING_RE.finditer(content):
        sql = next(g for g in m.groups() if g is not None)
        if "update" not in sql.lower():
            continue
        for dec in _SQL_DECREMENT_RE.finditer(sql):
            target, source = dec.group(1), dec.group(2)
            if target.lower() != source.lower():
                continue  # 'SET a = b - …' isn't a self-decrement
            if not re.search(rf"`?{re.escape(target)}`?\s*>=", sql, re.IGNORECASE):
                offenders.append(target)
    return offenders


def _find_file(files: "list[dict]", name: str) -> Optional[dict]:
    name = name.lower()
    for f in files:
        if f.get("name", "").lower() == name:
            return f
    return None


def has_usable_files(
    files: "list[dict]",
    require_fxmanifest: bool = True,
    min_files: int = 2,
) -> bool:
    """Whether parsed output contains a real, usable result — the gate that
    decides if a generation may be charged.

    The parser never fails outright: unrecognised delimiters collapse the whole
    response into one blob file, and an empty response becomes one empty file.
    Both look like "output" to the caller, so success must be judged here:
    a script is usable only with a non-empty fxmanifest.lua AND at least
    ``min_files`` non-empty files in total. Conversions (require_fxmanifest
    False) just need one non-empty file.
    """
    nonempty = [f for f in (files or []) if (f.get("content") or "").strip()]
    if not nonempty:
        return False
    if not require_fxmanifest:
        return True
    has_fx = any(f.get("name", "").lower() == "fxmanifest.lua" for f in nonempty)
    return has_fx and len(nonempty) >= min_files


def manifest_references(manifest_content: str) -> "list[str]":
    """Extract resource-local file paths referenced by fxmanifest directives.
    Skips '@other_resource/...' imports and glob patterns ('*')."""
    refs: "list[str]" = []
    for m in _MANIFEST_DIRECTIVE_RE.finditer(manifest_content):
        for path in _QUOTED_RE.findall(m.group(2)):
            path = path.strip()
            if not path or path.startswith("@") or "*" in path:
                continue
            refs.append(path)
    return refs


def find_missing_manifest_files(files: "list[dict]") -> "list[str]":
    """Return manifest-referenced resource-local paths that are absent from the
    output — a file declared in fxmanifest (client_scripts/server_scripts/
    files/ui_page/…) but never generated. A missing html/script.js means the
    resource silently fails to start. No manifest → nothing to check."""
    manifest = _find_file(files, "fxmanifest.lua")
    if manifest is None:
        return []
    return [ref for ref in manifest_references(manifest["content"])
            if _find_file(files, ref) is None]


# Extensions we scan for mid-construct truncation. HTML is excluded: its grammar
# is too permissive for a bracket/quote scan to flag reliably without false
# positives, and a truncated HTML file usually rides along with a truncated
# sibling .css/.js that we DO catch.
_INCOMPLETE_EXTS = (".js", ".lua", ".css")

# Keywords after which a following '/' is a regex literal even though the
# keyword itself ends alnum (e.g. 'return /foo/' — 'n' looks like an operand).
_REGEX_CONTEXT_KEYWORDS = {
    "return", "typeof", "instanceof", "in", "of", "new", "delete", "void",
    "throw", "case", "do", "else", "yield", "await",
}


def _completeness_defect(name: str, content: str) -> "Optional[str]":
    """Detect that a code file was cut off mid-write. Returns a short reason, or
    None when the file looks complete.

    Deliberately conservative to avoid false positives (a false positive blocks a
    valid generation and denies the charge): it flags ONLY the unambiguous
    truncation signatures — reaching EOF still inside a string/comment, or ending
    with more openers than closers (something left open, e.g. the unclosed CSS
    '{' in `.loot-list { display:flex; flex-`). Bracket *underflow* (more closers
    than openers, which a naive scan can hit on valid code) is ignored.

    A hand-rolled lexer, not regex: it honours per-language string and comment
    rules so braces/quotes inside them don't skew the count (Lua long strings/
    comments `[[..]]`, JS template literals + `//` `/* */`, CSS `/* */`)."""
    lname = name.lower()
    if lname.endswith(".js"):
        lang = "js"
    elif lname.endswith(".lua"):
        lang = "lua"
    elif lname.endswith(".css"):
        lang = "css"
    else:
        return None
    if not (content or "").strip():
        return None  # emptiness is has_usable_files's job, not ours

    n = len(content)
    i = 0
    depth = 0            # net (( [ { )) openers minus closers, in code only
    state = "code"
    delim = ""           # active ' " or ` in a short string
    long_level = -1      # Lua long-bracket level (count of '='), -1 = not active

    while i < n:
        c = content[i]
        nxt = content[i + 1] if i + 1 < n else ""

        if state == "code":
            if lang in ("js", "css") and c == "/" and nxt == "*":
                state = "block_comment"; i += 2; continue
            if lang == "js" and c == "/" and nxt == "/":
                state = "line_comment"; i += 2; continue
            if lang == "js" and c == "/":
                # Regex literal vs division: division follows an operand
                # (identifier/number/')'/']'), everything else — operator,
                # opener, comma, or a keyword like 'return' — starts a regex.
                # Must be resolved here: a regex body routinely embeds quote
                # chars (e.g. /'/g to escape apostrophes) that would otherwise
                # be mistaken for an opening string quote.
                k = i - 1
                while k >= 0 and content[k] in " \t":
                    k -= 1
                prev = content[k] if k >= 0 else ""
                is_operand_end = prev.isalnum() or prev in "_$)]"
                if is_operand_end and prev.isalnum():
                    w_end = k + 1
                    w_start = w_end
                    while w_start > 0 and (content[w_start - 1].isalnum() or content[w_start - 1] == "_"):
                        w_start -= 1
                    if content[w_start:w_end] in _REGEX_CONTEXT_KEYWORDS:
                        is_operand_end = False
                if not is_operand_end:
                    j = i + 1
                    in_class = False
                    closed = False
                    while j < n and content[j] != "\n":
                        cj = content[j]
                        if cj == "\\":
                            j += 2; continue
                        if cj == "[":
                            in_class = True
                        elif cj == "]":
                            in_class = False
                        elif cj == "/" and not in_class:
                            closed = True; j += 1; break
                        j += 1
                    if closed:
                        while j < n and content[j].isalpha():
                            j += 1
                        i = j; continue
                    # No closing '/' on this line — not a regex we can
                    # confirm; fall through and treat '/' as an ordinary
                    # character so it doesn't skew the string/bracket scan.
            if lang == "lua" and c == "-" and nxt == "-":
                j = i + 2
                if j < n and content[j] == "[":
                    lvl, k = 0, j + 1
                    while k < n and content[k] == "=":
                        lvl += 1; k += 1
                    if k < n and content[k] == "[":
                        state = "long_comment"; long_level = lvl; i = k + 1; continue
                state = "line_comment"; i += 2; continue
            if lang == "lua" and c == "[":
                lvl, k = 0, i + 1
                while k < n and content[k] == "=":
                    lvl += 1; k += 1
                if k < n and content[k] == "[":
                    state = "long_string"; long_level = lvl; i = k + 1; continue
                # otherwise a plain '[' — fall through to bracket handling
            if c in ("'", '"') or (lang == "js" and c == "`"):
                state = "string"; delim = c; i += 1; continue
            if c in "([{":
                depth += 1
            elif c in ")]}":
                if depth > 0:
                    depth -= 1  # ignore underflow — avoids scan-error false positives
            i += 1
            continue

        if state == "line_comment":
            if c == "\n":
                state = "code"
            i += 1; continue

        if state == "block_comment":
            if c == "*" and nxt == "/":
                state = "code"; i += 2; continue
            i += 1; continue

        if state in ("long_comment", "long_string"):
            if c == "]":
                lvl, k = 0, i + 1
                while k < n and content[k] == "=":
                    lvl += 1; k += 1
                if lvl == long_level and k < n and content[k] == "]":
                    state = "code"; long_level = -1; i = k + 1; continue
            i += 1; continue

        if state == "string":
            if c == "\\":
                i += 2; continue  # escaped char
            if c == delim:
                state = "code"; delim = ""
            i += 1; continue

    if state == "string":
        return "unterminated string literal"
    if state == "long_string":
        return "unterminated long string"
    if state in ("block_comment", "long_comment"):
        return "unterminated comment block"
    if depth > 0:
        if lang == "css":
            return "a CSS rule block is left open (unclosed '{')"
        return "unbalanced braces/brackets (something left open)"
    return None


def find_incomplete_files(files: "list[dict]") -> "list[tuple[str, str]]":
    """Return (name, reason) for every .js/.lua/.css file that ends mid-construct
    — the fingerprint of output truncated before the file was finished."""
    out: "list[tuple[str, str]]" = []
    for f in files or []:
        name = f.get("name", "")
        if not name.lower().endswith(_INCOMPLETE_EXTS):
            continue
        defect = _completeness_defect(name, f.get("content", "") or "")
        if defect:
            out.append((name, defect))
    return out


def find_unchecked_remove_then_add(content: str) -> "list[tuple[int, int]]":
    """Find reward grants that don't verify the preceding removal succeeded.

    The non-SQL sibling of :func:`find_non_atomic_decrements`: a
    RemoveItem/RemoveMoney whose return value is never checked, followed by an
    AddMoney/AddItem in the same handler, lets two racing requests both get
    paid. Returns ``[(remove_line, add_line), …]`` (1-indexed).

    A removal counts as checked when the call sits inside an ``if`` on the
    same line, or its result is captured (``local ok = …Remove…``) and that
    variable appears in an ``if`` before the Add.

    ESX's ``removeAccountMoney`` / ``removeInventoryItem`` / ``removeMoney``
    return nothing, so there is no boolean to capture — for those the guard is
    an earlier ``if`` on the balance or item count in the same handler
    (``if xPlayer.getAccount('bank').money < price then return end``). Demanding
    a captured return value there would push the model to test a value that is
    always nil, i.e. a payout that never fires.
    """
    offenders: "list[tuple[int, int]]" = []
    pending = None  # {"line": int, "var": Optional[str]} — unchecked removal
    balance_gated = False  # an `if` on a balance/count seen in this handler
    for lineno, raw_line in enumerate(content.split("\n"), 1):
        line = raw_line.split("--", 1)[0]  # strip Lua line comments

        if _HANDLER_START_RE.search(line):
            pending = None
            balance_gated = False

        if _BALANCE_GATE_RE.search(line):
            balance_gated = True

        if pending and pending["var"] and re.search(
            rf"\bif\b[^\n]*\b{re.escape(pending['var'])}\b", line
        ):
            pending = None

        if _REMOVE_CALL_RE.search(line):
            if re.search(r"\bif\b[^\n]*(?:Remove|remove)", line):
                pending = None  # inline 'if …Remove…(…) then' — checked
            elif balance_gated and _UNCHECKABLE_REMOVE_RE.search(line):
                pending = None  # ESX: returns nothing, gated on the balance read
            else:
                m = re.match(r"\s*local\s+(\w+)\s*=", line)
                pending = {"line": lineno, "var": m.group(1) if m else None}
            continue

        if pending and _ADD_CALL_RE.search(line):
            offenders.append((pending["line"], lineno))
            pending = None
    return offenders


def find_comment_only_if_blocks(content: str) -> "list[int]":
    """Return 1-indexed line numbers of block-opening ``if … then`` statements
    whose body is only comments (no executable statement) before the branch
    ends.

    An ``if`` that guards nothing but a comment is a reasoning artifact — the
    model wrote the condition, realised it had nothing useful to do, and left a
    note instead of restructuring. Single-line ``if x then foo() end`` is not a
    block opener (it has code after ``then``) and is never matched.
    """
    offenders: "list[int]" = []
    lines = content.split("\n")
    n = len(lines)
    for i in range(n):
        code = lines[i].split("--", 1)[0]
        if not _IF_OPEN_RE.match(code):
            continue
        saw_comment = False
        body_has_code = False
        closed = False
        j = i + 1
        while j < n:
            raw = lines[j]
            body_code = raw.split("--", 1)[0]
            if _BLOCK_TERMINATOR_RE.match(body_code):
                closed = True
                break
            if body_code.strip():
                body_has_code = True
                break
            if "--" in raw:
                saw_comment = True
            j += 1
        if closed and saw_comment and not body_has_code:
            offenders.append(i + 1)
    return offenders


def find_reasoning_leak_comments(content: str) -> "list[int]":
    """Return 1-indexed line numbers of comments that leak the model's own
    reasoning (``is nil here`` / ``we stored`` / ``capture it before``). These
    narrate a thought process — usually about a bug the model then shipped —
    and must never appear in finished code.
    """
    offenders: "list[int]" = []
    for lineno, raw in enumerate(content.split("\n"), 1):
        idx = raw.find("--")
        if idx == -1:
            continue
        if _REASONING_LEAK_RE.search(raw[idx:]):
            offenders.append(lineno)
    return offenders


# Money accounts, per framework. The CALL FORM pins the framework, so these are
# checkable without knowing what the user asked for:
#   Player.Functions.AddMoney('x', …)      / exports.qbx_core:AddMoney(src, 'x', …)
#   xPlayer.addAccountMoney('x', …)        / xPlayer.getAccount('x')
# Source of truth: the FRAMEWORK API REFERENCE in ai/prompts/scriptforge_system.md.
_QB_ACCOUNTS = ("cash", "bank", "crypto")          # QBCore and Qbox
_ESX_ACCOUNTS = ("money", "bank", "black_money")   # ESX

# First string literal passed to a QBCore/Qbox money call. The optional
# leading identifier skips Qbox's `src` first argument.
_QB_MONEY_CALL_RE = re.compile(
    r"\b(AddMoney|RemoveMoney|SetMoney|GetMoney)\s*\(\s*"
    r"(?:[A-Za-z_][\w.\[\]'\"]*\s*,\s*)?['\"](\w+)['\"]"
)
_ESX_MONEY_CALL_RE = re.compile(
    r"\b(addAccountMoney|removeAccountMoney|setAccountMoney|getAccount)\s*\(\s*"
    r"['\"](\w+)['\"]"
)


def validate_money_accounts(name: str, content: str) -> "list[str]":
    """Flag a money call whose account name does not exist on the framework
    that call form belongs to.

    This is not a style rule. `Player.Functions.AddMoney('black_money', n)` is
    QBCore's call form with an ESX-only account: qb-core looks the money type
    up in the player's money table, does not find it, and credits nothing. The
    heist completes and the player is paid zero — with no error anywhere, which
    is why neither the static checks nor a runtime harness that stubs AddMoney
    as "store whatever key you were given" can see it.

    Found 2026-09-19 in generated/rpf_bankheist, our own flagship demo.
    """
    errors: "list[str]" = []
    for fn, account in _QB_MONEY_CALL_RE.findall(content):
        if account in _QB_ACCOUNTS:
            continue
        hint = (
            " That is an ESX account name — the QBCore/Qbox equivalent of dirty "
            "money is an item (e.g. AddItem('markedbills', n)), not a money type."
            if account in _ESX_ACCOUNTS else ""
        )
        errors.append(
            f"{name} calls {fn}('{account}', ...) — QBCore and Qbox have exactly "
            f"three money types: {', '.join(_QB_ACCOUNTS)}. An unknown money type "
            f"is not created, so the call credits nothing and fails silently.{hint}"
        )
    for fn, account in _ESX_MONEY_CALL_RE.findall(content):
        if account in _ESX_ACCOUNTS:
            continue
        hint = (
            " That is a QBCore account name; ESX's cash-on-hand account is "
            "'money' and it has no 'crypto'."
            if account in _QB_ACCOUNTS else ""
        )
        errors.append(
            f"{name} calls {fn}('{account}', ...) — ESX has exactly three "
            f"accounts: {', '.join(_ESX_ACCOUNTS)}. An unknown account does not "
            f"exist on the player, so the call does nothing.{hint}"
        )
    return errors


def _is_qbox(framework: Optional[str]) -> bool:
    return (framework or "").strip().lower() in ("qbox", "qbx", "qbx_core")


def validate_qbox_file(name: str, content: str) -> "list[str]":
    """Qbox-specific static checks for one Lua file. Each flags a QBCore-ism
    that is wrong under the qbx_core stack. Returns correction strings."""
    errors: "list[str]" = []

    if _QB_CORE_EXPORT_RE.search(content):
        errors.append(
            f"{name} uses the qb-core object (exports['qb-core'] / "
            "GetCoreObject) — Qbox has NO core object. Get players with "
            "exports.qbx_core:GetPlayer(src) and always nil-check the result."
        )
    if _QBCORE_OBJECT_RE.search(content):
        errors.append(
            f"{name} calls QBCore.* — that global does not exist in Qbox. Use "
            "exports.qbx_core:GetPlayer / :AddMoney / :Notify / :GetMetadata, "
            "QBX.PlayerData for local data, and exports.ox_inventory:Items() "
            "instead of QBCore.Shared.Items."
        )
    if _QB_INVENTORY_RE.search(content):
        errors.append(
            f"{name} references qb-inventory — Qbox uses ox_inventory only. "
            "Use exports.ox_inventory exports for all item operations."
        )
    if _QBX_QUOTED_GRADE_RE.search(content):
        errors.append(
            f"{name} compares a job grade to a string literal — the job grade "
            "level is a NUMBER in Qbox (job.grade.level). A string grade name "
            "is a display label, not an authorisation level. Compare against a "
            "numeric grade level, e.g. job.grade.level >= 3."
        )
    return errors


def validate_script_files(
    files: "list[dict]",
    require_fxmanifest: bool = True,
    framework: Optional[str] = None,
    description: str = "",
) -> "list[str]":
    """Run all static checks over parsed output files.

    Returns a list of human-readable failure strings — empty means the output
    passed. Each string doubles as the correction instruction fed back to the
    model on retry, so it states both the problem and the required fix.

    When ``framework`` is Qbox, additional guards flag QBCore idioms that are
    invalid on the qbx_core stack.
    """
    errors: "list[str]" = []
    if not files:
        return ["Output contains no files."]

    errors.extend(validate_generation_contract(files, description))

    qbox = _is_qbox(framework)
    manifest = _find_file(files, "fxmanifest.lua")

    # 1 — game 'gta5'
    if manifest is None:
        if require_fxmanifest:
            errors.append(
                "fxmanifest.lua is missing from the output. Every resource must "
                "start with a complete fxmanifest.lua."
            )
    elif not _GAME_GTA5_RE.search(manifest["content"]):
        found = _GAME_ANY_RE.search(manifest["content"])
        if found:
            errors.append(
                f"fxmanifest.lua declares game '{found.group(1)}' — it must be "
                "game 'gta5' (the value 'gtav' breaks stable FiveM builds)."
            )
        else:
            errors.append(
                "fxmanifest.lua is missing the game 'gta5' declaration."
            )

    for f in files:
        content = f.get("content", "")
        name = f.get("name", "?")

        # 5 — INSTALLATION prose leaked into a code file
        if name.lower().endswith(_CODE_EXTENSIONS) and _INSTALLATION_LINE_RE.search(content):
            errors.append(
                f"{name} contains an INSTALLATION section inside the file body "
                "— installation notes belong AFTER the last file, never inside "
                "one. Remove them from the file content."
            )

        if not _is_lua(f):
            continue

        # Qbox — QBCore-ism guards (only when generating for Qbox)
        if qbox:
            errors.extend(validate_qbox_file(name, content))

        # Money account names — the call form pins the framework, so this
        # runs on every Lua file regardless of the requested framework.
        errors.extend(validate_money_accounts(name, content))

        # 3 — duplicate module-level framework locals
        names = _DUP_LOCAL_RE.findall(content)
        for dup in sorted(set(n for n in names if names.count(n) > 1)):
            errors.append(
                f"{name} declares 'local {dup} = ...' more than once — declare "
                "it exactly once at the top of the file."
            )

        # 3a — reasoning artifacts leaked into the code (CODE HYGIENE)
        for line in find_comment_only_if_blocks(content):
            errors.append(
                f"{name} line {line} has an if-block whose body is only a "
                "comment — an empty guard that narrates a problem instead of "
                "handling it. Restructure so the branch does real work (or "
                "remove it); never ship a comment-only statement block."
            )
        for line in find_reasoning_leak_comments(content):
            errors.append(
                f"{name} line {line} contains a reasoning-leak comment "
                "('is nil here' / 'we stored' / 'capture it before') that "
                "narrates your own thought process. Remove it and restructure "
                "the code so the note is unnecessary — e.g. capture state into "
                "a local BEFORE the call that clears it."
            )

        # 3b — non-atomic balance/quantity decrements (race condition)
        for col in find_non_atomic_decrements(content):
            errors.append(
                f"{name} decrements '{col}' non-atomically (UPDATE ... SET "
                f"{col} = {col} - ? without 'AND {col} >= ?' in the WHERE "
                "clause). Use an atomic conditional UPDATE and check that "
                "affected rows > 0."
            )

        # 3c — reward paid without checking the removal succeeded
        for rm_line, add_line in find_unchecked_remove_then_add(content):
            errors.append(
                f"{name} line {add_line} grants money/items after a Remove "
                f"call on line {rm_line} without checking the removal's "
                "return value — capture it (local removed = ...Remove...) "
                "and return early when false, otherwise racing requests get "
                "paid twice."
            )

    # 4 — every manifest-referenced file exists in the output
    for ref in find_missing_manifest_files(files):
        errors.append(
            f"fxmanifest.lua references '{ref}' but that file is missing "
            "from the output — generate it (or remove the reference)."
        )

    # 4c — files cut off mid-write (truncation). An unterminated string/comment
    # or an unclosed brace never parses; it's the signature of a response that
    # stopped mid-file. Feeds the retry loop like any other error.
    for name, defect in find_incomplete_files(files):
        errors.append(
            f"{name} appears truncated — {defect}. Regenerate the COMPLETE "
            "file from start to finish; do not stop part-way through it."
        )

    # 4b — Qbox: QBX.PlayerData is only populated when the playerdata client
    # module is imported in fxmanifest.lua. Using it without the import means
    # QBX is nil at runtime.
    if qbox and manifest is not None:
        uses_playerdata = any(
            _is_lua(f) and _QBX_PLAYERDATA_RE.search(f.get("content", ""))
            for f in files
        )
        if uses_playerdata and not _QBX_PLAYERDATA_IMPORT_RE.search(manifest["content"]):
            errors.append(
                "A file reads QBX.PlayerData but fxmanifest.lua does not import "
                "'@qbx_core/modules/playerdata.lua' in client_scripts — without "
                "that import QBX is nil on the client. Add it to client_scripts."
            )

    # 6 — NUI quality baseline (only for resources that declare a UI page)
    if manifest is not None and _UI_PAGE_RE.search(manifest["content"]):
        css_files = [f for f in files if f.get("name", "").lower().endswith(".css")]
        for f in css_files:
            if _CURSOR_NONE_RE.search(f.get("content", "")):
                errors.append(
                    f"{f['name']} sets cursor: none — forbidden by the NUI "
                    "QUALITY STANDARDS (breaks cursor interaction). Use "
                    "cursor: pointer on clickable elements instead."
                )
        if css_files and not any(
            "@keyframes" in f.get("content", "") or "transition" in f.get("content", "")
            for f in css_files
        ):
            errors.append(
                "The NUI stylesheet has no @keyframes and no transition "
                "properties — zero animations violates the NUI QUALITY "
                "STANDARDS. Add the panel entrance/exit animation, staggered "
                "list rows, and button hover/active states (see REFERENCE "
                "EXAMPLE NUI-B)."
            )

    return errors
