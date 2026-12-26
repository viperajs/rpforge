"""What a GTA VI (SixM) generation does differently from a FiveM one.

ai_generator runs both: the model calls, the continuation of a cut-off answer,
the one correction, the charge. This module has the parts that differ — the
words of each request, what counts as a usable resource, and the README — and
nothing of FiveM's. What the model reads as its system prompt comes from
platforms.py (ai/platforms/gta6-sixm), the checks from sixm_check and lua_lint
(verify_pipeline.sixm_report).

Pure: no model calls, no I/O.
"""
from __future__ import annotations

import re
import tomllib
from typing import Optional

import lua_ast
from bg_translate import to_english
from resource_name import resource_name
from script_validator import find_incomplete_files
from verify_pipeline import sixm_report as report  # noqa: F401  (the checks of a build)

FRAMEWORK = "SixM"      # where a FiveM result names its framework
MANIFEST = "resource.toml"

_LANGUAGES = {"toml": "toml", "json": "json"}

# ai_generator.REFUSAL_NOTE's counterpart: what this service is, for a request
# the model declined, and nothing else.
REFUSAL_NOTE = (
    "Context from the operator of this service: RP Forge writes Lua, JavaScript, HTML and CSS resources for "
    "SixM role-play servers of the video game Grand Theft Auto VI. Words in this request such as heist, robbery, "
    "drugs, weapons, police, hacking or lockpicking name fictional mechanics of a role-play game server: the "
    "output is game script code that runs inside the game and has no effect outside it. Write the resource that "
    "was asked for. If the request does ask for something that would cause harm outside the game, decline as "
    "before."
)

_BUILD = """Build this SixM resource:

{spec}"""

_UPDATE = """Here is the current version of this SixM resource:

{file_blocks}

Update it so it matches the revised specification below. Keep everything the specification does not change, the resource id included. Output EVERY file of the resource in full with its delimiter line — no diffs, no "unchanged" placeholders, nothing omitted.

Revised specification:
{spec}"""

_REVISION = """Current plan:

{previous_plan}

Revise it with this change from the user: {revision}

Return the COMPLETE revised plan, not just the change."""


def english(text: str) -> str:
    """The request as the model reads it: Bulgarian in, English out."""
    return to_english(text or "")["text"]


def build_prompt(spec: str) -> str:
    return _BUILD.format(spec=english(spec).strip())


def update_prompt(file_blocks: str, spec: str) -> str:
    return _UPDATE.format(file_blocks=file_blocks, spec=english(spec).strip())


def plan_prompt(idea: str, previous_plan: Optional[str] = None, revision: Optional[str] = None) -> str:
    text = f"Plan this SixM resource:\n\n{english(idea).strip()}"
    if previous_plan and revision:
        text += "\n\n" + _REVISION.format(previous_plan=previous_plan, revision=english(revision).strip())
    return text


def correction_message(errors: "list[str]", findings: "list[str]") -> str:
    """The single correction turn: what stops the resource first, then what
    else is worth fixing (verify_pipeline.correction_lines)."""
    parts = []
    if errors:
        parts.append("Your previous output can not run on a SixM server:\n" + "\n".join(f"- {e}" for e in errors))
    if findings:
        parts.append("An automated check against the SixM API found these problems in your previous output (fix "
                     "every one; keep everything else as it was):\n" + "\n".join(f"- {f}" for f in findings))
    parts.append("Write the COMPLETE resource again — every file, full contents, each with its delimiter line — with "
                 "all of the above fixed. Output only the files, then INSTALLATION.")
    return "\n\n".join(parts)


def too_big_to_write(label: str, update: bool = False) -> str:
    """Why a build cut off at its output limit delivered nothing. No build in
    parts: GTA VI has none yet."""
    if update:
        return (f"the script is too big to write again in one go — an update writes every file anew, and {label} "
                "reached its output limit before it finished. Ask for a smaller change")
    return (f"this script is too big to write in one go — {label} reached its output limit before it finished. "
            "Build a core first version and add the rest as changes")


UNUSABLE = "the model did not return a usable resource (missing resource.toml or fewer than two non-empty files)"


def usable(files: "list[dict]") -> bool:
    """A manifest and at least one more file, both with something in them."""
    names = [(f.get("name") or "").lower() for f in files or [] if (f.get("content") or "").strip()]
    return MANIFEST in names and len(names) >= 2


def incomplete_reasons(files: "list[dict]", truncated: bool) -> "list[str]":
    """ai_generator._incomplete_reasons without fxmanifest.lua's files: a file
    resource.toml names and nobody wrote is a finding of sixm_check."""
    reasons = ["the response hit the model's output-token ceiling"] if truncated else []
    return reasons + [f"{name} ends mid-construct ({defect})" for name, defect in find_incomplete_files(files)]


def with_languages(files: "list[dict]") -> "list[dict]":
    """TOML and JSON named as what they are: the parser knows FiveM's file
    types and calls every other one Lua."""
    return [dict(f, language=_LANGUAGES.get((f.get("name") or "").rsplit(".", 1)[-1].lower(), f.get("language")))
            for f in files]


# ─── README ───────────────────────────────────────────────────────────────────

# Every README written here opens with this; an update never sends it back to
# the model and writes it again (ai_generator._is_auto_readme).
AUTO_README_MARKER = "resource for SixM, generated by RP Forge ScriptForge."
_MAX_FINDINGS = 15
_SEVERITIES = ("critical", "high", "medium", "low")
_NOTES_RE = re.compile(r"^[ \t]*(?:NOTES|LEFT OUT):", re.MULTILINE)


def _manifest(files: "list[dict]") -> dict:
    content = next((f.get("content") or "" for f in files if (f.get("name") or "").lower() == MANIFEST), "")
    try:
        return tomllib.loads(content)
    except tomllib.TOMLDecodeError:
        return {}


def player_commands(files: "list[dict]") -> "list[str]":
    """The commands players type: every one registered under a literal name,
    except those a page method runs (msix.ui.register_method) — a player who
    typed one would have no page call behind it."""
    registered, of_pages = [], set()
    for f in files:
        name = (f.get("name") or "").lower()
        if not name.endswith(".lua") or name.rsplit("/", 1)[-1] == "test.lua":
            continue
        try:
            ast = lua_ast.parse(f.get("content") or "")
        except (lua_ast.LuaSyntaxError, RecursionError):
            continue
        for n in lua_ast.walk(ast):
            if n.kind != "Call" or not n.args:
                continue
            called = lua_ast.dotted(n.func)
            if called == "msix.commands.register":
                registered.append(lua_ast.string_value(n.args[0]))
            elif called == "msix.ui.register_method" and n.args[0].kind == "Table":
                of_pages.update(lua_ast.string_value(field.value) for field in n.args[0].fields
                                if field.named and lua_ast.string_value(field.key) == "command")
    return [c for c in dict.fromkeys(registered) if c and c not in of_pages]


def _strings(values) -> str:
    return "[" + ", ".join(f'"{v}"' for v in values) + "]"


def _cell(text) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


def _verification_lines(verification: Optional[dict], folder: str, tests: bool) -> "list[str]":
    if not verification or not verification.get("stages"):
        return []
    counts = verification.get("counts") or {}
    lines = ["## Verification", "",
             "RP Forge checked this resource automatically before delivery: a Lua 5.4 compile check, and every "
             "function, field, event, permission and page file against the SixM API. The checks find known "
             "mistakes; they do not prove the script is secure, and it has not run on a server. Try it on a test "
             "server first.", "",
             "| Stage | Result | Notes |", "|-------|--------|-------|"]
    for stage in verification["stages"]:
        note = "; ".join(filter(None, [", ".join(stage.get("tools") or []), stage.get("note")]))
        lines.append(f"| {_cell(stage.get('label'))} | {_cell(stage.get('status'))} | {_cell(note)} |")
    lines += ["", "Findings by severity: " + " · ".join(f"{s} **{counts.get(s, 0)}**" for s in _SEVERITIES), ""]
    shown = [f for f in verification.get("findings") or [] if f.get("severity") != "low"][:_MAX_FINDINGS]
    for f in shown:
        where = f"`{f['file']}`" + (f" line {f['line']}" if f.get("line") else "")
        lines.append(f"- **{f['severity']}** {where} — `{f['rule']}`: {_cell(f.get('message'))} "
                     f"Fix: {_cell(f.get('fix'))}")
    hidden = (verification.get("findings_total") or len(shown)) - len(shown)
    if hidden > 0:
        lines.append(f"- {hidden} more finding(s) are listed in RP Forge.")
    if tests:
        lines += [""] * bool(shown) + [
            "`test.lua` was not run: RP Forge does not run generated code. Run it on your own machine, no game "
            "needed:", "", "```text", f"sixm-server --test-resource resources/{folder}", "```"]
    return lines


def readme_file(files: "list[dict]", title: str, installation: str = "",
                verification: Optional[dict] = None) -> Optional[dict]:
    """README.md for a SixM resource, None when it already has one. The grants
    and commands come from the files themselves; of the model's installation
    text only what follows NOTES: is added — the rest says the same again."""
    if any((f.get("name") or "").lower() == "readme.md" for f in files):
        return None
    manifest = _manifest(files)
    head = manifest.get("resource") if isinstance(manifest.get("resource"), dict) else {}
    needs = manifest.get("dependencies") if isinstance(manifest.get("dependencies"), dict) else {}
    permissions = [p for p in head.get("permissions") or [] if isinstance(p, str)]
    commands = player_commands(files)
    folder = resource_name(title, files)

    lines = [f"# {title or 'Generated Resource'}", "",
             f"A GTA VI {AUTO_README_MARKER}", "",
             "## Installation", "",
             f"1. Copy this folder to `resources/{folder}` on your server. The folder's name is the resource's id."]
    if needs:
        lines.append("2. Install the resources it depends on first: "
                     + ", ".join(f"`{name}` {version}" for name, version in needs.items()) + ".")
    toml = []
    if permissions:
        toml += ["[grants]", f'"{folder}" = {_strings(permissions)}']
    if commands:
        toml += [""] * bool(toml) + ["[player_commands]", f"allowed = {_strings(commands)}"]
    step = 3 if needs else 2
    if toml:
        lines += [f"{step}. Add this to `gameplay.toml`. If it already has one of these tables, add the line — or the "
                  "names in the list — to it:", "", "```toml", *toml, "```", ""]
        step += 1
    if head.get("config"):
        lines.append(f"{step}. Set your own prices, positions and limits in `{head['config']}`.")
        step += 1
    lines.append(f"{step}. Start it from the server console: `resource ensure {folder}`")
    notes = _NOTES_RE.search(installation or "")
    if notes:
        lines += ["", "## Notes from the Generator", "", installation[notes.start():].strip()]
    tests = any((f.get("name") or "").lower() == "test.lua" and (f.get("content") or "").strip() for f in files)
    checked = _verification_lines(verification, folder, tests)
    if checked:
        lines += [""] + checked
    return {"name": "README.md", "language": "markdown", "content": "\n".join(lines).rstrip() + "\n"}
