"""Deploy-to-Server: pairing codes, deploy tokens, resource-name slugging, and
the deploy-token auth dependency.

Kept separate from user auth (auth.py) on purpose. Deploy tokens are opaque,
revocable secrets scoped to a *single paired server* — never JWTs, never a user
identity. A leaked deploy token can only read the files the owning user chose to
queue to that one server; it cannot enumerate generations, see other servers,
touch credits, or act as the user. Revocation is deleting the DeployServer row,
so it takes effect on the very next request.

Token/code hashing is SHA-256 (not bcrypt): the values are already high-entropy
(`secrets`), and the companion polls every ~30s — bcrypt per poll would be a
self-inflicted DoS. No credit logic lives here; deploying is free.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import re
import secrets
import threading
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from models import get_db, DeployServer, DeployPairCode, User
from resource_name import SLUG_MAX_LEN, slugify_resource, truncate_at_word_boundary

# Pairing codes are short and human-typable (entered in a FiveM server console),
# so they lean on being single-use + short-lived + rate-limited rather than on
# raw entropy. ~40 bits over a 10-minute window with per-IP throttling.
PAIR_CODE_TTL_MINUTES = 10
_PAIR_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no ambiguous 0/O/1/I/L
_PAIR_CODE_LEN = 8

# Deploy tokens are the real secret: 32 bytes of urlsafe entropy.
_DEPLOY_TOKEN_BYTES = 32

# A deployed resource folder name must be a single safe path segment. FiveM
# itself allows names up to 64 chars (companion config.lua's
# Config.maxResourceNameLen) — is_safe_resource_name mirrors THAT ceiling.
# slugify_resource targets something much shorter on purpose, see
# _SLUG_MAX_LEN below.
_RESOURCE_HARD_MAX_LEN = 64
_RESOURCE_RE = re.compile(r"^[a-z0-9_-]+$")

# Slugs stay short because the full write path
# (resources/rpforge_deploy/deployed/<slug>/fxmanifest.lua) must fit Windows'
# MAX_PATH — see resource_name.SLUG_MAX_LEN, which owns the naming rules now.
_SLUG_MAX_LEN = SLUG_MAX_LEN

_deploy_bearer = HTTPBearer(auto_error=True)


# ─── hashing ────────────────────────────────────────────────────────────────

def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_deploy_token(token: str) -> str:
    return _sha256(token)


# ─── pairing codes ──────────────────────────────────────────────────────────

def generate_pair_code() -> str:
    raw = "".join(secrets.choice(_PAIR_ALPHABET) for _ in range(_PAIR_CODE_LEN))
    return f"{raw[:4]}-{raw[4:]}"  # display grouping; dashes are cosmetic


def normalize_pair_code(code: str) -> str:
    """Canonicalize a user-entered code: uppercase, drop anything not in the
    alphabet (spaces, the display dash, etc.)."""
    return "".join(c for c in (code or "").upper() if c in _PAIR_ALPHABET)


def create_pair_code(db: Session, user_id: int) -> str:
    code = generate_pair_code()
    db.add(DeployPairCode(
        user_id=user_id,
        code_hash=_sha256(normalize_pair_code(code)),
        expires_at=datetime.utcnow() + timedelta(minutes=PAIR_CODE_TTL_MINUTES),
    ))
    db.commit()
    return code


def consume_pair_code(db: Session, code: str) -> Optional[int]:
    """Validate and single-use-consume a pairing code. Returns the owning
    user_id, or None if the code is unknown, expired, or already used. Marking
    `used` before returning makes it one-shot even under a retry."""
    normalized = normalize_pair_code(code)
    if not normalized:
        return None
    row = db.query(DeployPairCode).filter(
        DeployPairCode.code_hash == _sha256(normalized)
    ).first()
    if row is None or row.used or row.expires_at < datetime.utcnow():
        return None
    row.used = True
    db.commit()
    return row.user_id


# ─── deploy tokens ──────────────────────────────────────────────────────────

def generate_deploy_token() -> str:
    return secrets.token_urlsafe(_DEPLOY_TOKEN_BYTES)


# ─── resource-name slugging ─────────────────────────────────────────────────

_truncate_at_word_boundary = truncate_at_word_boundary


def unique_slug(title: str, taken: "set[str]") -> str:
    """slugify_resource(title), disambiguated against `taken` — slugs already
    assigned to OTHER deployments on the same server — by appending -2, -3,
    ... Two different generations can legitimately truncate to the same base
    slug (e.g. two titles that both start "ESX Custom Chat System (..."));
    without this the second deployment would silently overwrite the first's
    staged files under deployed/<slug>/. Trims the base (never the counter)
    so the result always still fits within _SLUG_MAX_LEN."""
    return unique_resource_name(slugify_resource(title), taken)


def unique_resource_name(base: str, taken: "set[str]") -> str:
    """`base` (a resource_name()) with unique_slug's -2, -3, ... collision
    suffixes."""
    if base not in taken:
        return base
    n = 2
    while True:
        suffix = f"-{n}"
        candidate = (base[: _SLUG_MAX_LEN - len(suffix)] or "resource").rstrip("-_") + suffix
        if candidate not in taken:
            return candidate
        n += 1


def is_safe_resource_name(name: str) -> bool:
    """Backend mirror of the companion's folder-name guard: one safe path
    segment, no traversal, correct charset, bounded length (mirrors the
    companion's own Config.maxResourceNameLen ceiling — much more permissive
    than slugify_resource's own short target length)."""
    if not name or len(name) > _RESOURCE_HARD_MAX_LEN:
        return False
    if name in (".", "..") or "/" in name or "\\" in name:
        return False
    return bool(_RESOURCE_RE.match(name))


# ─── deploy-token auth dependency ───────────────────────────────────────────

def get_deploy_server(
    credentials: HTTPAuthorizationCredentials = Depends(_deploy_bearer),
    db: Session = Depends(get_db),
) -> DeployServer:
    """Authenticate a companion by its deploy token (Authorization: Bearer …).
    Looks the server up by token hash and confirms with a constant-time compare.
    A revoked (deleted) row can't match, so revocation is immediate. This grants
    server scope only — never user identity."""
    exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or revoked deploy token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    token = credentials.credentials or ""
    token_hash = hash_deploy_token(token)
    server = db.query(DeployServer).filter(DeployServer.token_hash == token_hash).first()
    if server is None or not hmac.compare_digest(server.token_hash, token_hash):
        raise exc
    # A banned account's servers stop pulling too (auth.get_current_user
    # refuses its web sessions the same way).
    if db.query(User.banned_at).filter(User.id == server.user_id).scalar() is not None:
        from auth import account_banned_error
        raise account_banned_error()
    return server


# ─── companion distribution zip ─────────────────────────────────────────────
#
# The companion resource only ever existed as source in this repo — a real user
# had no way to get a copy onto their server. This packages it on demand with
# the backend's own public URL baked into config.lua's convar default, so the
# only server.cfg edit left is `ensure rpforge_deploy`.

_COMPANION_DIR = Path(__file__).resolve().parent.parent / "companion" / "rpforge_deploy"
_COMPANION_FILES = ("fxmanifest.lua", "config.lua", "server.lua", "README.md")
_DEFAULT_API_URL_LITERAL = "http://localhost:8000"


def build_companion_zip(public_url: str) -> bytes:
    """Zip rpforge_deploy for download, substituting `public_url` for
    config.lua's localhost convar default. The repo's own config.lua is left
    untouched — substitution only happens in the generated bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename in _COMPANION_FILES:
            content = (_COMPANION_DIR / filename).read_text()
            if filename == "config.lua":
                content = content.replace(_DEFAULT_API_URL_LITERAL, public_url)
            zf.writestr(f"rpforge_deploy/{filename}", content)
    return buf.getvalue()


# The 4 source files never change between requests (only the process restart
# picks up an edited companion source), so cache the built zip per public_url
# rather than re-reading + re-zipping on every download. Legitimate deployments
# only ever produce one or two distinct URLs (APP_BASE_URL, or occasionally a
# dev localhost fallback) — but since this endpoint is unauthenticated and its
# URL can fall back to the request's own Host header (see main.py), the cache
# key isn't fully trusted input. Cap entries so a spoofed-Host flood can't grow
# this dict unbounded; past the cap we just stop caching, not stop serving.
_zip_cache: Dict[str, bytes] = {}
_zip_cache_lock = threading.Lock()
_ZIP_CACHE_MAX_ENTRIES = 32


def cached_companion_zip(public_url: str) -> bytes:
    with _zip_cache_lock:
        cached = _zip_cache.get(public_url)
        if cached is not None:
            return cached
    data = build_companion_zip(public_url)
    with _zip_cache_lock:
        if len(_zip_cache) < _ZIP_CACHE_MAX_ENTRIES:
            _zip_cache[public_url] = data
    return data
