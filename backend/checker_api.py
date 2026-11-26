"""The free Script Checker as a public, versioned API (2026-11-20):
POST /api/v1/check, GET /api/v1/rules and GET /api/v1/check/health, for a
local MCP server and a VS Code extension. docs/api/checker-v1.md is the
reference a client is written against.

A thin layer over the web checker, never a second copy of it: the rules are
script_checker.check's, the per-IP bucket is the page's
(rate_limit.checker_limiter, 30 checks an hour), the caps are the page's
(50 files, 1 MB a file, 2 MB in all), the check takes the same turn
(main._run_check) and nothing of the submission is kept — checker_stats'
counters and one log line of counts. No model is called; a check costs
nothing but CPU.

What it adds is a shape a client can rely on: a finding names the path as it
was sent and a 1-based line in the content as it was sent, the severity
"note" is "info", and every answer that is not a 200 is
{"error": {"code", "message"}} — main's exception handlers and middleware
route every /api/v1 refusal through error_response.

Versioning: under /api/v1 a field is never removed, renamed or given another
meaning; new fields may appear, and clients ignore what they do not know.
CHECKER_VERSION is bumped by hand when what a check finds changes (a rule
added, removed or retuned). RULES_VERSION is a hash of the catalog /rules
serves, so it changes by itself whenever a rule's id, severity or copy does;
ApiVersionTest pins the pair, so a catalog change fails until someone has
decided whether CHECKER_VERSION moves with it.
"""
from __future__ import annotations

import hashlib
import json
import re
from http import HTTPStatus
from typing import Any, List, Literal, Optional

from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

import script_checker
import zip_extract

API_PREFIX = "/api/v1"
CHECKER_VERSION = "1.1.0"      # docs/api/checker-v1.md's Changelog says what each version finds

# The files a client sends. fxmanifest.lua and __resource.lua are .lua files.
# TypeScript is scanned by the JavaScript backdoor rules; SQL is accepted so a
# client can send a resource's code as it is, and no rule reads it yet.
EXTENSIONS = frozenset({"lua", "js", "ts", "html", "json", "sql"})

# The JSON body: the 2 MB of code JSON-escaped (quotes, backslashes, tabs and
# line breaks each take two characters) plus the field names. Past this the
# body is refused before it is read (413); under it, a total over 2 MB is a
# 400 that says so.
MAX_BODY_BYTES = 2 * script_checker.MAX_TOTAL_BYTES + 100_000

DOCS_URL = "https://www.rpforge.co/fivem-script-checker#checker-rules"

SEVERITY = {"error": "error", "warning": "warning", "note": "info"}
FRAMEWORKS = ("auto", "qbcore", "qbox", "esx", "standalone")
CLIENTS = ("mcp", "vscode", "web")

_STATUS_CODES = {
    400: "bad_input", 401: "unauthorized", 403: "forbidden", 404: "not_found",
    405: "method_not_allowed", 413: "payload_too_large", 422: "bad_input",
    429: "rate_limited", 500: "internal_error", 503: "busy",
}
NOT_FOUND_MESSAGE = ("There is no such endpoint. The API has POST /api/v1/check, "
                     "GET /api/v1/rules and GET /api/v1/check/health.")
INTERNAL_ERROR_MESSAGE = "The check failed on our side. Nothing was kept; try again in a minute."


def is_api_path(path: str) -> bool:
    return path == API_PREFIX or path.startswith(API_PREFIX + "/")


# ─── request and response models (they are also the OpenAPI schema) ─────────

def _lower(value: Any) -> Any:
    return value.strip().lower() if isinstance(value, str) else value


class ApiFile(BaseModel):
    path: str = Field(max_length=1000, description=(
        "The file's path inside the resource folder, fxmanifest.lua at the top: 'fxmanifest.lua', "
        "'client/main.lua'. '/' or '\\\\'; no '..' and no absolute paths. "
        "Accepted: .lua .js .ts .html .json .sql."))
    content: str = Field(description="The file's text, UTF-8. Line numbers in the findings count its lines.")


class CheckRequest(BaseModel):
    files: List[ApiFile] = Field(description="1 to 50 files, up to 1 MB each and 2 MB in all.")
    framework: Literal["auto", "qbcore", "qbox", "esx", "standalone"] = Field(
        "auto", description="The framework the resource is for. No rule depends on it yet.")
    client: Optional[Literal["mcp", "vscode", "web"]] = Field(None, description="Which client sends the check.")
    client_version: Optional[str] = Field(None, max_length=64, description="The client's version, for example 1.2.0.")

    @field_validator("framework", "client", mode="before")
    @classmethod
    def _any_case(cls, value: Any) -> Any:
        return _lower(value)


class ApiFinding(BaseModel):
    rule_id: str = Field(description="The rule's id, as GET /api/v1/rules lists it.")
    severity: Literal["error", "warning", "info"]
    file: Optional[str] = Field(description="The path exactly as it was sent; null for a finding about the whole resource.")
    line: Optional[int] = Field(description="1-based line in the content as it was sent; null when the finding is about the whole file.")
    column: Optional[int] = Field(description="1-based column; null — no rule reports a column yet.")
    message: str
    hint: str = Field(description="What to change.")
    docs_url: str


class ApiSummary(BaseModel):
    errors: int = Field(description="Errors found. Each rule lists at most 25 findings; these counts are all of them.")
    warnings: int
    info: int


class CheckResponse(BaseModel):
    checker_version: str
    rules_version: str = Field(description="Changes whenever the rule catalog does; GET /api/v1/rules carries it as its ETag.")
    framework: str = Field(description="The framework the checker read from the files: QBCore, ESX, Qbox, Standalone, "
                                       "Multi-framework, or Unknown when the check stopped before reading the code.")
    summary: ApiSummary
    findings: List[ApiFinding] = Field(description="Errors first, then warnings, then info; fxmanifest.lua first, then by file and line.")
    notes: List[str] = Field(description="What the check could not do: no fxmanifest.lua sent, more findings than listed, "
                                         "the time limit reached.")


class ApiRule(BaseModel):
    rule_id: str
    severity: Literal["error", "warning", "info"]
    title: str
    description: str = Field(description="Why it matters, in one sentence.")
    hint: str = Field(description="What to change, in one sentence.")
    docs_url: str


class HealthResponse(BaseModel):
    ok: bool
    checker_version: str


class ApiErrorDetail(BaseModel):
    code: str = Field(description="bad_input, payload_too_large, rate_limited, busy, not_found, method_not_allowed, "
                                  "forbidden or internal_error.")
    message: str = Field(description="One sentence a person can read.")


class ApiError(BaseModel):
    error: ApiErrorDetail


_RETRY_AFTER = {"Retry-After": {"description": "Seconds until a check is accepted again.", "schema": {"type": "integer"}}}
ERROR_RESPONSES: "dict[int | str, dict[str, Any]]" = {
    400: {"model": ApiError, "description": "The request was refused: a path, an extension, a cap, or the body's shape."},
    413: {"model": ApiError, "description": f"The JSON body is over {MAX_BODY_BYTES:,} bytes."},
    429: {"model": ApiError, "description": "Too many checks from this network: 30 an hour, shared with the web checker.",
          "headers": _RETRY_AFTER},
    503: {"model": ApiError, "description": "The checker is busy; try again after Retry-After.", "headers": _RETRY_AFTER},
    # Every other refusal has the same body. Naming the range also keeps
    # FastAPI from listing its default 422: a schema error here is a 400.
    "4XX": {"model": ApiError, "description": "Any other refusal (403, 404, 405), in the same shape."},
    "5XX": {"model": ApiError, "description": "An error on our side, in the same shape."},
}


# ─── the rule catalog ────────────────────────────────────────────────────────

def rules() -> "list[dict]":
    return [{"rule_id": rule_id, "severity": SEVERITY[rule["severity"]], "title": rule["title"],
             "description": rule["why"], "hint": rule["fix"], "docs_url": DOCS_URL}
            for rule_id, rule in script_checker.RULES.items()]


def _catalog_hash() -> str:
    text = json.dumps(rules(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


RULES_VERSION = _catalog_hash()
RULES_ETAG = f'"{RULES_VERSION}"'


def etag_matches(if_none_match: Optional[str]) -> bool:
    if not if_none_match:
        return False
    tags = [t.strip() for t in if_none_match.split(",")]
    return "*" in tags or any(t.removeprefix("W/") == RULES_ETAG for t in tags)


# ─── a check ─────────────────────────────────────────────────────────────────

_MANIFESTS = frozenset({"fxmanifest.lua", "__resource.lua"})


def prepare(files: "list[dict]") -> "tuple[list[dict], dict[str, str], Optional[str]]":
    """(the files as the checker reads them, checker name -> the path as it
    was sent, the resource's folder name or None). CheckInputError carries the
    reason a request is refused (script_checker.validate_paste at this API's
    extensions).

    A resource sent inside its folder ('my-shop/fxmanifest.lua', …) is read
    from that folder, as the zip upload does, and the folder is its name: the
    manifest is found and SaveResourceFile's own name is known. Only when
    exactly one manifest wraps every file — paths like client/ and server/ say
    which side a script runs on and must stay as they are."""
    cleaned = script_checker.validate_paste([{"name": f.get("path"), "content": f.get("content")} for f in files],
                                            extensions=EXTENSIONS)
    names = [f["name"] for f in cleaned]
    originals = {f["name"]: str(sent.get("path")) for f, sent in zip(cleaned, files)}
    prefix = ""
    if any(n.rsplit("/", 1)[-1].lower() in _MANIFESTS for n in names):
        prefix = zip_extract.resource_root_prefix(names)
    if not prefix:
        return cleaned, originals, None
    stripped = [{"name": f["name"][len(prefix):], "content": f["content"]} for f in cleaned]
    originals = {f["name"][len(prefix):]: originals[f["name"]] for f in cleaned}
    return stripped, originals, prefix.rstrip("/").rsplit("/", 1)[-1]


def _line(value: Any) -> Optional[int]:
    return value if isinstance(value, int) and value >= 1 else None


def to_response(result: dict, originals: "dict[str, str]") -> dict:
    """The 200 body for one script_checker.check result."""
    findings = [{
        "rule_id": f["rule"],
        "severity": SEVERITY[f["severity"]],
        "file": originals.get(f["file"], f["file"]) if f["file"] else None,
        "line": _line(f["line"]),
        "column": None,
        "message": f["message"],
        "hint": f["fix"],
        "docs_url": DOCS_URL,
    } for f in result["findings"]]
    return {
        "checker_version": CHECKER_VERSION,
        "rules_version": RULES_VERSION,
        "framework": result["framework"],
        "summary": {"errors": result["errors"], "warnings": result["warnings"], "info": result["minor"]},
        "findings": findings,
        "notes": list(result["notes"]),
    }


_LOG_UNSAFE_RE = re.compile(r"[^0-9A-Za-z.+_-]")


def log_safe(value: Optional[str]) -> str:
    """A client-sent label as a log line may carry it: [0-9A-Za-z.+_-], 32 at most."""
    return _LOG_UNSAFE_RE.sub("", value or "")[:32] or "-"


# ─── errors ──────────────────────────────────────────────────────────────────

def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def error_response(status_code: int, code: str, message: str, headers: "Optional[dict]" = None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=error_body(code, message), headers=headers)


def _phrase(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase + "."
    except ValueError:
        return "The request was refused."


def from_http_exception(status_code: int, detail: Any) -> "tuple[str, str]":
    """(code, message) for an HTTPException raised under /api/v1: the
    checker's own {"error", "message"} details keep their code; a plain
    sentence gets the status's code."""
    if status_code == 404:
        return "not_found", NOT_FOUND_MESSAGE
    if isinstance(detail, dict) and isinstance(detail.get("error"), str):
        return detail["error"], str(detail.get("message") or _phrase(status_code))
    code = _STATUS_CODES.get(status_code, "error")
    if status_code == 405:
        return code, "This endpoint does not take that method."
    if isinstance(detail, str) and detail and detail != HTTPStatus(status_code).phrase:
        return code, detail
    return code, _phrase(status_code)


def _where(loc: "tuple | list") -> str:
    out = ""
    for part in loc:
        if part == "body" and not out:
            continue
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out


def validation_message(errors: "list[dict]") -> str:
    """One sentence for a body that fails the schema. It names the field and
    the rule, never the value sent: a 422 that quoted its input once echoed a
    whole plan, and could not quote text that is not text."""
    if not errors:
        return "The request body could not be read."
    first = errors[0]
    kind = str(first.get("type") or "")
    if kind == "json_invalid":
        message = "The request body is not valid JSON."
    elif kind == "string_unicode":
        message = f"A file {script_checker.NOT_TEXT}"
    else:
        where = _where(first.get("loc") or ())
        msg = str(first.get("msg") or "is not valid").rstrip(".")
        if kind == "missing":
            message = f"{where} is required." if where else "The request body is required."
        elif where:
            message = f"{where}: {msg}."
        else:
            message = f"The request body must be a JSON object with a files list ({msg})."
    if len(errors) > 1:
        more = len(errors) - 1
        message += f" ({more} more problem{'s' if more != 1 else ''} in the request.)"
    return message
