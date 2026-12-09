from datetime import datetime, timedelta
import functools
import hashlib
from typing import Optional

import bcrypt
import jwt  # PyJWT — HS256 tokens only; decode always names the one allowed algorithm
from jwt import PyJWTError as JWTError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
import os
from dotenv import load_dotenv

from models import get_db, User

load_dotenv()

# Known-weak placeholder values that must never be accepted in any environment.
_WEAK_SECRETS = {
    "",
    "change-me",
    "change-this-secret-in-production",
    "supersecretkey",
    "secret",
    "changeme",
}
_MIN_SECRET_LEN = 32


def _load_jwt_secret() -> str:
    """Load JWT_SECRET from the environment with NO fallback default.

    Fails loudly at import time if the secret is missing, a known placeholder,
    or too short — a weak signing key lets anyone forge tokens for any account,
    including admins, so refusing to start is the safe behaviour.
    """
    secret = os.getenv("JWT_SECRET") or ""
    if secret in _WEAK_SECRETS or len(secret) < _MIN_SECRET_LEN:
        raise RuntimeError(
            "JWT_SECRET is missing, a known placeholder, or shorter than "
            f"{_MIN_SECRET_LEN} chars. Set a strong random value in backend/.env "
            '(generate with: python3 -c "import secrets; print(secrets.token_urlsafe(48))"). '
            "The app will not start with a weak signing key."
        )
    return secret


JWT_SECRET = _load_jwt_secret()
ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days

security = HTTPBearer()


# ── Password policy ──────────────────────────────────────────────────────────
# Enforced on register and on password reset. Login never calls this, so
# accounts created before the policy existed can still sign in.
PASSWORD_MIN_LENGTH = 8

_PASSWORD_MESSAGES = {
    "short": f"Password must be at least {PASSWORD_MIN_LENGTH} characters",
    "letter": "Password must contain a letter",
    "number": "Password must contain a number",
}


def password_problem(password: str) -> Optional[str]:
    """Reason code when the password is too weak, else None."""
    if len(password) < PASSWORD_MIN_LENGTH:
        return "short"
    if not any(ch.isalpha() for ch in password):
        return "letter"
    if not any(ch.isdigit() for ch in password):
        return "number"
    return None


def password_message(problem: str) -> str:
    return _PASSWORD_MESSAGES.get(problem, "Password is too weak")


# bcrypt work factor. 10 rounds is ~4x faster than the library default (12) and
# still well within safe territory for a web login; on Render's shared 0.1 vCPU
# free tier 12 rounds cost ~1.7s per verify (measured), which blocked the async
# event loop and slowed the whole API. Existing 12-round hashes keep verifying
# fine — the cost is embedded in each stored hash.
_BCRYPT_ROUNDS = 10


def hash_password(password: str) -> str:
    # bcrypt silently truncates input over 72 bytes; cap explicitly to match verify behaviour.
    pw = password.encode("utf-8")[:72]
    return bcrypt.hashpw(pw, bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        pw = plain.encode("utf-8")[:72]
        return bcrypt.checkpw(pw, hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def access_token_for(user: User) -> str:
    """A login token for `user`, tied to the account's current token version:
    a password reset (or a Google sign-in that takes over a never-verified
    row) raises the version, and every token issued before it stops working.
    Until 2026-11-09 a stolen token stayed good for its full 7 days whatever
    the owner did."""
    return create_access_token({"sub": user.id, "tv": user.token_version or 0})


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=TOKEN_EXPIRE_MINUTES))
    to_encode["exp"] = expire
    # Store user id as string in sub claim
    to_encode["sub"] = str(to_encode["sub"])
    return jwt.encode(to_encode, JWT_SECRET, algorithm=ALGORITHM)


EMAIL_TOKEN_EXPIRE_MINUTES = 60 * 24  # verification links valid for 24h


def create_email_token(user_id: int) -> str:
    """Signed, single-purpose token for email verification links."""
    expire = datetime.utcnow() + timedelta(minutes=EMAIL_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "purpose": "email_verify", "exp": expire}
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGORITHM)


def verify_email_token(token: str) -> Optional[int]:
    """Return the user id encoded in a valid email-verification token, else None."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[ALGORITHM])
    except JWTError:
        return None
    if payload.get("purpose") != "email_verify":
        return None
    sub = payload.get("sub")
    try:
        return int(sub) if sub is not None else None
    except (TypeError, ValueError):
        return None


PASSWORD_RESET_TOKEN_EXPIRE_MINUTES = 30  # reset links are short-lived


def password_fingerprint(password_hash: Optional[str]) -> str:
    """What a reset link remembers of the password it was issued for. It says
    nothing about the hash to anyone who reads the link."""
    return hashlib.sha256(f"{JWT_SECRET}:reset:{password_hash or ''}".encode("utf-8")).hexdigest()[:24]


def create_password_reset_token(user_id: int, password_hash: Optional[str] = None) -> str:
    """Signed, single-purpose token for password-reset links (short-lived).
    Given the account's current password hash it is also single-use: the
    reset changes the hash, and reset_token_is_current then refuses the link
    (it had worked again and again for its 30 minutes)."""
    expire = datetime.utcnow() + timedelta(minutes=PASSWORD_RESET_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "purpose": "password_reset", "exp": expire}
    if password_hash is not None:
        payload["pw"] = password_fingerprint(password_hash)
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGORITHM)


def reset_token_is_current(token: str, password_hash: Optional[str]) -> bool:
    """False once the password the link was issued for has been replaced."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[ALGORITHM])
    except JWTError:
        return False
    issued_for = payload.get("pw")
    return issued_for is None or issued_for == password_fingerprint(password_hash)


def verify_password_reset_token(token: str) -> Optional[int]:
    """Return the user id in a valid password-reset token, else None."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[ALGORITHM])
    except JWTError:
        return None
    if payload.get("purpose") != "password_reset":
        return None
    sub = payload.get("sub")
    try:
        return int(sub) if sub is not None else None
    except (TypeError, ValueError):
        return None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[ALGORITHM])
        # Email-verification and password-reset links are signed with the same
        # key: each opens its one page and is never a login.
        if payload.get("purpose"):
            raise exc
        user_id_str: Optional[str] = payload.get("sub")
        if user_id_str is None:
            raise exc
        user_id = int(user_id_str)
    except (JWTError, ValueError):
        raise exc

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise exc
    # Tokens from before the account's last password reset are dead (a token
    # with no version is one from before versions existed: version 0).
    try:
        token_version = int(payload.get("tv") or 0)
    except (TypeError, ValueError):
        raise exc
    if token_version != (user.token_version or 0):
        raise exc
    # An admin's ban (POST /admin/users/{id}/ban) closes every signed-in
    # route at once, tokens issued before it included.
    if user.banned_at is not None:
        raise account_banned_error()
    return user


# What a banned account gets from every signed-in route, the sign-in and
# verification routes and the deploy companion. The page signs out on this
# error code. (Not PR #55's "account_banned": that one stops model calls only
# and must not sign anyone out.)
ACCOUNT_BANNED_DETAIL = {"error": "banned", "message": "Account suspended"}


def account_banned_error() -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=dict(ACCOUNT_BANNED_DETAIL))


def optional_user_id(authorization: Optional[str], db: Session) -> Optional[int]:
    """The id of the account an `Authorization: Bearer …` header signs in,
    else None — for endpoints that also serve signed-out visitors (the visit
    heartbeat, the pricing-view ping). Never raises. It answers what
    get_current_user would accept, no more: until 2026-11-18 any validly
    signed access token counted — one for an account since deleted, one from
    before a password reset (token_version), a banned account's."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    try:
        payload = jwt.decode(authorization[7:].strip(), JWT_SECRET, algorithms=[ALGORITHM])
    except JWTError:
        return None
    if payload.get("purpose"):
        return None   # an email or reset link is never a login
    try:
        user_id = int(payload.get("sub"))
        token_version = int(payload.get("tv") or 0)
    except (TypeError, ValueError):
        return None
    row = db.query(User.token_version, User.banned_at).filter(User.id == user_id).first()
    if row is None or token_version != (row.token_version or 0) or row.banned_at is not None:
        return None
    return user_id


# How long fetching Google's public keys may take (google-auth's own default
# is 120 s). The check is synchronous: main.py runs it in a worker thread.
GOOGLE_CERTS_TIMEOUT_SECONDS = 10


def verify_google_id_token(credential: str) -> Optional[dict]:
    """Verify a Google Identity Services ID token against Google's public keys,
    fetched over HTTPS within GOOGLE_CERTS_TIMEOUT_SECONDS. Returns the token's
    claims dict on success, else None. Blocking: call it off the event loop.

    Checks signature, expiry, issuer, and that `aud` == our GOOGLE_CLIENT_ID.
    Imported lazily so the app runs without google-auth if Google login is unused.
    """
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    if not client_id:
        return None
    try:
        from google.oauth2 import id_token as google_id_token
        from google.auth.transport import requests as google_requests
        request = functools.partial(google_requests.Request(), timeout=GOOGLE_CERTS_TIMEOUT_SECONDS)
        claims = google_id_token.verify_oauth2_token(credential, request, client_id)
    except Exception:
        return None
    return claims
