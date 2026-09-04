# Google login + Password reset — Design

**Date:** 2026-09-04
**Status:** Approved (design), pending implementation plan

## Goal

Add two authentication capabilities to RP Forge:

1. **Password reset** — a user who forgot their password can request a reset
   link by email and set a new password.
2. **Google login** — a user can sign in / sign up with their Google account
   via Google Identity Services (GIS).

Both extend the existing auth subsystem (`backend/auth.py`, `backend/main.py`
`/auth/*` endpoints, `backend/email_sender.py`, `frontend-react` AuthModal +
auth context) and reuse its established patterns (purpose-scoped JWT tokens,
IP rate limiting, the transactional email sender).

## Decisions (from brainstorming)

- Google flow: **Google Identity Services** — frontend obtains an ID token,
  backend verifies it. No backend-driven OAuth redirect.
- Google Cloud credentials: **not yet created** — setup steps included below.
- New Google account: **email_verified = true, 0 trial credits.** (Consistent
  with the current system: `TRIAL_CREDITS = 0` already, so email signups also
  start at 0 credits.)
- After a successful password reset: **redirect to login** (reset endpoint does
  NOT auto-login; user re-authenticates with the new password).

---

## Part 1 — Password reset

### Backend `auth.py` — new purpose-scoped tokens

Mirror `create_email_token` / `verify_email_token`, with a distinct purpose and
a shorter TTL (reset tokens are more sensitive than verification links):

```python
PASSWORD_RESET_TOKEN_EXPIRE_MINUTES = 30

def create_password_reset_token(user_id: int) -> str:
    # JWT with purpose="password_reset", exp = now + 30 min

def verify_password_reset_token(token: str) -> Optional[int]:
    # returns user_id for a valid, non-expired, purpose-matching token, else None
```

Reuse the same `JWT_SECRET` / `ALGORITHM`. The `purpose` claim keeps reset
tokens from being usable as verification tokens or access tokens and vice versa.

### Backend `email_sender.py`

- `reset_link(token) -> str` → points at the **frontend** route
  `{frontend_origin}/reset-password?token=...` (the user needs a form to type a
  new password, unlike the verification link which lands on a backend HTML page).
  - Frontend origin: reuse the existing origin-resolution approach. Add an
    `APP_FRONTEND_URL` env (default `http://localhost:5500`) rather than
    hardcoding, mirroring how `APP_BASE_URL` is handled for the backend.
- `send_password_reset_email(to_email, token) -> bool` — same provider dispatch
  (`resend` / `sendgrid` / none-logs-in-dev) and same never-raises contract as
  `send_verification_email`.

### Backend `main.py` — endpoints

```python
POST /auth/forgot-password   body: { email }
    -> always { "ok": true }   (never reveal whether the email exists)
```
- Rate-limited by IP (new `limit_forgot_password` dependency + limiter).
- If the account exists **and has a usable password** (i.e. not a Google-only
  account), mint a reset token and send the email. Otherwise do nothing —
  but still return `{ok: true}` so the response is indistinguishable.

```python
POST /auth/reset-password    body: { token, new_password }
    -> { "ok": true }  on success; 400 on invalid/expired token
```
- Validate token → user. Enforce `len(new_password) >= 6` (same rule as
  register). Overwrite `password_hash` with `hash_password(new_password)`.
  Does NOT return an access token (user goes back to login).

### Backend `rate_limit.py`

Add a limiter + dependency by the `limit_login` template:

```python
forgot_limiter = RateLimiter(_int_env("RL_FORGOT_MAX", 5),
                             _int_env("RL_FORGOT_WINDOW", 3600), "forgot-password")
def limit_forgot_password(request): ...   # keyed on ip:<client_ip>
```

### Frontend

- `AuthModal.tsx` (login tab): a "Forgot password?" link → switches the modal to
  a small forgot-password view (single email field) that calls
  `POST /auth/forgot-password` and shows a neutral "If that email exists, we sent
  a reset link" toast.
- New route in `App.tsx`: `/reset-password` → a `ResetPassword` page that reads
  `?token=` from the URL, shows new-password + confirm fields, calls
  `POST /auth/reset-password`, and on success routes to `/` with a toast telling
  the user to log in with the new password.
- `auth.tsx`: thin helpers `forgotPassword(email)` and
  `resetPassword(token, newPassword)` over `apiFetch` (no token/user persistence
  — reset doesn't log in).
- i18n: add EN/BG copy for the new labels/toasts in `i18n.tsx`.

### Tests (`backend/tests/test_security.py` additions)

- reset-token roundtrip: create → verify returns the id; wrong purpose / expired
  / tampered → None.
- `/auth/forgot-password` returns `{ok:true}` for both existing and unknown
  emails (no enumeration).
- `/auth/reset-password` rejects invalid/expired token; accepts valid token and
  the new password then authenticates via `/auth/login`; short password rejected.

---

## Part 2 — Google login (Google Identity Services)

### DB changes `models.py`

Google-only accounts have no password, but `password_hash` is `NOT NULL`.

- `password_hash` → `nullable=True` at the ORM level.
- New column: `google_sub = Column(String, unique=True, nullable=True, index=True)`
  — the Google `sub` claim (stable per-account id; used for linking instead of
  email, since a Google email can change).
- `_migrate_google(engine)` (by `_migrate_security`'s template, additive,
  idempotent): `ALTER TABLE users ADD COLUMN google_sub VARCHAR` if absent.

**SQLite NOT-NULL caveat:** SQLite cannot `DROP NOT NULL` via `ALTER`. Existing
DBs keep `password_hash NOT NULL` at the DB level. So when creating a
Google-only account we do NOT write a real `NULL`; we write a **safe sentinel**
that `verify_password` can never accept — e.g. `hash_password(secrets.token_urlsafe(32))`
(a bcrypt hash of a random secret nobody knows). This keeps the DB constraint
satisfied without ever creating a usable password. `verify_password` continues
to work unchanged. (A brand-new DB created by `create_all` will have the ORM's
nullable column, but we still write the sentinel for uniformity.)

### Backend dependency `requirements.txt`

Add `google-auth` (verifies the ID token **offline** against Google's public
keys via `google.oauth2.id_token.verify_oauth2_token` — checks signature, `aud`
= our client id, `iss`, and expiry). Preferred over a manual httpx call to the
`tokeninfo` endpoint.

### Backend endpoint `main.py`

```python
POST /auth/google    body: { credential }      # the GIS ID token
    -> { access_token, token_type: "bearer", user }   # same shape as /auth/login
```
Logic:
1. Verify `credential` with `google-auth` against `GOOGLE_CLIENT_ID`. On failure
   → 401.
2. Extract `sub`, `email`, `email_verified`. Require `email_verified` true from
   Google → else 400.
3. Find user by `google_sub`. If found → issue access token (login).
4. Else find by normalized `email`:
   - exists (a normal/password account) → **link**: set `google_sub` on that row,
     then login. Prevents duplicate accounts for the same person.
   - not found → create: `email_verified=True`, `credits=TRIAL_CREDITS` (0),
     `password_hash` = safe sentinel (see above), `google_sub` set,
     `signup_ip=client_ip(request)`.
5. Return the same `{access_token, user}` body as `/auth/login`.

- Rate-limited by IP (reuse `limit_login` or a dedicated `limit_google` limiter).
- `GOOGLE_CLIENT_ID` read from env (backend needs it for the `aud` check).

### Frontend

- Load the GIS script `https://accounts.google.com/gsi/client` (dynamically on
  AuthModal mount, or via `index.html`).
- `AuthModal.tsx`: a "Sign in with Google" button shown on both login and
  register tabs (below the email/password form, with an "or" divider). On the
  GIS callback we receive `credential` and call the new
  `loginWithGoogle(credential)`.
- `auth.tsx`: `loginWithGoogle(credential)` → `POST /auth/google`, then the same
  `persist(access_token, user)` used by `login`/`register`.
- Env: `VITE_GOOGLE_CLIENT_ID` (frontend) — the GIS client needs it to render.
- i18n: EN/BG copy for the Google button and the "or" divider.

### Google Cloud setup (prerequisite, since none exists yet)

1. Google Cloud Console → create/select a project.
2. **APIs & Services → OAuth consent screen**: External, fill app name + support
   email, add your email as a test user (or publish).
3. **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Web application**.
   - **Authorized JavaScript origins**: `http://localhost:5500` (dev) and the
     production frontend origin.
   - (No redirect URI needed — GIS uses the JS origin, not a redirect flow.)
4. Copy the **Client ID** into:
   - frontend `.env` → `VITE_GOOGLE_CLIENT_ID`
   - backend `.env` → `GOOGLE_CLIENT_ID`

### Tests (`backend/tests/test_security.py` additions)

- Google `sub` linking: existing password account with matching email gets
  `google_sub` set and logs in (no duplicate row created).
- New Google-only account: created with `email_verified=True`, `credits==0`,
  `google_sub` set, and `verify_password(anything, password_hash)` is False for
  its sentinel hash.
- ID-token verification is mocked (no live Google call) — assert a rejected
  token yields 401 and a valid payload yields a token+user.

---

## Config summary (`backend/.env.example` + docs)

New keys:
- `GOOGLE_CLIENT_ID` (backend, for ID-token `aud` verification)
- `APP_FRONTEND_URL` (backend, default `http://localhost:5500`, for reset links)
- `VITE_GOOGLE_CLIENT_ID` (frontend)
- Optional rate-limit knobs: `RL_FORGOT_MAX`, `RL_FORGOT_WINDOW`.

## Out of scope (YAGNI)

- Other OAuth providers (Discord, GitHub) — Google only for now.
- Account "unlink Google" / password-set-from-Google-account UI. Note this is
  a real gap: `/auth/forgot-password` deliberately ignores Google-only accounts
  (they have no usable password), so a Google-only user currently has **no** way
  to set a password — they must keep using Google login. Giving them a
  "set a password" path is a future follow-up, not built now.
- Backend-driven OAuth redirect flow.
```
