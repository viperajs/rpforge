"""Lint stage of the generation verification pipeline.

Three tools, each used only where it is authoritative:

  * The real Lua 5.4 compiler (lupa's embedded Lua) compiles every .lua file
    after lua_ast.to_lua54() rewrites FiveM's CfxLua extensions (backtick
    hashes, `+=`, `?.` ...) to plain Lua. Compile only — load() is never
    called on the result, so no generated code runs. A compile error means the
    resource cannot start, so it is the one lint result that is *blocking*.
    Without lupa installed the pure-Python lua_ast parser stands in, and its
    verdict is reported but never blocks (it is not the reference grammar).
  * selene (optional, `SELENE_PATH` or `selene` on PATH) for real lints:
    unused/shadowed variables, duplicate table keys, unbalanced assignments,
    if/else with identical branches ... Fed the same CfxLua-free source;
    its parse errors are ignored (the compiler owns syntax).
  * `node --check` (optional) for NUI JavaScript syntax.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from typing import Optional

import lua_ast

try:  # Lua 5.4 inside Python; compile-only use.
    from lupa import lua54 as _lupa54
except Exception:  # pragma: no cover - exercised when lupa is absent
    _lupa54 = None

_LUA_MANUAL = "https://www.lua.org/manual/5.4/manual.html#9"
_SELENE_DOCS = "https://kampfkarren.github.io/selene/lints/index.html"
_NODE_DOCS = "https://nodejs.org/api/cli.html#-c---check"

_SELENE_TIMEOUT = 30
_NODE_TIMEOUT = 15
_MAX_SELENE_FINDINGS = 40

# Selene lints that only make sense with a complete standard library or that
# fight FiveM's global-heavy style. Everything else keeps selene's default level.
_SELENE_CONFIG = """std = "fivem"

[lints]
undefined_variable = "allow"
unscoped_variables = "allow"
global_usage = "allow"
incorrect_standard_library_use = "allow"
multiple_statements = "allow"
mixed_table = "allow"
"""
# base lua51 + lua_versions lua54: selene 0.31 drops lua_versions when the base
# is lua53, so the parser would silently fall back to Lua 5.1.
_SELENE_STD = """---
base: lua51
name: fivem
lua_versions:
  - lua54
"""

_lua_lock = threading.Lock()


def _finding(rule: str, severity: str, file: str, line: Optional[int], message: str,
             fix: str, source: str, blocking: bool = False) -> dict:
    return {"rule": rule, "severity": severity, "stage": "lint", "file": file, "line": line,
            "message": message, "fix": fix, "source": source, "blocking": blocking}


def _lua_files(files: "list[dict]") -> "list[dict]":
    return [f for f in files or [] if (f.get("name") or "").lower().endswith(".lua")]


def _compile_with_lua(chunks: "list[tuple[str, str]]") -> "list[tuple[str, Optional[str]]]":
    """[(name, error or None)] from Lua 5.4's own compiler. One runtime per
    batch; register_eval/builtins off so Lua code could not reach Python even
    if it ran (it does not: only load() is called, never its result)."""
    with _lua_lock:
        rt = _lupa54.LuaRuntime(register_eval=False, register_builtins=False,
                                unpack_returned_tuples=True)
        check = rt.eval(
            "function(src, name) local f, err = load(src, '=' .. name, 't', {}) "
            "if f then return true, nil end return false, err end")
        out = []
        for name, src in chunks:
            ok, err = check(src, name)
            out.append((name, None if ok else str(err)))
        return out


_LUA_ERR_LINE = re.compile(r"^[^:]*:(\d+):\s*(.*)$", re.S)


_FIX_FIVEM = ("Fix the syntax so the file compiles — FiveM refuses to start a resource whose "
              "scripts do not parse.")
_FIX_PLAIN = ("Fix the syntax so the file compiles — the server runs plain Lua 5.4 and does not start a "
              "resource whose scripts do not parse.")


def lua_syntax(files: "list[dict]", plain: bool = False) -> dict:
    """Compile every .lua file. Returns {tool, authoritative, findings}.
    `plain`: for a server that runs Lua 5.4 as it is (SixM), where FiveM's
    extensions do not compile either."""
    findings: "list[dict]" = []
    fix = _FIX_PLAIN if plain else _FIX_FIVEM
    lua = _lua_files(files)
    if _lupa54 is not None:
        chunks = []
        for f in lua:
            if plain:
                chunks.append((f["name"], f.get("content") or ""))
                continue
            try:
                chunks.append((f["name"], lua_ast.to_lua54(f.get("content") or "")))
            except lua_ast.LuaSyntaxError as e:
                # A token Lua's own lexer rejects too ('!', '?', an unfinished
                # string): the rewrite needs whole tokens, so report it here.
                findings.append(_finding(
                    "lua-syntax-error", "high", f["name"], e.line,
                    f"Lua 5.4 compile error: {e.message}", fix, _LUA_MANUAL, blocking=True))
        for name, err in _compile_with_lua(chunks):
            if err:
                m = _LUA_ERR_LINE.match(err)
                line = int(m.group(1)) if m else None
                detail = m.group(2) if m else err
                findings.append(_finding(
                    "lua-syntax-error", "high", name, line,
                    f"Lua 5.4 compile error: {detail}", fix, _LUA_MANUAL, blocking=True))
        return {"tool": "Lua 5.4 compiler (lupa)", "authoritative": True, "findings": findings}
    for f in lua:
        try:
            lua_ast.parse(f.get("content") or "")
        except lua_ast.LuaSyntaxError as e:
            findings.append(_finding(
                "lua-syntax-error", "high", f["name"], e.line, f"Lua syntax error: {e.message}",
                "Fix the syntax so the file compiles.", _LUA_MANUAL, blocking=False))
    return {"tool": "built-in Lua 5.4 parser (lupa not installed)", "authoritative": False,
            "findings": findings}


def _selene_bin() -> Optional[str]:
    path = os.getenv("SELENE_PATH")
    if path and os.path.isfile(path) and os.access(path, os.X_OK):
        return path
    return shutil.which("selene")


def _safe_rel(name: str) -> Optional[str]:
    """A resource-relative path that stays inside the temp dir."""
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." or ":" in p for p in parts):
        return None
    return os.path.join(*parts)


def selene_lints(files: "list[dict]") -> dict:
    """Run selene if installed. Returns {status, tool, note, findings}."""
    binary = _selene_bin()
    if not binary:
        return {"status": "skipped", "tool": None, "findings": [],
                "note": "selene lint rules are not available on this server"}
    lua = _lua_files(files)
    if not lua:
        return {"status": "skipped", "tool": "selene", "findings": [], "note": "no Lua files"}
    findings: "list[dict]" = []
    skipped_files = []
    with tempfile.TemporaryDirectory(prefix="rpforge-selene-") as tmp:
        with open(os.path.join(tmp, "selene.toml"), "w", encoding="utf-8") as fh:
            fh.write(_SELENE_CONFIG)
        with open(os.path.join(tmp, "fivem.yml"), "w", encoding="utf-8") as fh:
            fh.write(_SELENE_STD)
        rels = []
        for f in lua:
            rel = _safe_rel(f["name"])
            if rel is None:
                continue
            try:
                src = lua_ast.to_lua54(f.get("content") or "")
            except lua_ast.LuaSyntaxError:
                skipped_files.append(f["name"])
                continue
            full = os.path.join(tmp, "src", rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(src)
            rels.append(os.path.join("src", rel))
        if not rels:
            return {"status": "skipped", "tool": "selene", "findings": [],
                    "note": "no Lua file could be prepared for selene"}
        try:
            proc = subprocess.run([binary, "--display-style", "json2", "--no-summary", *rels],
                                  cwd=tmp, capture_output=True, text=True, timeout=_SELENE_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"status": "skipped", "tool": "selene", "findings": [],
                    "note": f"selene could not run ({type(e).__name__})"}
        if "panicked" in (proc.stderr or ""):
            return {"status": "skipped", "tool": "selene", "findings": [],
                    "note": "selene crashed on this input; lint rules skipped"}
        version = _selene_version(binary)
        for raw_line in (proc.stdout or "").splitlines():
            try:
                item = json.loads(raw_line)
            except ValueError:
                continue
            if item.get("type") != "Diagnostic" or item.get("code") == "parse_error":
                continue
            label = item.get("primary_label") or {}
            filename = (label.get("filename") or "").replace("\\", "/")
            if filename.startswith("src/"):
                filename = filename[4:]
            span = label.get("span") or {}
            line = span.get("start_line")
            sev = "medium" if item.get("severity") == "Error" else "low"
            code = item.get("code") or "lint"
            findings.append(_finding(
                f"selene:{code}", sev, filename, (line + 1) if isinstance(line, int) else None,
                f"{code}: {item.get('message')}",
                "See the selene lint documentation for this code.", _SELENE_DOCS))
    total = len(findings)
    findings = findings[:_MAX_SELENE_FINDINGS]
    note = ""
    if total > len(findings):
        note = f"{total - len(findings)} more selene findings not shown"
    if skipped_files:
        note = (note + "; " if note else "") + f"not linted: {', '.join(skipped_files)}"
    return {"status": "ran", "tool": version, "findings": findings, "note": note}


_selene_version_cache: "dict[str, str]" = {}


def _selene_version(binary: str) -> str:
    if binary not in _selene_version_cache:
        try:
            out = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=10).stdout
            _selene_version_cache[binary] = (out or "selene").strip()
        except (OSError, subprocess.TimeoutExpired):
            _selene_version_cache[binary] = "selene"
    return _selene_version_cache[binary]


_MODULE_SYNTAX = re.compile(r"^[ \t]*(?:import\s.+\sfrom\s|import\s*['\"]|export\s)", re.M)


def js_syntax(files: "list[dict]", page: str = "NUI") -> dict:
    """`node --check` every NUI .js file when Node is available. `page`: what
    the platform calls its web pages."""
    node = shutil.which("node")
    js = [f for f in files or [] if (f.get("name") or "").lower().endswith(".js")]
    if not js:
        return {"status": "skipped", "tool": None, "findings": [], "note": "no JavaScript files"}
    if not node:
        return {"status": "skipped", "tool": None, "findings": [],
                "note": f"{page} JavaScript syntax not checked on this server"}
    findings = []
    with tempfile.TemporaryDirectory(prefix="rpforge-js-") as tmp:
        for i, f in enumerate(js):
            content = f.get("content") or ""
            ext = ".mjs" if _MODULE_SYNTAX.search(content) else ".js"
            path = os.path.join(tmp, f"f{i}{ext}")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
            try:
                proc = subprocess.run([node, "--check", path], capture_output=True, text=True,
                                      timeout=_NODE_TIMEOUT)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if proc.returncode != 0:
                err = proc.stderr or proc.stdout or ""
                m = re.search(re.escape(os.path.basename(path)) + r":(\d+)", err)
                reason = next((l.strip() for l in err.splitlines() if "Error" in l), "syntax error")
                findings.append(_finding(
                    "js-syntax-error", "high", f["name"], int(m.group(1)) if m else None,
                    f"{page} JavaScript does not parse: {reason}",
                    f"Fix the syntax — a {page} script that fails to parse leaves the UI dead.", _NODE_DOCS))
    return {"status": "ran", "tool": "node --check", "findings": findings, "note": ""}


def json_validity(files: "list[dict]") -> "list[dict]":
    out = []
    for f in files or []:
        if (f.get("name") or "").lower().endswith(".json"):
            try:
                json.loads(f.get("content") or "")
            except ValueError as e:
                out.append(_finding("json-invalid", "medium", f["name"], getattr(e, "lineno", None),
                                    f"Invalid JSON: {e}", "Emit valid JSON.",
                                    "https://www.json.org/json-en.html"))
    return out


def run_lint(files: "list[dict]", sixm: bool = False) -> dict:
    """The whole lint stage: {status, tools, note, findings}. `sixm`: a GTA VI
    (SixM) resource — plain Lua 5.4, pages instead of NUI."""
    syntax = lua_syntax(files, plain=sixm)
    selene = selene_lints(files)
    js = js_syntax(files, "page" if sixm else "NUI")
    findings = syntax["findings"] + selene["findings"] + js["findings"] + json_validity(files)
    tools = [syntax["tool"]] + [t for t in (selene.get("tool"), js.get("tool")) if t]
    notes = [n for n in (selene.get("note"), js.get("note")) if n]
    return {"tools": tools, "note": "; ".join(notes), "findings": findings,
            "authoritative_syntax": syntax["authoritative"],
            "selene": selene["status"]}
