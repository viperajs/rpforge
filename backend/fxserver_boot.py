"""Optional pipeline stage: boot the generated resource on a real FXServer.

Starts a throw-away FXServer container with the resource plus stub resources
for whatever it depends on (qb-core, es_extended, qbx_core, ox_lib, oxmysql ...),
and reports whether `ensure <resource>` starts it with no console errors.

What this proves: the manifest loads, every server/shared script compiles and
its top-level code runs without errors, dependencies resolve. What it cannot
prove: client scripts (they only run when a player joins), event handlers (no
events fire), anything the stubs fake (the stubs accept every call).

Requirements, all explicit — the stage reports `skipped` with the reason
otherwise, it never guesses:
  RPFORGE_FXSERVER_BOOT=1    opt in (a boot takes ~10-60 s)
  FXSERVER_IMAGE             an FXServer image already pulled locally
                             (e.g. a spritsail/fivem build; never pulled here)
  FXSERVER_LICENSE_KEY       a Cfx.re server key (portal.cfx.re). FXServer
                             exits before loading any resource without one —
                             confirmed 2026-10-03 against build 35945.
  docker                     a reachable daemon.

Safety: the server binds to 127.0.0.1 inside the container, publishes no ports
and is kept off the server list (sv_master1 ""). The container has memory, CPU
and process limits and is removed afterwards. It never touches a live server
or anyone else's resources.

What it does NOT contain: this stage runs model-written server Lua, and the
container has outbound network, because FXServer needs it for Cfx.re's
license check. A generated or converted PerformHttpRequest can therefore reach
whatever the Docker host's network reaches — the host's own services, other
containers, a cloud metadata address. The container also keeps Docker's
default capabilities and a writable filesystem: --cap-drop ALL, --read-only
and --network none have never been tried against an FXServer image (the last
would stop the license check), so they are not passed. Enable the stage only
on a machine with nothing private within reach (a throwaway VM), never beside
the database. It is off in production, and Render has no Docker to run it.
"""

from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from typing import Optional

import manifest_scan
from resource_name import resource_name as _resource_name

_DEFAULT_TIMEOUT = 75
_GRACE_AFTER_START = 4.0
_SOURCE = "https://docs.fivem.net/docs/server-manual/setting-up-a-server-vanilla/"

_STUB_HELPERS = r"""
-- RP Forge verification stub. Accepts any call and any field access so a
-- generated resource's top-level code can load; it implements nothing.
local function permissive()
    local mt = {}
    local t = setmetatable({}, mt)
    mt.__index = function(self, key)
        local v = permissive()
        rawset(self, key, v)
        return v
    end
    mt.__call = function() return permissive() end
    mt.__tostring = function() return 'stub' end
    mt.__concat = function(a, b) return tostring(a) .. tostring(b) end
    mt.__len = function() return 0 end
    for _, op in ipairs({'__add', '__sub', '__mul', '__div', '__mod', '__pow', '__unm', '__idiv'}) do
        mt[op] = function() return 0 end
    end
    mt.__lt = function() return false end
    mt.__le = function() return false end
    return t
end
"""

# Files other resources import with '@resource/path' — the globals they define.
_IMPORT_STUBS = {
    "ox_lib/init.lua": "lib = lib or permissive()\ncache = cache or permissive()\n",
    "oxmysql/lib/mysql.lua": "MySQL = MySQL or permissive()\n",
    "qbx_core/modules/lib.lua": "qbx = qbx or permissive()\n",
    "qbx_core/modules/playerdata.lua": "QBX = QBX or { PlayerData = permissive() }\n",
    "es_extended/imports.lua": "ESX = ESX or permissive()\n",
    "es_extended/locale.lua": "_U = _U or function(s) return s end\n",
}

def _env_flag(name: str) -> bool:
    return (os.getenv(name) or "").strip().lower() in ("1", "true", "yes", "on")


def availability() -> "tuple[bool, str]":
    """(can_run, note). Cheap checks first; never pulls an image. Notes are
    shown to users, so they say what is missing, not which env var sets it
    (RPFORGE_FXSERVER_BOOT, FXSERVER_IMAGE, FXSERVER_LICENSE_KEY — see the
    module docstring)."""
    if not _env_flag("RPFORGE_FXSERVER_BOOT"):
        return False, "not enabled on this server"
    docker = shutil.which("docker")
    if not docker:
        return False, "Docker is not available on this server"
    image = (os.getenv("FXSERVER_IMAGE") or "").strip()
    if not image:
        return False, "no FXServer image configured"
    if not (os.getenv("FXSERVER_LICENSE_KEY") or "").strip():
        return False, ("no Cfx.re license key configured — FXServer will not start "
                       "without one")
    try:
        info = subprocess.run([docker, "info", "--format", "{{.ServerVersion}}"],
                              capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return False, "Docker is not available on this server"
    if info.returncode != 0:
        return False, "Docker is not available on this server"
    try:
        inspect = subprocess.run([docker, "image", "inspect", image], capture_output=True,
                                 text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return False, "the FXServer image is not installed on this server"
    if inspect.returncode != 0:
        return False, "the FXServer image is not installed on this server"
    return True, ""


# ─── server directory ────────────────────────────────────────────────────────

_EXPORT_CALL_RE = re.compile(r"exports\s*(?:\[\s*['\"]([\w-]+)['\"]\s*\]|\.([\w]+))\s*:\s*(\w+)")
_IMPORT_RE = re.compile(r"['\"]@([\w-]+)/([^'\"]+)['\"]")
_DEPS_HEAD = manifest_scan.head_pattern(r"dependenc(?:y|ies)")
_QUOTED_RE = re.compile(r"['\"]([^'\"]+)['\"]")
_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9_.\-\[\]]+$")


def required_stubs(files: "list[dict]") -> "dict[str, dict]":
    """{resource: {"imports": {path,...}, "exports": {name,...}}} for every
    resource the generated one imports, depends on or calls exports of."""
    stubs: "dict[str, dict]" = {}

    def entry(res: str) -> dict:
        return stubs.setdefault(res, {"imports": set(), "exports": set()})

    for f in files:
        content = f.get("content") or ""
        name = (f.get("name") or "").lower()
        if name == "fxmanifest.lua":
            for res, path in _IMPORT_RE.findall(content):
                entry(res)["imports"].add(path)
            for block in manifest_scan.directives(_DEPS_HEAD, content):
                for dep in _QUOTED_RE.findall(block.value):
                    if not dep.startswith("/"):
                        entry(dep)
        elif name.endswith(".lua"):
            for res_a, res_b, fn in _EXPORT_CALL_RE.findall(content):
                entry(res_a or res_b)["exports"].add(fn)
    return stubs


def _write(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)


def _safe_relpath(name: str) -> Optional[str]:
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." or not _SAFE_SEGMENT.match(p) for p in parts):
        return None
    return os.path.join(*parts)


_SHIM_RESOURCE = "rpforge_verify_shim"
_SHIM_LUA = _STUB_HELPERS + r"""
-- Loaded first into the generated resource's own Lua state. Exports from the
-- stubbed resources resolve to a permissive object HERE: an export's return
-- value crossing resources is msgpack-serialised, which would strip the
-- metatable a stub object needs.
local stubbed = STUBBED_RESOURCES
local realExports = exports
exports = setmetatable({}, {
    __index = function(_, resource)
        if stubbed[resource] then return permissive() end
        return realExports[resource]
    end,
    __call = function(_, ...) return realExports(...) end,
})
"""


def prepare_server(files: "list[dict]", slug: str, root: str, license_key: str) -> "list[str]":
    """Write server.cfg, the resource, a shim and dependency stubs under
    `root`. The copied manifest gets one extra first line loading the shim;
    the user's resource is never modified. Returns the stub resource names."""
    stubs_needed = {res: need for res, need in required_stubs(files).items()
                    if res != slug and _SAFE_SEGMENT.match(res)}
    res_dir = os.path.join(root, "resources", "[rpforge]", slug)
    for f in files:
        rel = _safe_relpath(f.get("name") or "")
        if rel is None or (f.get("name") or "").lower() == "readme.md":
            continue
        content = f.get("content") or ""
        if (f.get("name") or "").lower() == "fxmanifest.lua":
            content = f"shared_script '@{_SHIM_RESOURCE}/shim.lua'\n" + content
        _write(os.path.join(res_dir, rel), content)

    stubbed = "{ " + ", ".join(f"['{res}'] = true" for res in sorted(stubs_needed)) + " }"
    shim_dir = os.path.join(root, "resources", "[stubs]", _SHIM_RESOURCE)
    _write(os.path.join(shim_dir, "shim.lua"), _SHIM_LUA.replace("STUBBED_RESOURCES", stubbed))
    _write(os.path.join(shim_dir, "fxmanifest.lua"),
           "fx_version 'cerulean'\ngame 'gta5'\nauthor 'RP Forge verification stub'\n")

    stub_names = []
    for res, need in sorted(stubs_needed.items()):
        stub_dir = os.path.join(root, "resources", "[stubs]", res)
        for path in sorted(need["imports"]):
            rel = _safe_relpath(path)
            if rel is None:
                continue
            body = _IMPORT_STUBS.get(f"{res}/{path}".lower(), "")
            _write(os.path.join(stub_dir, rel), _STUB_HELPERS + body)
        _write(os.path.join(stub_dir, "fxmanifest.lua"),
               "fx_version 'cerulean'\ngame 'gta5'\nauthor 'RP Forge verification stub'\n")
        stub_names.append(res)

    cfg = [
        'endpoint_add_tcp "127.0.0.1:30120"',
        'endpoint_add_udp "127.0.0.1:30120"',
        'sv_hostname "rpforge-verify"',
        "sv_maxclients 1",
        'sv_master1 ""',
        "sv_lan 1",
        f'set sv_licenseKey "{license_key}"',
        "set onesync on",
        f"ensure {_SHIM_RESOURCE}",
    ]
    cfg += [f"ensure {name}" for name in stub_names]
    cfg.append(f"ensure {slug}")
    _write(os.path.join(root, "server.cfg"), "\n".join(cfg) + "\n")
    return stub_names


# ─── console log classification ──────────────────────────────────────────────

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_LICENSE_MISSING = re.compile(r"does not have a license key|sv_licenseKey", re.I)
_LICENSE_BAD = re.compile(r"license key authentication failed|invalid license key|server license key", re.I)
_ERROR_WORDS = re.compile(r"script error|error parsing|failed to load|couldn't start|could not start|"
                          r"could not find dependency|couldn't find|error loading|attempt to|"
                          r"stack traceback|\berror\b", re.I)


def classify_log(lines: "list[str]", slug: str, stubs: "list[str]") -> dict:
    """{state, errors, started} from FXServer console lines."""
    clean = [_ANSI.sub("", l).rstrip() for l in lines]
    name = re.escape(slug) + r"(?![\w-])"   # 'myres' must not match 'myres-2'
    started = any(re.search(rf"Started resource {name}", l) for l in clean)
    if not started and any(_LICENSE_MISSING.search(l) for l in clean):
        return {"state": "license_missing", "errors": [], "started": False}
    if not started and any(_LICENSE_BAD.search(l) for l in clean):
        return {"state": "license_rejected", "errors": [], "started": False}
    ours = re.compile(rf"(?<![\w-]){name}")
    errors = [l for l in clean if ours.search(l) and _ERROR_WORDS.search(l)]
    if errors:
        return {"state": "failed", "errors": errors[:8], "started": started}
    if started:
        return {"state": "passed", "errors": [], "started": True}
    return {"state": "inconclusive", "errors": [], "started": False}


# ─── run ─────────────────────────────────────────────────────────────────────

def _read_lines(proc: subprocess.Popen, out: "queue.Queue[Optional[str]]") -> None:
    for line in iter(proc.stdout.readline, ""):
        out.put(line)
    out.put(None)


def run_fxserver(root: str, image: str, slug: str, stubs: "list[str]",
                 timeout: float = _DEFAULT_TIMEOUT) -> dict:
    """Run the prepared server dir in a container until the resource started
    (plus a short grace period for late errors), an error, or the timeout."""
    docker = shutil.which("docker") or "docker"
    name = f"rpforge-verify-{uuid.uuid4().hex[:12]}"
    cmd = [docker, "run", "--rm", "--name", name,
           "--memory", "1536m", "--cpus", "1", "--pids-limit", "512",
           "-e", "NO_DEFAULT_CONFIG=1", "-e", "NO_LICENSE_KEY=1", "-e", "NO_ONESYNC=1",
           "-v", f"{root}:/config", image, "+exec", "/config/server.cfg"]
    lines: "list[str]" = []
    started_at = time.monotonic()
    ok_at: Optional[float] = None
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            errors="replace")
    q: "queue.Queue[Optional[str]]" = queue.Queue()
    reader = threading.Thread(target=_read_lines, args=(proc, q), daemon=True)
    reader.start()
    try:
        while True:
            now = time.monotonic()
            if now - started_at > timeout:
                break
            if ok_at is not None and now - ok_at > _GRACE_AFTER_START:
                break
            try:
                line = q.get(timeout=0.5)
            except queue.Empty:
                continue
            if line is None:
                break
            lines.append(line)
            verdict = classify_log([line], slug, stubs)
            if verdict["state"] in ("failed", "license_missing", "license_rejected"):
                time.sleep(1.0)   # collect the traceback lines that follow
                while not q.empty():
                    extra = q.get_nowait()
                    if extra is None:
                        break
                    lines.append(extra)
                break
            if verdict["started"] and ok_at is None:
                ok_at = time.monotonic()
    finally:
        subprocess.run([docker, "rm", "-f", name], capture_output=True, text=True, timeout=30)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    result = classify_log(lines, slug, stubs)
    result["seconds"] = round(time.monotonic() - started_at, 1)
    result["log_tail"] = [_ANSI.sub("", l).rstrip() for l in lines[-15:]]
    return result


def boot_stage(files: "list[dict]", title: str = "") -> dict:
    """The pipeline stage: {status, note, findings, seconds}."""
    if not any((f.get("name") or "").lower() == "fxmanifest.lua" for f in files or []):
        return {"status": "skipped", "note": "no fxmanifest.lua (single-file conversion)", "findings": []}
    can_run, note = availability()
    if not can_run:
        return {"status": "skipped", "note": note, "findings": []}
    slug = _resource_name(title or "rpforge-resource", files)
    image = os.getenv("FXSERVER_IMAGE").strip()
    key = os.getenv("FXSERVER_LICENSE_KEY").strip()
    timeout = float(os.getenv("FXSERVER_BOOT_TIMEOUT") or _DEFAULT_TIMEOUT)
    root = tempfile.mkdtemp(prefix="rpforge-fxserver-")
    try:
        stubs = prepare_server(files, slug, root, key)
        result = run_fxserver(root, image, slug, stubs, timeout)
    except (OSError, subprocess.SubprocessError) as e:
        return {"status": "skipped", "note": f"FXServer could not be started ({type(e).__name__})",
                "findings": []}
    finally:
        shutil.rmtree(root, ignore_errors=True)
    state = result["state"]
    if state == "passed":
        return {"status": "passed", "note": f"'ensure {slug}' started with no console errors "
                f"({result['seconds']} s, stubbed dependencies: {', '.join(stubs) or 'none'})",
                "findings": [], "seconds": result["seconds"]}
    if state == "failed":
        findings = [{
            "rule": "fxserver-boot-error", "severity": "high", "stage": "boot",
            "file": None, "line": None, "message": err[:300],
            "fix": "Fix the console error so the resource starts cleanly.", "source": _SOURCE,
        } for err in result["errors"]]
        return {"status": "failed", "note": f"console errors while starting {slug}",
                "findings": findings, "seconds": result["seconds"]}
    reasons = {
        "license_missing": "FXServer refused to start: no license key",
        "license_rejected": "FXServer rejected FXSERVER_LICENSE_KEY",
        "inconclusive": "the resource neither started nor failed before the timeout",
    }
    return {"status": "skipped", "note": reasons.get(state, state), "findings": [],
            "seconds": result.get("seconds")}
