"""ScriptForge post-generation README builder.

Runs after parsing + validation and derives a README.md from the generated
files themselves — dependencies from the fxmanifest, item names from
inventory calls, money accounts from AddMoney/RemoveMoney, database usage
from oxmysql references, and reviewable keys from config.lua. Pure string
analysis: no model calls, no I/O.

The README is appended to the result's file list so it renders as a normal
file tab in the UI and lands in the ZIP export.
"""

from __future__ import annotations

import re
from typing import Optional

from resource_name import resource_name

# ─── File helpers ─────────────────────────────────────────────────────────────

def _find_file(files: "list[dict]", name: str) -> Optional[dict]:
    name = name.lower()
    for f in files:
        if f.get("name", "").lower() == name:
            return f
    return None


def _lua_files(files: "list[dict]") -> "list[dict]":
    return [f for f in files if f.get("name", "").lower().endswith(".lua")]


def _all_lua_code(files: "list[dict]") -> str:
    return "\n".join(f.get("content", "") for f in _lua_files(files))


# ─── Dependencies (fxmanifest.lua) ───────────────────────────────────────────

# Both the table form and the call form a manifest may use: dependencies { ... }
# and dependencies({ ... }) (esx_core's own manifests), dependency 'x' and dependency('x').
_DEPS_BLOCK_RE = re.compile(r"^\s*dependencies\s*\(?\s*\{(.*?)\}", re.MULTILINE | re.DOTALL)
_DEP_LINE_RE = re.compile(r"^\s*dependency\s*\(?\s*['\"]([^'\"]+)['\"]", re.MULTILINE)
_QUOTED_RE = re.compile(r"['\"]([^'\"]+)['\"]")
# '@ox_lib/init.lua' style imports also pin a dependency even when the
# dependencies block forgot to list it.
_AT_IMPORT_RE = re.compile(r"['\"]@([\w-]+)/")


def _declared_dependencies(manifest_content: str) -> "list[str]":
    names = []
    for block in _DEPS_BLOCK_RE.finditer(manifest_content):
        names.extend(_QUOTED_RE.findall(block.group(1)))
    names.extend(_DEP_LINE_RE.findall(manifest_content))
    return [name.strip() for name in names]


def extract_dependencies(manifest_content: str) -> "list[str]":
    """Resource dependencies only; slash-prefixed entries are runtime constraints."""
    deps: "list[str]" = []
    seen = set()
    names = _declared_dependencies(manifest_content) + _AT_IMPORT_RE.findall(manifest_content)
    for name in names:
        if name and not name.startswith("/") and name.lower() not in seen:
            seen.add(name.lower())
            deps.append(name)
    return deps


def extract_runtime_constraints(manifest_content: str) -> "list[str]":
    return list(dict.fromkeys(
        name for name in _declared_dependencies(manifest_content) if name.startswith("/")
    ))


def _runtime_requirement(constraint: str) -> str:
    kind, _, value = constraint[1:].partition(":")
    if kind == "onesync":
        requirement = "OneSync state awareness must be enabled."
    elif kind == "server" and value:
        requirement = f"FXServer build {value} or newer is required."
    elif kind == "gameBuild" and value:
        requirement = f"The game build must meet the minimum {value} requirement."
    elif kind == "policy" and value:
        requirement = f"The server key must have the {value} policy granted."
    elif kind == "native" and value:
        requirement = f"The server must support native {value}."
    else:
        requirement = "Verify this runtime constraint against your server configuration."
    return f"- `{constraint}`: {requirement}"


# ─── Items ────────────────────────────────────────────────────────────────────

# Item-by-name lookups where the FIRST string argument is the item.
_ITEM_FIRST_ARG_RE = re.compile(
    r"(?:GetItemByName|CreateUseableItem|RegisterUsableItem)"
    r"\s*\(\s*['\"]([\w:-]+)['\"]"
)
# Inventory mutations: QBCore puts the item first, ox_inventory puts the
# source first — allow one optional non-string leading argument.
_ITEM_MUTATION_RE = re.compile(
    r"(?:AddItem|RemoveItem|HasItem|CanCarryItem|GetItemCount)"
    r"\s*\(\s*(?:[\w.\[\]()]+\s*,\s*)?['\"]([\w:-]+)['\"]"
)
# Indirect item refs routed through config values: AddItem(Config.RewardItem, …)
_ITEM_CONFIG_REF_RE = re.compile(
    r"(?:GetItemByName|AddItem|RemoveItem|HasItem|CreateUseableItem|RegisterUsableItem)"
    r"\s*\(\s*(?:[\w.\[\]()]+\s*,\s*)?(Config\.\w+)"
)
# Top-level 'Config.Key = "string"' assignments, used to resolve indirect refs.
_CONFIG_STRING_RE = re.compile(
    r"^\s*(Config\.\w+)\s*=\s*['\"]([^'\"]+)['\"]", re.MULTILINE
)


def _config_string_map(files: "list[dict]") -> "dict[str, str]":
    cfg = _find_file(files, "config.lua")
    if not cfg:
        return {}
    return dict(_CONFIG_STRING_RE.findall(cfg.get("content", "")))


def extract_items(files: "list[dict]") -> "list[str]":
    code = _all_lua_code(files)
    cfg_map = _config_string_map(files)
    items: "list[str]" = []
    seen = set()

    def add(name: str) -> None:
        name = name.strip()
        # A colon in the capture means a table method leaked in — not an item.
        if not name or ":" in name or name.lower() in seen:
            return
        seen.add(name.lower())
        items.append(name)

    for name in _ITEM_FIRST_ARG_RE.findall(code):
        add(name)
    for name in _ITEM_MUTATION_RE.findall(code):
        add(name)
    for ref in _ITEM_CONFIG_REF_RE.findall(code):
        if ref in cfg_map:
            add(cfg_map[ref])
    return items


def _item_definition(name: str) -> str:
    label = name.replace("_", " ").replace("-", " ").title()
    return (
        f"['{name}'] = {{name = '{name}', label = '{label}', weight = 100, "
        f"type = 'item', image = '{name}.png', unique = false, useable = true, "
        f"shouldClose = true, combinable = nil, description = '{label}'}},"
    )


# ─── Money accounts ───────────────────────────────────────────────────────────

_MONEY_ACCOUNT_RE = re.compile(
    r"(?:AddMoney|RemoveMoney|GetMoney|addAccountMoney|removeAccountMoney|getAccount)"
    r"\s*\(\s*['\"](\w+)['\"]"
)

# Accounts that exist out of the box; anything else needs framework config.
_STANDARD_ACCOUNTS = {
    "QBCore": {"cash", "bank", "crypto"},
    "ESX": {"money", "bank"},
}


def extract_money_accounts(files: "list[dict]") -> "list[str]":
    code = _all_lua_code(files)
    accounts: "list[str]" = []
    seen = set()
    for name in _MONEY_ACCOUNT_RE.findall(code):
        if name.lower() not in seen:
            seen.add(name.lower())
            accounts.append(name)
    return accounts


# ─── Database ─────────────────────────────────────────────────────────────────

_DB_USAGE_RE = re.compile(r"\bMySQL\.|exports\.oxmysql|exports\[['\"]oxmysql['\"]\]")
# CREATE TABLE statements embedded in Lua strings or .sql files.
_CREATE_TABLE_START_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?\w+`?\s*\(",
    re.IGNORECASE,
)


def _create_statements(sql: str) -> "list[str]":
    """Extract complete table definitions, respecting nested and quoted parentheses."""
    statements = []
    for match in _CREATE_TABLE_START_RE.finditer(sql):
        depth, quote, pos = 1, None, match.end()
        while pos < len(sql):
            char = sql[pos]
            if quote:
                if char == "\\":
                    pos += 2
                    continue
                if char == quote:
                    if pos + 1 < len(sql) and sql[pos + 1] == quote:
                        pos += 2
                        continue
                    quote = None
            elif char in "'\"`":
                quote = char
            elif sql.startswith("/*", pos):
                end = sql.find("*/", pos + 2)
                if end < 0:
                    break
                pos = end + 2
                continue
            elif sql.startswith("--", pos) or char == "#":
                end = sql.find("\n", pos)
                if end < 0:
                    break
                pos = end + 1
                continue
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    end = pos + 1
                    # Keep table options when followed by an SQL terminator.
                    options = re.match(r"\s*(?:ENGINE\b[^;]*;|;)", sql[end:], re.IGNORECASE)
                    if options:
                        end += options.end()
                    statements.append(sql[match.start():end].strip())
                    break
            pos += 1
    return statements


_SQL_TABLE_REF_RE = re.compile(
    r"(?:FROM|INTO|UPDATE)\s+`?(\w+)`?", re.IGNORECASE
)
_SQL_VERB_RE = re.compile(r"\b(?:SELECT|INSERT|UPDATE|DELETE)\b", re.IGNORECASE)


def extract_database_info(files: "list[dict]", deps: "list[str]") -> "dict":
    """Returns {uses_db, sql_files, create_statements, tables}."""
    code = _all_lua_code(files)
    sql_files = [f["name"] for f in files if f.get("name", "").lower().endswith(".sql")]
    uses_db = bool(
        sql_files
        or _DB_USAGE_RE.search(code)
        or any(d.lower() == "oxmysql" for d in deps)
    )

    create_statements: "list[str]" = []
    for f in files:
        if f.get("name", "").lower().endswith(".sql"):
            create_statements.extend(
                s.strip() for s in _create_statements(f.get("content", ""))
            )
    if not create_statements:
        # Parse SQL inside Lua strings, not the enclosing function call: its
        # closing parenthesis must never complete a truncated CREATE TABLE.
        literals = re.finditer(
            r"\[(=*)\[(.*?)\]\1\]|'((?:\\.|[^'\\])*)'|\"((?:\\.|[^\"\\])*)\"",
            code, re.DOTALL,
        )
        for literal in literals:
            sql = literal.group(2)
            if sql is None:
                sql = literal.group(3) if literal.group(3) is not None else literal.group(4)
                sql = re.sub(r"\\(['\"\\])", r"\1", sql)
            create_statements.extend(_create_statements(sql))

    tables: "list[str]" = []
    seen = set()
    for chunk in re.findall(r"['\"]([^'\"]*)['\"]|\[\[(.*?)\]\]", code, re.DOTALL):
        sql = chunk[0] or chunk[1]
        if not _SQL_VERB_RE.search(sql):
            continue
        for t in _SQL_TABLE_REF_RE.findall(sql):
            if t.lower() not in seen:
                seen.add(t.lower())
                tables.append(t)

    return {
        "uses_db": uses_db,
        "sql_files": sql_files,
        "create_statements": create_statements,
        "tables": tables,
    }


# ─── Config keys ──────────────────────────────────────────────────────────────

_CONFIG_ENTRY_RE = re.compile(
    r"^\s*(Config\.\w+)\s*=\s*(.+?)\s*$", re.MULTILINE
)
_MAX_CONFIG_ENTRIES = 15


def extract_config_entries(files: "list[dict]") -> "list[tuple[str, str, str]]":
    """Top-level Config.* assignments as (key, value, trailing comment)."""
    cfg = _find_file(files, "config.lua")
    if not cfg:
        return []
    entries: "list[tuple[str, str, str]]" = []
    for key, rest in _CONFIG_ENTRY_RE.findall(cfg.get("content", "")):
        comment = ""
        value = rest
        if "--" in rest:
            value, comment = rest.split("--", 1)
            value, comment = value.strip(), comment.strip()
        if value.startswith("{") and "}" not in value:
            value = "{ … }"  # multi-line table — show a placeholder
        value = value.rstrip(",").strip()
        entries.append((key, value, comment))
        if len(entries) >= _MAX_CONFIG_ENTRIES:
            break
    return entries


# ─── README assembly ──────────────────────────────────────────────────────────

_README_MAX_FINDINGS = 15
_SEVERITY_ORDER = ("critical", "high", "medium", "low")


def _md(text) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


def render_verification(verification: Optional[dict]) -> "list[str]":
    """README lines for a verify_pipeline report: per-stage results and the
    findings by severity. Empty when there is no report (older generations)."""
    if not verification or not verification.get("stages"):
        return []
    counts = verification.get("counts") or {}
    lines = [
        "## Verification",
        "",
        "RP Forge checked this resource automatically before delivery: a Lua 5.4 compile "
        "check and lint, FiveM security rules, manifest/framework checks and — when the "
        "server is configured for it — a headless FXServer boot. These are automated "
        "static checks: they catch known mistake patterns, they do not prove the script "
        "is secure. Review the findings below before going live.",
        "",
        "| Stage | Result | Notes |",
        "|-------|--------|-------|",
    ]
    for stage in verification["stages"]:
        note = stage.get("note") or ""
        if stage.get("tools"):
            note = ", ".join(stage["tools"]) + (f"; {note}" if note else "")
        lines.append(f"| {_md(stage.get('label'))} | {_md(stage.get('status'))} | {_md(note)} |")
    lines += ["", "Findings by severity: " + " · ".join(
        f"{sev} **{counts.get(sev, 0)}**" for sev in _SEVERITY_ORDER), ""]
    findings = verification.get("findings") or []
    shown = [f for f in findings if f.get("severity") != "low"][:_README_MAX_FINDINGS]
    if shown:
        lines += ["### Findings", ""]
        for f in shown:
            where = f"`{f['file']}`" if f.get("file") else "resource"
            if f.get("line"):
                where += f" line {f['line']}"
            source = f" ([source]({f['source']}))" if f.get("source") else ""
            lines.append(f"- **{f['severity']}** {where} — `{f['rule']}`: {_md(f.get('message'))} "
                         f"Fix: {_md(f.get('fix'))}{source}")
        lines.append("")
    hidden = (verification.get("findings_total") or len(findings)) - len(shown)
    if hidden > 0:
        lines += [f"{hidden} more finding(s) (mostly low-severity lint) are listed in RP Forge.", ""]
    if verification.get("retried"):
        first = (verification.get("first_attempt") or {}).get("counts") or {}
        lines += ["The first draft was sent back once for correction (it had "
                  + ", ".join(f"{first.get(s, 0)} {s}" for s in _SEVERITY_ORDER) + ").", ""]
    return lines


# Code a conversion must have rewritten. One of these in keep_files was not in
# the upload, so it still targets the source framework.
_CODE_EXTENSIONS = (".lua", ".js", ".html", ".css")


def build_readme(
    files: "list[dict]",
    framework: str,
    title: str,
    installation_notes: str = "",
    verification: Optional[dict] = None,
    keep_files: "Optional[list[str]]" = None,
) -> str:
    manifest = _find_file(files, "fxmanifest.lua")
    deps = extract_dependencies(manifest["content"]) if manifest else []
    constraints = extract_runtime_constraints(manifest["content"]) if manifest else []
    items = extract_items(files)
    accounts = extract_money_accounts(files)
    db = extract_database_info(files, deps)
    config_entries = extract_config_entries(files)
    # The same name the chat zip folder and Deploy to Server use (the
    # manifest's own declared name when it is a safe one), so `ensure` names
    # the folder the user actually has.
    slug = resource_name(title, files)
    standard = _STANDARD_ACCOUNTS.get(framework, _STANDARD_ACCOUNTS["QBCore"])

    lines: "list[str]" = [
        f"# {title or 'Generated Resource'}",
        "",
        f"A {framework} FiveM resource generated by RP Forge ScriptForge.",
        "",
        "## Dependencies",
        "",
    ]

    if deps:
        lines.append("Make sure these resources are installed and started **before** this one:")
        lines.append("")
        lines.extend(f"- `{d}`" for d in deps)
    else:
        lines.append("No external resource dependencies declared in `fxmanifest.lua`.")
    lines.append("")

    if constraints:
        lines += ["## Server Requirements", "",
                  "Check these runtime requirements before starting the resource:", ""]
        lines.extend(_runtime_requirement(constraint) for constraint in constraints)
        lines.append("")

    if items:
        if framework == "QBCore":
            lines += [
                "## Required Items",
                "",
                "This script references the following items. Add any that don't already",
                "exist to `qb-core/shared/items.lua` (adjust label/weight/image to taste):",
                "",
                "```lua",
            ]
            lines.extend(_item_definition(i) for i in items)
            lines += ["```", ""]
        elif framework == "ESX":
            lines += [
                "## Required Items",
                "",
                "This script references the following items. Register any that don't",
                "already exist in your `items` database table:",
                "",
                "```sql",
            ]
            lines.extend(
                f"INSERT INTO `items` (`name`, `label`, `weight`) VALUES "
                f"('{i}', '{i.replace('_', ' ').title()}', 100);"
                for i in items
            )
            lines += ["```", ""]
        else:
            lines += [
                "## Required Items",
                "",
                "This script references the following item names — make sure your",
                "inventory system knows them:",
                "",
            ]
            lines.extend(f"- `{i}`" for i in items)
            lines.append("")

    if accounts:
        lines += ["## Money Accounts", ""]
        lines.append("Accounts used by this script: " + ", ".join(f"`{a}`" for a in accounts))
        non_standard = [a for a in accounts if a.lower() not in standard]
        if non_standard:
            lines.append("")
            for a in non_standard:
                lines.append(
                    f"> ⚠️ `{a}` is not a standard {framework} account/money type — add it to "
                    f"your {'QBCore money config (`qb-core/config.lua`)' if framework == 'QBCore' else 'framework account configuration'} "
                    "before starting the resource."
                )
        lines.append("")

    if db["uses_db"]:
        lines += ["## Database Setup", ""]
        lines.append("This resource uses **oxmysql** — it must be installed and started first.")
        lines.append("")
        if db["sql_files"]:
            for name in db["sql_files"]:
                lines.append(f"Run the included `{name}` against your server database before first start.")
            lines.append("")
        if db["create_statements"] and not db["sql_files"]:
            lines.append("Run this SQL against your server database before first start:")
            lines += ["", "```sql"]
            for stmt in db["create_statements"]:
                lines.append(stmt if stmt.endswith(";") else stmt + ";")
            lines += ["```", ""]
        if not db["sql_files"] and not db["create_statements"] and db["tables"]:
            lines.append(
                "Queries reference the following table(s) — make sure they exist: "
                + ", ".join(f"`{t}`" for t in db["tables"])
            )
            lines.append("")

    if config_entries:
        lines += [
            "## Configuration",
            "",
            "Review these values in `config.lua` before going live:",
            "",
            "| Key | Default | Notes |",
            "|-----|---------|-------|",
        ]
        for key, value, comment in config_entries:
            value = value.replace("|", "\\|")
            comment = comment.replace("|", "\\|")
            lines.append(f"| `{key}` | `{value}` | {comment} |")
        lines.append("")

    if keep_files:
        # A conversion's manifest still declares files the upload never carried
        # (only source files are uploaded): without them the resource starts
        # with broken images/sounds, so say so before the install steps.
        lines += [
            "## Files From Your Original Resource",
            "",
            "`fxmanifest.lua` declares these files, but they were not part of the upload, so this",
            "download does not include them. Copy them over from your original resource folder:",
            "",
        ]
        lines.extend(f"- `{p}`" for p in keep_files)
        unconverted = [p for p in keep_files if p.lower().endswith(_CODE_EXTENSIONS)]
        if unconverted:
            lines.append("")
            lines.extend(f"> ⚠️ `{p}` is code that was not converted (it was not in the upload) — "
                         "convert it too before starting the resource." for p in unconverted)
        lines.append("")

    lines += [
        "## Installation",
        "",
        f"1. Drop this folder into your server's `resources/` directory (e.g. `resources/{slug}/`).",
    ]
    if deps:
        lines.append(
            "2. Make sure the dependencies above are started before this resource in `server.cfg`."
        )
        step = 3
    else:
        step = 2
    lines.append(f"{step}. Add `ensure {slug}` to your `server.cfg`.")
    if db["uses_db"]:
        step += 1
        lines.append(f"{step}. Apply the database setup above.")
    step += 1
    lines.append(f"{step}. Review `config.lua`, then restart the server (or `refresh` + `ensure {slug}`).")

    if installation_notes:
        lines += ["", "## Notes from the Generator", "", installation_notes.strip()]

    verification_lines = render_verification(verification)
    if verification_lines:
        lines += [""] + verification_lines

    lines.append("")
    return "\n".join(lines)


def build_readme_file(
    files: "list[dict]",
    framework: str,
    title: str,
    installation_notes: str = "",
    verification: Optional[dict] = None,
    keep_files: "Optional[list[str]]" = None,
) -> Optional[dict]:
    """README.md as a result-file dict, or None when the output already has one."""
    if not files or _find_file(files, "readme.md") is not None:
        return None
    return {
        "name": "README.md",
        "language": "markdown",
        "content": build_readme(files, framework, title, installation_notes, verification, keep_files),
    }


# ─── Fix my script: RPFORGE_FIX.md ────────────────────────────────────────────

FIX_NOTES_NAME = "RPFORGE_FIX.md"
_FIX_ERROR_LINES = 25


def build_fix_notes(
    title: str,
    framework: str,
    summary: dict,
    changes: "list[dict]",
    error_text: str = "",
    verification: Optional[dict] = None,
    unchanged_count: int = 0,
    other_files_count: int = 0,
) -> dict:
    """The notes a fixed resource carries (RPFORGE_FIX.md at its root): the
    error, what was wrong, what changed, the per-file diffs and the automated
    checks. Never README.md — a fixed resource may have its own."""
    lines: "list[str]" = [
        f"# {title or 'Fixed resource'}",
        "",
        f"Fixed by RP Forge ScriptForge (Fix my script) — a {framework} resource.",
        "",
    ]
    error = [line.rstrip() for line in (error_text or "").strip().splitlines()]
    if error:
        lines += ["## The error", "", "```"] + error[:_FIX_ERROR_LINES]
        if len(error) > _FIX_ERROR_LINES:
            lines.append(f"… ({len(error) - _FIX_ERROR_LINES} more lines)")
        lines += ["```", ""]
    for heading, key in (("What was wrong", "wrong"), ("What I changed", "changed")):
        items = (summary or {}).get(key) or []
        if items:
            lines += [f"## {heading}", ""] + [f"- {_md(item)}" for item in items] + [""]
    kept = []
    if unchanged_count:
        kept.append(f"{unchanged_count} other code file{'s' if unchanged_count != 1 else ''}")
    if other_files_count:
        kept.append(f"{other_files_count} asset/data file{'s' if other_files_count != 1 else ''}")
    lines += ["## Changed files", ""]
    for c in changes:
        lines.append(f"- `{c['name']}` — {c.get('status', 'modified')}, +{c.get('added', 0)} / -{c.get('removed', 0)} lines")
    if kept:
        lines += ["", "Everything else is exactly as you uploaded it (" + " and ".join(kept) + ")."]
    lines += ["", "## How to apply", "",
              "Replace the resource folder on your server with this one (or copy the changed files over the "
              "old ones), then restart it — `ensure` it again or restart the server.", ""]
    for c in changes:
        if c.get("diff"):
            lines += [f"### `{c['name']}`", "", "```diff", c["diff"], "```", ""]
    lines += render_verification(verification)
    return {"name": FIX_NOTES_NAME, "language": "markdown", "content": "\n".join(lines).rstrip() + "\n"}
