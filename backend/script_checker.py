"""The free, public FiveM Script Checker (2026-11-09): deterministic checks
over a resource a visitor pastes or uploads at /fivem-script-checker.

No model is called and nothing of the submission is kept — the page is a
marketing tool that must cost nothing and be trusted, so a false positive is
worse than a miss. That rules the catalog: every rule here is a fact about
FiveM (the manifest grammar, the Lua sandbox, SetNuiFocus) decided from the
files alone, with a positive and a negative test each in
tests/test_script_checker.py. The heuristic rules of the paid verification
(security_scan's taint analysis, the NUI contract that needs tree-sitter)
stay out on purpose.

Built on the repo's own readers: lua_ast's tokenizer (comments dropped,
strings single tokens) and parser, lua_lint's Lua 5.4 compile check,
security_scan's Manifest and manifest-stage rules, fix_input's framework
detection. Pure — no I/O, nothing executed.

The three backdoor rules (2026-11-10: manifest-hidden-script,
backdoor-remote-code, backdoor-hidden-loader) are facts of the same kind —
downloaded text reaches load() or eval(), a name decodes to `eval`, an entry
sits a thousand spaces to the right — and live in backdoor_scan.py. They are
not the paid pipeline's taint analysis: what cannot be decided is not
reported.

Adding a rule: an entry in RULES (id, severity, title, why, fix — one line
each), a `_rule_<name>` function returning findings through `finding()`,
its call in `check()`, a `Rule…Test` class with `test_fires` and
`test_quiet` in the test suite (RulePairTest refuses a rule without both),
and its copy in frontend-react/src/lib/checkerRules.ts (CatalogTest keeps
the ids equal).
"""
from __future__ import annotations

import posixpath
import re
from typing import Iterable, Optional

import backdoor_scan
import fix_input
import lua_ast
import lua_lint
import manifest_scan
import security_scan
import zip_extract
from lua_ast import final_name, walk

CODE_EXTENSIONS = frozenset({"lua", "js", "json", "html", "css", "cfg"})
MAX_FILES = 50
MAX_ZIP_BYTES = 2_000_000
MAX_DECLARED_BYTES = 10_000_000
MAX_TOTAL_BYTES = 2_000_000
MAX_FILE_BYTES = 1_000_000
MAX_PATH_CHARS = 300

ZIP_LIMITS = zip_extract.Limits(
    max_zip_bytes=MAX_ZIP_BYTES, max_entries=MAX_FILES, max_files=MAX_FILES,
    max_file_bytes=MAX_FILE_BYTES, max_total_bytes=MAX_TOTAL_BYTES,
    max_declared_bytes=MAX_DECLARED_BYTES, extensions=CODE_EXTENSIONS,
)

_MANIFEST_DOCS = "https://docs.fivem.net/docs/scripting-reference/resource-manifest/resource-manifest/"

# id -> severity, title, why (one line), fix (one line). The page lists them
# in this order; the admin panel counts them by id. Severities: "error" (the
# resource or a part of it does not work), "warning" (worth a look), "note"
# (shown in a collapsed "Minor notes" section and not counted in the summary:
# style and hygiene that official resources themselves do not follow — a
# clean official resource must read "No issues found by these checks").
RULES: "dict[str, dict]" = {
    "manifest-fx-version-missing": {
        "severity": "error",
        "title": "fxmanifest.lua has no fx_version",
        "why": "FXServer refuses to load a resource whose manifest does not declare an fx_version.",
        "fix": "Add fx_version 'cerulean' at the top of fxmanifest.lua.",
    },
    "manifest-game-missing": {
        "severity": "error",
        "title": "fxmanifest.lua has no game",
        "why": "A manifest with fx_version but no game line is incomplete and the resource does not start.",
        "fix": "Add game 'gta5' to fxmanifest.lua.",
    },
    "manifest-game-invalid": {
        "severity": "error",
        "title": "game is not gta5, rdr3 or common (for example 'gtav')",
        "why": "'gtav' is not a game FXServer knows, so the resource never loads on a FiveM server.",
        "fix": "Use game 'gta5' for FiveM.",
    },
    "manifest-file-missing": {
        "severity": "error",
        "title": "A file named in fxmanifest.lua is not in the resource",
        "why": "A script or file the manifest lists but the folder does not have fails to load, and a missing NUI file leaves the page blank.",
        "fix": "Add the file, or remove the entry from fxmanifest.lua.",
    },
    "manifest-pattern-matches-nothing": {
        "severity": "warning",
        "title": "A pattern in fxmanifest.lua matches no file",
        "why": "FXServer loads nothing for a pattern that matches no file and says nothing about it, so a typo in a folder name goes unnoticed.",
        "fix": "Check the folder and file names the pattern spells, or remove it.",
    },
    "manifest-ui-asset-not-listed": {
        "severity": "error",
        "title": "A NUI page or asset is not listed in files { }",
        "why": "The game serves only what files { } lists: a script, stylesheet or image the page references but the manifest does not list fails to load.",
        "fix": "List every file the NUI page uses in files { }, or use a pattern such as 'html/**'.",
    },
    "manifest-hidden-script": {
        "severity": "error",
        "title": "A script entry hidden in fxmanifest.lua",
        "why": "An entry pushed far to the right with spaces, or a script whose name starts with a dot, is out of view in an editor and a file browser; FXServer loads it all the same.",
        "fix": "Open the file the entry names. Unless you put it there yourself, delete the entry and the file, and compare the manifest with the original download.",
    },
    "backdoor-remote-code": {
        "severity": "error",
        "title": "Code downloaded at runtime is run",
        "why": "A script that downloads text and runs it with load() or eval() hands the server to whoever controls that address: this is how backdoors in leaked and tampered resources work.",
        "fix": "Delete the line. If the resource has run on a live server, change the database password, the keys in server.cfg and the webhook URLs it could read, and check the other resources for the same line.",
    },
    "backdoor-hidden-loader": {
        "severity": "error",
        "title": "load, eval or a web address hidden in encoded text",
        "why": "Working code has no reason to spell load, PerformHttpRequest, eval or a web address as escape codes or an encoded string; hiding them keeps a backdoor out of a search of the code.",
        "fix": "Delete the hidden code and the manifest entry that loads it, then look for the same lines in the other resources of that server.",
    },
    "lua-syntax-error": {
        "severity": "error",
        "title": "A Lua file does not compile",
        "why": "FXServer compiles every script when the resource starts; one syntax error stops the whole resource.",
        "fix": "Fix the line the Lua 5.4 compiler points at.",
    },
    "lua-restricted-library": {
        "severity": "error",
        "title": "io.* in a client script",
        "why": "The game client has no io library, so a client or shared script that reaches io errors at that line. (The server has a restricted io.)",
        "fix": "Keep file access on the server: LoadResourceFile and SaveResourceFile for the resource's own files, json for data.",
    },
    "lua-package-library": {
        "severity": "warning",
        "title": "package.* used",
        "why": "FXServer builds from before the built-in module loader have no package library, so the resource needs a recent build or its own loader.",
        "fix": "Use ox_lib's lib.require (with '@ox_lib/init.lua'), or say in the README which FXServer build the resource needs.",
    },
    "lua-duplicate-framework-local": {
        "severity": "note",
        "title": "local QBCore / ESX declared twice in one file",
        "why": "The second declaration shadows the first, which hides mistakes in how the framework object was obtained.",
        "fix": "Declare the framework object once at the top of the file.",
    },
    "nui-input-without-focus": {
        "severity": "error",
        "title": "A NUI text field without SetNuiFocus(true, true)",
        "why": "Without keyboard and cursor focus the field cannot be typed into — keys go to the game.",
        "fix": "Call SetNuiFocus(true, true) when the panel opens and SetNuiFocus(false, false) when it closes.",
    },
    "save-resource-file-other-resource": {
        "severity": "error",
        "title": "SaveResourceFile writes into another resource",
        "why": "The sandbox lets a resource write only its own folder unless server.cfg grants add_filesystem_permission for that exact resource.",
        "fix": "Write to SaveResourceFile(GetCurrentResourceName(), 'data/file.json', ...).",
    },
    "filesystem-permission-at-runtime": {
        "severity": "error",
        "title": "add_filesystem_permission run from a script",
        "why": "That command works only in server.cfg before the server finishes starting; at runtime it fails.",
        "fix": "Put the add_filesystem_permission line in server.cfg, or write inside the resource's own folder instead.",
    },
    "framework-mixed": {
        "severity": "warning",
        "title": "ESX and QBCore calls in one resource",
        "why": "A server runs one framework; code that calls both usually has one half that never works.",
        "fix": "Keep one framework's API, or add a bridge that picks it at runtime (Config.Framework or GetResourceState).",
    },
    "framework-wrong-export": {
        "severity": "error",
        "title": "A core export that does not exist",
        "why": "exports['es_extended']:GetCoreObject() and exports['qb-core']:getSharedObject() are not real; the call errors when the script starts.",
        "fix": "ESX: exports['es_extended']:getSharedObject(). QBCore: exports['qb-core']:GetCoreObject(). Qbox: exports.qbx_core.",
    },
    "manifest-missing-import": {
        "severity": "error",
        "title": "lib or MySQL used without its import",
        "why": "ox_lib's lib and oxmysql's MySQL are globals only after their init file is loaded through the manifest; otherwise the first call is a nil error.",
        "fix": "Add '@ox_lib/init.lua' to shared_scripts, or '@oxmysql/lib/MySQL.lua' to server_scripts.",
    },
    "manifest-undeclared-dependency": {
        "severity": "note",
        "title": "An export of a resource not listed in dependencies",
        "why": "Without the dependency the server may start this resource first, and the export is not there yet.",
        "fix": "Add the resource to dependencies, or check GetResourceState before using it.",
    },
}

# severities of the security_scan rules this checker reports
_REUSED = {
    "manifest-game-invalid": "error",
    "framework-wrong-export": "error",
    "manifest-missing-import": "error",
    "manifest-undeclared-dependency": "note",
}

SEVERITIES = ("error", "warning", "note")
_SEVERITY_RANK = {sev: i for i, sev in enumerate(SEVERITIES)}


class CheckInputError(ValueError):
    """A submission refused before any check runs. The message is user-facing."""


def finding(rule: str, file: Optional[str], line: Optional[int], message: str) -> dict:
    r = RULES[rule]
    return {"rule": rule, "severity": r["severity"], "file": file, "line": line,
            "message": message, "fix": r["fix"]}


# ─── input ───────────────────────────────────────────────────────────────────

def _ext(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def _clean_name(name: str) -> str:
    name = (name or "").strip().replace("\\", "/")
    while name.startswith("./"):
        name = name[2:]
    return name


def validate_paste(files: "list[dict]") -> "list[dict]":
    """The pasted files, names cleaned, or CheckInputError with the reason:
    a path that leaves the folder, a non-code extension, too many files, a
    file or the total over the caps, the same name twice."""
    if not files:
        raise CheckInputError("Add at least one file.")
    if len(files) > MAX_FILES:
        raise CheckInputError(f"That is {len(files)} files; the checker takes up to {MAX_FILES}.")
    out: "list[dict]" = []
    seen: "set[str]" = set()
    total = 0
    for f in files:
        name = _clean_name(f.get("name") or "")
        if not name or len(name) > MAX_PATH_CHARS or not zip_extract._is_safe_member_name(name) or name.endswith("/"):
            raise CheckInputError(f"'{name or '?'}' is not a file path inside the resource folder.")
        if _ext(name) not in CODE_EXTENSIONS:
            raise CheckInputError(
                f"'{name}' is not a code file. The checker reads {', '.join('.' + e for e in sorted(CODE_EXTENSIONS))}.")
        if name.lower() in seen:
            raise CheckInputError(f"'{name}' is listed twice.")
        seen.add(name.lower())
        content = f.get("content") or ""
        size = len(content.encode("utf-8", "replace"))
        if size > MAX_FILE_BYTES:
            raise CheckInputError(f"'{name}' is over {MAX_FILE_BYTES // 1_000_000} MB; the checker reads files up to that size.")
        total += size
        if total > MAX_TOTAL_BYTES:
            raise CheckInputError(f"The files add up to more than {MAX_TOTAL_BYTES // 1_000_000} MB of code.")
        out.append({"name": name, "content": content})
    return out


# ─── manifest ────────────────────────────────────────────────────────────────

_FX_VERSION_RE = re.compile(r"^[ \t]*fx_version\s*(?:\(\s*)?['\"]", re.MULTILINE)
# Directives whose arguments are paths in this resource, with the match start
# (for the line) and the quoted values.
_PATH_DIRECTIVE_HEAD = manifest_scan.head_pattern(
    r"client_scripts?|server_scripts?|shared_scripts?|files?|ui_page")
_QUOTED_RE = re.compile(r"['\"]([^'\"]+)['\"]")
_GLOB_CHARS = ("*", "?", "[")
# A UI that is built from source before release: a GitHub clone of ox_lib or
# ox_inventory has no web/build folder, their release zips do.
_BUILD_FOLDERS = frozenset({"build", "dist"})
BUILT_UI_HINT = "This looks like a built UI. Build it first or use the release zip."


def _built_ui(path: str) -> bool:
    return any(part.lower() in _BUILD_FOLDERS for part in path.split("/")[:-1])


def _manifest_file(files: "list[dict]") -> Optional[dict]:
    return next((f for f in files if f["name"].lower() == "fxmanifest.lua"), None)


def _path_directives(content: str) -> "list[tuple[str, str, int]]":
    """[(directive, path, line)] for every resource-local path the manifest
    names, '@other/…' imports left out, leading './' dropped."""
    out = []
    for m in manifest_scan.directives(_PATH_DIRECTIVE_HEAD, content):
        line = m.line
        for raw in _QUOTED_RE.findall(m.value):
            path = _clean_name(raw)
            if not path or path.startswith("@"):
                continue
            out.append((m.name, path, line))
    return out


def _glob_regex(pattern: str) -> "re.Pattern[str]":
    """FXServer's manifest globs: `*` and `?` stay inside one folder, `**`
    crosses folders and `**/` also matches no folder at all — esx_skin's
    'web/dist/**/*' covers web/dist/index.html."""
    out = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z", re.IGNORECASE)


def _matches(pattern: str, name: str) -> bool:
    if any(c in pattern for c in _GLOB_CHARS):
        return _glob_regex(pattern).match(name) is not None
    return pattern.lower() == name.lower()


def _rule_manifest_basics(manifest: dict) -> "list[dict]":
    content = manifest["content"]
    if not _FX_VERSION_RE.search(content):
        return [finding("manifest-fx-version-missing", "fxmanifest.lua", None,
                        "fxmanifest.lua has no fx_version line, so FXServer will not load the resource.")]
    if not security_scan.Manifest(content).games:
        return [finding("manifest-game-missing", "fxmanifest.lua", None,
                        "fxmanifest.lua has no game line; FiveM resources need game 'gta5'.")]
    return []


def _rule_manifest_files(manifest: dict, all_names: "Iterable[str]") -> "list[dict]":
    names = [_clean_name(n) for n in all_names]
    out = []
    seen = set()
    for directive, path, line in _path_directives(manifest["content"]):
        if path in seen:
            continue
        seen.add(path)
        if directive == "ui_page" and _is_remote(path):
            continue
        if any(_matches(path, n) for n in names):
            continue
        hint = f" {BUILT_UI_HINT}" if directive in ("ui_page", "files", "file") and _built_ui(path) else ""
        if any(c in path for c in _GLOB_CHARS):
            out.append(finding("manifest-pattern-matches-nothing", "fxmanifest.lua", line,
                               f"{directive} names '{path}' but that matches no file.{hint}"))
        else:
            out.append(finding("manifest-file-missing", "fxmanifest.lua", line,
                               f"{directive} names '{path}' but that is not in the resource.{hint}"))
    return out


_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
# The tags whose file the page needs to work: scripts, stylesheets, images.
# A plain src/href attribute — not a framework binding (`:src`, `v-bind:src`),
# which a script fills in at runtime; a <link> only when it is a stylesheet
# (a Vite template's favicon `<link rel="icon" href="/vite.svg">` is not).
_HTML_TAG_RE = re.compile(r"<(script|link|img)\b[^>]*>", re.IGNORECASE | re.DOTALL)
_HTML_SRC_RE = re.compile(r"(?<=\s)(?:src|href)\s*=\s*['\"]([^'\"]+)['\"]", re.IGNORECASE)
_STYLESHEET_RE = re.compile(r"\brel\s*=\s*['\"]?stylesheet\b", re.IGNORECASE)


def _rule_hidden_script(manifest: dict) -> "list[dict]":
    return [finding("manifest-hidden-script", manifest["name"], e["line"], e["message"])
            for e in backdoor_scan.hidden_manifest_entries(manifest["content"])]


def _page_refs(html: str) -> "list[str]":
    refs = []
    for m in _HTML_TAG_RE.finditer(html):
        tag = m.group(0)
        if m.group(1).lower() == "link" and not _STYLESHEET_RE.search(tag):
            continue
        src = _HTML_SRC_RE.search(tag)
        if src:
            refs.append(src.group(1))
    return refs


def _is_remote(path: str) -> bool:
    return bool(_SCHEME_RE.match(path)) or path.startswith("//")


def _rule_ui_assets(manifest: dict, files: "list[dict]") -> "list[dict]":
    m = security_scan.Manifest(manifest["content"])
    if not m.ui_page:
        return []
    ui_page = _clean_name(m.ui_page)
    if _is_remote(ui_page):
        return []
    listed = [path for directive, path, _ in _path_directives(manifest["content"]) if directive in ("files", "file")]
    covered = lambda path: any(_matches(p, path) for p in listed)  # noqa: E731
    out = []
    if not covered(ui_page):
        out.append(finding("manifest-ui-asset-not-listed", "fxmanifest.lua", None,
                           f"ui_page '{ui_page}' is not listed in files {{ }}."))
    page = next((f for f in files if f["name"].lower() == ui_page.lower()), None)
    if page is None:
        return out
    base = posixpath.dirname(ui_page)
    seen = set()
    for ref in _page_refs(page["content"]):
        ref = ref.strip().split("#", 1)[0].split("?", 1)[0]
        if not ref or _is_remote(ref) or "{" in ref or "$" in ref or "." not in posixpath.basename(ref):
            continue   # a template placeholder, or no file extension: not a static asset
        path = posixpath.normpath(posixpath.join(base, ref)) if not ref.startswith("/") else ref.lstrip("/")
        if path.startswith("..") or path in seen:
            continue
        seen.add(path)
        if not covered(path):
            out.append(finding("manifest-ui-asset-not-listed", "fxmanifest.lua", None,
                               f"'{path}' is used by {ui_page} but is not listed in files {{ }}."))
    return out


# ─── Lua ─────────────────────────────────────────────────────────────────────

def _lua_sources(files: "list[dict]") -> "list[dict]":
    return [f for f in files if _ext(f["name"]) == "lua" and f["name"].lower() != "fxmanifest.lua"]


def _tokens(content: str) -> "Optional[list[lua_ast.Token]]":
    try:
        return lua_ast.tokenize(content)
    except lua_ast.LuaSyntaxError:
        return None


COMMENT_HINT = "If // is meant as a comment, use -- instead."


def _floor_division_on(content: str, line: Optional[int]) -> bool:
    """Whether `line` holds a `//` the tokenizer read as floor division (after
    an operand): a trailing `// comment` the way C would write it."""
    if line is None:
        return False
    tokens = _tokens(content)
    if tokens is None:
        text = content.split("\n")[line - 1] if 0 < line <= content.count("\n") + 1 else ""
        return "//" in text and "://" not in text
    return any(t.type == "op" and t.value == "//" and t.line == line for t in tokens)


def _rule_syntax(files: "list[dict]") -> "list[dict]":
    out = []
    sources = _lua_sources(files)
    by_name = {f["name"]: f["content"] for f in sources}
    for f in lua_lint.lua_syntax(sources)["findings"]:
        message = f["message"]
        if _floor_division_on(by_name.get(f["file"], ""), f["line"]):
            message += f" {COMMENT_HINT}"
        out.append(finding("lua-syntax-error", f["file"], f["line"], message))
    return out


def _declared_names(tokens: "list[lua_ast.Token]") -> "set[str]":
    """Names a file declares as locals, function parameters or loop
    variables — a `local io` is this file's own table, not the library."""
    names: "set[str]" = set()
    i = 0
    n = len(tokens)
    while i < n:
        t = tokens[i]
        if t.type == "kw" and t.value in ("local", "for"):
            j = i + 1
            if j < n and tokens[j].type == "kw" and tokens[j].value == "function":
                i = j   # `local function f(io)`: the function branch reads the name and the params
                continue
            else:
                while j < n and tokens[j].type == "name":
                    names.add(tokens[j].value)
                    j += 1
                    if j < n and tokens[j].type == "op" and tokens[j].value == "<":   # local x <const>
                        j += 3
                    if j < n and tokens[j].type == "op" and tokens[j].value == ",":
                        j += 1
                    else:
                        break
            i = j
            continue
        if t.type == "kw" and t.value == "function":
            j = i + 1
            while j < n and not (tokens[j].type == "op" and tokens[j].value == "("):
                if tokens[j].type == "name" and tokens[j - 1] is t:
                    names.add(tokens[j].value)   # local function NAME
                j += 1
            j += 1
            while j < n and not (tokens[j].type == "op" and tokens[j].value == ")"):
                if tokens[j].type == "name":
                    names.add(tokens[j].value)
                j += 1
            i = j
            continue
        i += 1
    return names


def _library_uses(tokens: "list[lua_ast.Token]", library: str) -> "list[tuple[int, str]]":
    """(line, member) for every `library.member` / `library:member` call on the
    library global — not a member of something else (obj.io), not a local or
    parameter of that name."""
    if library in _declared_names(tokens):
        return []
    out = []
    for i, t in enumerate(tokens):
        if t.type != "name" or t.value != library:
            continue
        prev = tokens[i - 1] if i else None
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        if prev is not None and prev.type == "op" and prev.value in (".", ":", "?."):
            continue
        if nxt is None or nxt.type != "op" or nxt.value not in (".", ":", "?."):
            continue
        member = tokens[i + 2].value if i + 2 < len(tokens) and tokens[i + 2].type == "name" else "*"
        out.append((t.line, member))
    return out


def _rule_restricted_library(lua: "list[_Parsed]") -> "list[dict]":
    """io on the client. The server has a restricted io (ox_lib's own
    getFilesInDirectory calls io.readdir there); the game client has none."""
    out = []
    for p in lua:
        if not (p.client_side and p.role_known):
            continue
        tokens = _tokens(p.content)
        if tokens is None:
            continue
        for line, member in _library_uses(tokens, "io"):
            where = "a shared script, which the client runs too" if p.role == "shared" else "a client script"
            out.append(finding("lua-restricted-library", p.name, line,
                               f"io.{member} in {where}: the game client has no io library."))
    return out


def _rule_package_library(lua: "list[_Parsed]") -> "list[dict]":
    out = []
    if "package" in _defined_globals(lua):
        return out   # the resource brings its own (ox_lib's require.lua)
    for p in lua:
        tokens = _tokens(p.content)
        if tokens is None:
            continue
        for line, member in _library_uses(tokens, "package"):
            out.append(finding("lua-package-library", p.name, line,
                               f"package.{member} needs an FXServer build with the built-in module loader."))
    return out


_DUP_LOCAL_RE = re.compile(r"^local\s+(QBCore|ESX|Framework)\s*=", re.MULTILINE)


def _rule_duplicate_local(files: "list[dict]") -> "list[dict]":
    out = []
    for f in _lua_sources(files):
        seen: "dict[str, int]" = {}
        for m in _DUP_LOCAL_RE.finditer(f["content"]):
            name = m.group(1)
            line = f["content"].count("\n", 0, m.start()) + 1
            if name in seen:
                out.append(finding("lua-duplicate-framework-local", f["name"], line,
                                   f"local {name} is declared again here (first on line {seen[name]})."))
            else:
                seen[name] = line
    return out


class _Parsed:
    """A Lua file with its role and AST (None when it does not parse).
    `role_known`: the manifest said so, or the name says client/server; a
    file the manifest does not place and whose name says nothing is a guess."""

    def __init__(self, f: dict, role: str, role_known: bool = True):
        self.name = f["name"]
        self.content = f["content"]
        self.role = role
        self.role_known = role_known
        self.ast = None
        try:
            self.ast = lua_ast.parse(self.content)
        except (lua_ast.LuaSyntaxError, RecursionError):
            pass

    @property
    def client_side(self) -> bool:
        return self.role in ("client", "shared")


def _parsed(files: "list[dict]", manifest: Optional[dict]) -> "list[_Parsed]":
    m = security_scan.Manifest(manifest["content"]) if manifest else None
    out = []
    for f in _lua_sources(files):
        role = m.role_of(f["name"]) if m else None
        if role is None:
            guess = security_scan._guess_role(f["name"])
            out.append(_Parsed(f, guess, role_known=guess != "shared"))
        else:
            out.append(_Parsed(f, role))
    return out


def _defined_globals(lua: "list[_Parsed]") -> "set[str]":
    """Globals the resource assigns itself (`package = {…}`, `_ENV.lib = …`)."""
    names: "set[str]" = set()
    for p in lua:
        if p.ast is None:
            continue
        for n in walk(p.ast):
            if n.kind != "Assign":
                continue
            for t in n.targets:
                if t.kind == "Name":
                    names.add(t.name)
                elif t.kind == "Index" and t.obj.kind == "Name" and t.obj.name == "_ENV" and t.key.kind == "String":
                    names.add(t.key.value)
    return names


def _rule_nui_focus(files: "list[dict]", lua: "list[_Parsed]", notes: "list[str]") -> "list[dict]":
    inputs = []
    for f in files:
        if _ext(f["name"]) in ("html", "htm"):
            m = security_scan._TEXT_INPUT_RE.search(f["content"])
            if m:
                inputs.append((f["name"], f["content"].count("\n", 0, m.start()) + 1))
    if not inputs:
        return []
    client = [p for p in lua if p.client_side]
    if not client:
        notes.append(f"{inputs[0][0]} has a text field, but no client script was included, "
                     "so the SetNuiFocus check was skipped.")
        return []
    if any(p.ast is None for p in client):
        return []   # a client script that does not compile is reported on its own; focus cannot be judged
    calls = [n for p in client for n in walk(p.ast)
             if n.kind == "Call" and final_name(n) == "SetNuiFocus" and n.args]
    kind = lambda e: e.kind if e is not None else "Nil"  # noqa: E731
    full = any(kind(c.args[0]) == "True" and len(c.args) > 1 and kind(c.args[1]) == "True" for c in calls)
    dynamic = any(kind(c.args[0]) not in ("True", "False", "Nil")
                  or (len(c.args) > 1 and kind(c.args[1]) not in ("True", "False", "Nil")) for c in calls)
    if full or dynamic:
        return []
    keyboard = any(kind(c.args[0]) == "True" for c in calls)
    name, line = inputs[0]
    if keyboard:
        msg = "The page has a text field but the client only calls SetNuiFocus(true, false): keys arrive, there is no cursor to click into it."
    else:
        msg = "The page has a text field but no client script calls SetNuiFocus(true, true), so typing goes to the game."
    return [finding("nui-input-without-focus", name, line, msg)]


def _rule_save_resource_file(lua: "list[_Parsed]", resource_name: Optional[str]) -> "list[dict]":
    if not resource_name:
        return []
    out = []
    for p in lua:
        if p.ast is None:
            continue
        for n in walk(p.ast):
            if n.kind == "Call" and final_name(n) == "SaveResourceFile" and n.args and n.args[0].kind == "String":
                target = n.args[0].value
                if target.lower() != resource_name.lower():
                    out.append(finding("save-resource-file-other-resource", p.name, n.line,
                                       f"SaveResourceFile writes into '{target}', not this resource ('{resource_name}')."))
    return out


def _rule_filesystem_permission(lua: "list[_Parsed]") -> "list[dict]":
    out = []
    for p in lua:
        if p.ast is None:
            continue
        for n in walk(p.ast):
            if n.kind == "Call" and final_name(n) == "ExecuteCommand" and n.args:
                if any(s.kind == "String" and "add_filesystem_permission" in s.value for s in walk(n.args[0])):
                    out.append(finding("filesystem-permission-at-runtime", p.name, n.line,
                                       "ExecuteCommand runs add_filesystem_permission, which only works in server.cfg at boot."))
    return out


def _rule_backdoors(files: "list[dict]", lua: "list[_Parsed]") -> "list[dict]":
    """Downloaded text that is run, and a loader's names hidden in encoded
    text (backdoor_scan), in every Lua and JavaScript file whatever its role:
    a loader is one wherever the manifest puts it."""
    out = []
    for p in lua:
        for f in backdoor_scan.lua_remote_code(p.name, p.content, p.ast):
            out.append(finding("backdoor-remote-code", f["file"], f["line"], f["message"]))
        for f in backdoor_scan.lua_hidden_loader(p.name, p.content):
            out.append(finding("backdoor-hidden-loader", f["file"], f["line"], f["message"]))
    for f in files:
        if _ext(f["name"]) != "js":
            continue
        for hit in backdoor_scan.js_remote_code(f["name"], f["content"]):
            out.append(finding("backdoor-remote-code", hit["file"], hit["line"], hit["message"]))
        for hit in backdoor_scan.js_hidden_loader(f["name"], f["content"]):
            out.append(finding("backdoor-hidden-loader", hit["file"], hit["line"], hit["message"]))
    return out


def _framework_kinds(tokens: "list[lua_ast.Token]") -> "set[str]":
    """Which frameworks' APIs a file uses: 'esx', 'qbcore', 'qbox'."""
    kinds: "set[str]" = set()
    for i, t in enumerate(tokens):
        prev = tokens[i - 1] if i else None
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        member_of_other = prev is not None and prev.type == "op" and prev.value in (".", ":")
        followed = nxt is not None and nxt.type == "op" and nxt.value in (".", ":")
        if t.type == "name" and followed and not member_of_other:
            kind = {"ESX": "esx", "QBCore": "qbcore", "QBX": "qbox"}.get(t.value)
            if kind:
                kinds.add(kind)
        if t.type in ("str", "name") and i >= 2 and tokens[i - 2].type == "name" and tokens[i - 2].value == "exports" \
                and tokens[i - 1].type == "op" and tokens[i - 1].value in ("[", "."):
            kind = {"es_extended": "esx", "qb-core": "qbcore", "qbx_core": "qbox"}.get(t.value)
            if kind:
                kinds.add(kind)
        if t.type == "str" and t.value == "esx:getSharedObject":
            kinds.add("esx")
    return kinds


MULTI_FRAMEWORK = "Multi-framework"


def detect_framework(files: "list[dict]") -> "tuple[str, str]":
    """(label, why). The manifest decides when it names a framework; else a
    resource with per-framework bridge files (ox_inventory's modules/bridge/
    esx|qbx, ox_target's client/framework/*.lua) or a runtime pick between
    two frameworks is "Multi-framework"; else the code's most-used API, else
    Standalone (fix_input.detect_framework)."""
    manifest = _manifest_file(files)
    if manifest is not None and any(p.search(manifest["content"]) for _, p in fix_input._MANIFEST_SIGNALS):
        return fix_input.detect_framework(files)
    kinds: "dict[str, str]" = {}      # kind -> first file
    bridge_files: "list[str]" = []
    runtime_pick = False
    for f in _lua_sources(files):
        tokens = _tokens(f["content"])
        if tokens is None:
            continue
        found = _framework_kinds(tokens)
        for kind in sorted(found):
            kinds.setdefault(kind, f["name"])
        if found and _in_bridge_folder(f["name"]):
            bridge_files.append(f["name"])
        if found and _has_bridge(tokens):
            runtime_pick = True
    if len(kinds) >= 2 and (len(bridge_files) >= 2 or runtime_pick):
        if len(bridge_files) >= 2:
            return MULTI_FRAMEWORK, "per-framework files: " + ", ".join(bridge_files[:4])
        return MULTI_FRAMEWORK, "the code picks the framework at runtime"
    return fix_input.detect_framework(files)


def _framework_signals(tokens: "list[lua_ast.Token]") -> "dict[str, int]":
    """First line of each framework's API in a file: 'esx' for ESX. /
    exports['es_extended'] / esx:getSharedObject, 'qb' for QBCore. /
    exports['qb-core'] / QBX. / exports.qbx_core."""
    seen: "dict[str, int]" = {}

    def after_exports(i: int) -> bool:
        # exports['x'] — the string two tokens after `exports`; exports.x — the name right after.
        if i >= 2 and tokens[i - 1].type == "op" and tokens[i - 1].value == "[" \
                and tokens[i - 2].type == "name" and tokens[i - 2].value == "exports":
            return True
        return i >= 2 and tokens[i - 1].type == "op" and tokens[i - 1].value == "." \
            and tokens[i - 2].type == "name" and tokens[i - 2].value == "exports"

    for i, t in enumerate(tokens):
        prev = tokens[i - 1] if i else None
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        member_of_other = prev is not None and prev.type == "op" and prev.value in (".", ":")
        followed = nxt is not None and nxt.type == "op" and nxt.value in (".", ":")
        if t.type == "name" and followed and not member_of_other:
            fw = {"ESX": "esx", "QBCore": "qb", "QBX": "qb"}.get(t.value)
            if fw:
                seen.setdefault(fw, t.line)
        if t.type == "str" and after_exports(i):
            fw = {"es_extended": "esx", "qb-core": "qb", "qbx_core": "qb"}.get(t.value)
            if fw:
                seen.setdefault(fw, t.line)
        if t.type == "str" and t.value == "esx:getSharedObject":
            seen.setdefault("esx", t.line)
        if t.type == "name" and t.value == "qbx_core" and after_exports(i):
            seen.setdefault("qb", t.line)
    return seen


_BRIDGE_FOLDERS = frozenset({"framework", "frameworks", "bridge", "bridges", "compat", "adapters"})


def _in_bridge_folder(name: str) -> bool:
    return any(part.lower() in _BRIDGE_FOLDERS for part in name.split("/")[:-1])


# Config keys that name the framework a multi-framework resource runs on:
# Config.Framework, and Config.Core / Config['Core'] as commercial resources
# spell it (docs/script-pack-study.md).
_FRAMEWORK_CONFIG_KEYS = frozenset({"framework", "core"})


def _has_bridge(tokens: "list[lua_ast.Token]") -> bool:
    for i, t in enumerate(tokens):
        if t.type == "name" and t.value in ("GetResourceState", "checkDependency"):
            return True   # picks the framework at runtime (ox_lib's lib.checkDependency too)
        if t.type == "name" and t.value == "Config" and i + 2 < len(tokens) and tokens[i + 1].type == "op":
            key = tokens[i + 2]
            dotted = tokens[i + 1].value == "." and key.type == "name"
            indexed = tokens[i + 1].value == "[" and key.type == "str"
            if (dotted or indexed) and isinstance(key.value, str) and key.value.lower() in _FRAMEWORK_CONFIG_KEYS:
                return True
    return False


def _rule_framework_mixed(files: "list[dict]") -> "list[dict]":
    esx = qb = None
    for f in _lua_sources(files):
        tokens = _tokens(f["content"])
        if tokens is None:
            continue
        if _has_bridge(tokens):
            return []
        signals = _framework_signals(tokens)
        if "esx" in signals and esx is None:
            esx = (f["name"], signals["esx"])
        if "qb" in signals and qb is None:
            qb = (f["name"], signals["qb"])
    if not esx or not qb:
        return []
    if esx[0] != qb[0] and (_in_bridge_folder(esx[0]) or _in_bridge_folder(qb[0])):
        return []   # one file per framework under framework/ or bridge/: a bridge, loaded by choice
    return [finding("framework-mixed", esx[0], esx[1],
                    f"ESX API ({esx[0]}:{esx[1]}) and QBCore/Qbox API ({qb[0]}:{qb[1]}) are used in the same resource.")]


def _reused_findings(files: "list[dict]", resource_name: Optional[str]) -> "list[dict]":
    out = []
    for f in security_scan.manifest_findings(files, resource_name):
        if f["rule"] in _REUSED:
            out.append(finding(f["rule"], f["file"], f["line"], f["message"]))
    return out


# ─── the check ───────────────────────────────────────────────────────────────

def check(files: "list[dict]", *, all_names: "Optional[Iterable[str]]" = None,
          resource_name: Optional[str] = None) -> dict:
    """Every rule over the code files. `all_names` is every file the upload
    carried (zip mode) — what the manifest's file entries are compared with;
    None (paste mode) skips that rule. `resource_name` is the zip's root
    folder when known, else the manifest's `name`."""
    files = [{"name": _clean_name(f.get("name") or ""), "content": f.get("content") or ""} for f in files or []]
    notes: "list[str]" = []
    findings: "list[dict]" = []
    manifest = _manifest_file(files)
    if manifest is None:
        notes.append("No fxmanifest.lua was included, so the manifest checks were skipped.")
    else:
        basics = _rule_manifest_basics(manifest)
        findings.extend(basics)
        if all_names is not None:
            findings.extend(_rule_manifest_files(manifest, all_names))
        findings.extend(_rule_ui_assets(manifest, files))
        findings.extend(_rule_hidden_script(manifest))
        if not resource_name:
            resource_name = security_scan.Manifest(manifest["content"]).name   # SaveResourceFile's "own" name
    lua = _parsed(files, manifest)
    findings.extend(_rule_syntax(files))
    findings.extend(_rule_restricted_library(lua))
    findings.extend(_rule_package_library(lua))
    findings.extend(_rule_duplicate_local(files))
    findings.extend(_rule_nui_focus(files, lua, notes))
    findings.extend(_rule_save_resource_file(lua, resource_name))
    findings.extend(_rule_filesystem_permission(lua))
    findings.extend(_rule_backdoors(files, lua))
    findings.extend(_rule_framework_mixed(files))
    findings.extend(_reused_findings(files, resource_name))

    def order(f: dict):
        file = (f["file"] or "").lower()
        return (_SEVERITY_RANK[f["severity"]], file != "fxmanifest.lua", file, f["line"] or 0, f["rule"])
    findings.sort(key=order)
    framework, why = detect_framework(files)
    return {
        "framework": framework,
        "framework_reason": why,
        "errors": sum(1 for f in findings if f["severity"] == "error"),
        "warnings": sum(1 for f in findings if f["severity"] == "warning"),
        "minor": sum(1 for f in findings if f["severity"] == "note"),
        "findings": findings,
        "checked": [f["name"] for f in files],
        "notes": notes,
    }
