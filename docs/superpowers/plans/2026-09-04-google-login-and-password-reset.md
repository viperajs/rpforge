# Google login + Password reset Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let users reset a forgotten password by email, and sign in / sign up with Google.

**Architecture:** Extend the existing auth subsystem. Password reset reuses the purpose-scoped JWT pattern (`create_email_token`), the transactional email sender, and IP rate limiting. Google login uses Google Identity Services: the frontend obtains an ID token, the backend verifies it offline with `google-auth`, then links-or-creates a `User` keyed on the Google `sub` claim.

**Tech Stack:** FastAPI, SQLAlchemy (SQLite), python-jose, bcrypt, google-auth (new), React + Vite + TS, Google Identity Services (GIS).

**Spec:** `docs/superpowers/specs/2026-09-04-google-login-and-password-reset-design.md`

## Global Constraints

- `JWT_SECRET` is the existing signing key; reset tokens reuse it with `ALGORITHM = "HS256"`. No new secret.
- Password minimum length is **6** chars (matches `/auth/register`).
- Backend tests are plain `unittest`, run with `python3 tests/test_<name>.py` from `backend/`. No pytest.
- New account credits = `TRIAL_CREDITS` (currently `0`). Do not hardcode a different number.
- Google accounts: `email_verified = True`, `password_hash` = a bcrypt sentinel that `verify_password` can never accept (never a real DB `NULL`, because SQLite can't drop the existing NOT NULL).
- `/auth/forgot-password` must return `{"ok": true}` for BOTH known and unknown emails (no account enumeration).
- Frontend runs on `http://localhost:5500`; that origin must be an Authorized JavaScript origin in Google Console (user action, already flagged).
- Env keys already set in `backend/.env` (`GOOGLE_CLIENT_ID`, `APP_FRONTEND_URL`) and `frontend-react/.env` (`VITE_GOOGLE_CLIENT_ID`). Add them to `.env.example` too.
- Client ID: `166765596863-qea77tcr3d6n5ohb0n40cstt1k389s4c.apps.googleusercontent.com`.

---

## File structure

- `backend/auth.py` — add reset-token helpers + `verify_google_id_token`.
- `backend/rate_limit.py` — add `forgot_limiter` + `limit_forgot_password`.
- `backend/email_sender.py` — add `reset_link` + `send_password_reset_email`.
- `backend/models.py` — add `google_sub`, make `password_hash` nullable, add `_migrate_google`.
- `backend/main.py` — add `/auth/forgot-password`, `/auth/reset-password`, `/auth/google` + request models.
- `backend/requirements.txt` — add `google-auth`.
- `backend/.env.example` — document new keys.
- `backend/tests/test_password_reset.py` — new suite.
- `backend/tests/test_google_login.py` — new suite.
- `frontend-react/src/lib/auth.tsx` — add `forgotPassword`, `resetPassword`, `loginWithGoogle`.
- `frontend-react/src/components/AuthModal.tsx` — forgot-password view + Google button.
- `frontend-react/src/components/GoogleButton.tsx` — GIS button (new).
- `frontend-react/src/pages/ResetPassword.tsx` — new page.
- `frontend-react/src/App.tsx` — add `/reset-password` route.
- `frontend-react/src/lib/i18n.tsx` — EN/BG copy for new strings.
- `frontend-react/.env.example` — document `VITE_GOOGLE_CLIENT_ID` (create if absent).

---

## Task 1: Password-reset tokens in `auth.py`

**Files:**
- Modify: `backend/auth.py` (after `verify_email_token`, ~line 98)
- Test: `backend/tests/test_password_reset.py` (new)

**Interfaces:**
- Produces: `create_password_reset_token(user_id: int) -> str`, `verify_password_reset_token(token: str) -> Optional[int]`, module const `PASSWORD_RESET_TOKEN_EXPIRE_MINUTES = 30`.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_password_reset.py`:

```python
"""Password-reset flow: token helpers + /auth/forgot-password + /auth/reset-password.

Run directly:  python3 tests/test_password_reset.py
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User


class ResetTokenTest(unittest.TestCase):
    def test_roundtrip(self):
        import auth
        tok = auth.create_password_reset_token(42)
        self.assertEqual(auth.verify_password_reset_token(tok), 42)

    def test_wrong_purpose_rejected(self):
        import auth
        # An email-verify token must NOT validate as a reset token.
        tok = auth.create_email_token(42)
        self.assertIsNone(auth.verify_password_reset_token(tok))

    def test_garbage_rejected(self):
        import auth
        self.assertIsNone(auth.verify_password_reset_token("not-a-jwt"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python3 tests/test_password_reset.py -k ResetTokenTest`
Expected: FAIL — `AttributeError: module 'auth' has no attribute 'create_password_reset_token'`.

- [ ] **Step 3: Write minimal implementation**

In `backend/auth.py`, after `verify_email_token` (line 98):

```python
PASSWORD_RESET_TOKEN_EXPIRE_MINUTES = 30  # reset links are short-lived


def create_password_reset_token(user_id: int) -> str:
    """Signed, single-purpose token for password-reset links (short-lived)."""
    expire = datetime.utcnow() + timedelta(minutes=PASSWORD_RESET_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "purpose": "password_reset", "exp": expire}
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGORITHM)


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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python3 tests/test_password_reset.py -k ResetTokenTest`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/auth.py backend/tests/test_password_reset.py
git commit -m "feat(auth): password-reset token helpers"
```

---

## Task 2: Forgot-password rate limiter

**Files:**
- Modify: `backend/rate_limit.py` (limiter defs ~line 62; deps ~line 91)
- Test: covered indirectly by Task 4; add a direct unit check here.

**Interfaces:**
- Produces: `forgot_limiter` (a `RateLimiter`), `limit_forgot_password(request: Request) -> None`.

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_password_reset.py`:

```python
class ForgotLimiterTest(unittest.TestCase):
    def test_limiter_exists_and_denies_after_max(self):
        from rate_limit import forgot_limiter
        forgot_limiter.reset()
        # Default RL_FORGOT_MAX is 5 per window.
        for _ in range(5):
            ok, _ = forgot_limiter.check("ip:1.2.3.4")
            self.assertTrue(ok)
        ok, _ = forgot_limiter.check("ip:1.2.3.4")
        self.assertFalse(ok)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python3 tests/test_password_reset.py -k ForgotLimiterTest`
Expected: FAIL — `ImportError: cannot import name 'forgot_limiter'`.

- [ ] **Step 3: Write minimal implementation**

In `backend/rate_limit.py`, next to `register_limiter` (line 62):

```python
forgot_limiter = RateLimiter(_int_env("RL_FORGOT_MAX", 5), _int_env("RL_FORGOT_WINDOW", 3600), "forgot-password")
```

Next to `limit_register` (after line 94):

```python
def limit_forgot_password(request: Request) -> None:
    ok, retry = forgot_limiter.check(f"ip:{client_ip(request)}")
    if not ok:
        _deny(retry, "password-reset requests")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python3 tests/test_password_reset.py -k ForgotLimiterTest`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/rate_limit.py backend/tests/test_password_reset.py
git commit -m "feat(auth): forgot-password rate limiter"
```

---

## Task 3: Password-reset email

**Files:**
- Modify: `backend/email_sender.py`
- Test: `backend/tests/test_password_reset.py`

**Interfaces:**
- Consumes: env `APP_FRONTEND_URL` (default `http://localhost:5500`).
- Produces: `reset_link(token: str) -> str`, `send_password_reset_email(to_email: str, token: str) -> bool`.

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_password_reset.py`:

```python
class ResetLinkTest(unittest.TestCase):
    def test_reset_link_points_at_frontend(self):
        import email_sender
        with mock.patch.dict(os.environ, {"APP_FRONTEND_URL": "http://localhost:5500"}):
            link = email_sender.reset_link("TOK123")
        self.assertEqual(link, "http://localhost:5500/reset-password?token=TOK123")

    def test_send_returns_false_when_no_provider(self):
        import asyncio, email_sender
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "none", "RPFORGE_ENV": "development"}):
            ok = asyncio.get_event_loop().run_until_complete(
                email_sender.send_password_reset_email("a@gmail.com", "TOK")
            )
        self.assertFalse(ok)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python3 tests/test_password_reset.py -k ResetLinkTest`
Expected: FAIL — `AttributeError: module 'email_sender' has no attribute 'reset_link'`.

- [ ] **Step 3: Write minimal implementation**

In `backend/email_sender.py`, add near `verification_link` (line 30):

```python
def _frontend_url() -> str:
    return os.getenv("APP_FRONTEND_URL", "http://localhost:5500").rstrip("/")


def reset_link(token: str) -> str:
    # Points at the FRONTEND form (user types a new password there), unlike the
    # verification link which lands on a backend HTML page.
    return f"{_frontend_url()}/reset-password?token={token}"


def _reset_html(link: str) -> str:
    return (
        "<p>You asked to reset your RP Forge password.</p>"
        f'<p><a href="{link}">Choose a new password</a></p>'
        "<p>This link expires in 30 minutes. If you didn't request it, ignore this email.</p>"
        f"<p>If the link doesn't work, paste this into your browser:<br>{link}</p>"
    )


async def send_password_reset_email(to_email: str, token: str) -> bool:
    """Send the reset email. Same provider dispatch + never-raises contract as
    send_verification_email. Returns True only when a provider accepted it."""
    provider = (os.getenv("EMAIL_PROVIDER") or "none").strip().lower()
    link = reset_link(token)

    if provider in ("", "none", "disabled"):
        if _is_dev():
            logger.warning(
                "EMAIL_PROVIDER not configured — no email sent. "
                "Password-reset link (dev only): %s", link
            )
        else:
            logger.error(
                "EMAIL_PROVIDER not configured in production — password-reset "
                "email for %s was NOT sent.", to_email
            )
        return False

    subject = "Reset your RP Forge password"
    sender = os.getenv("EMAIL_FROM", "RP Forge <onboarding@resend.dev>")
    html = _reset_html(link)
    try:
        if provider == "resend":
            return await _send_resend(sender, to_email, subject, html)
        if provider == "sendgrid":
            return await _send_sendgrid(sender, to_email, subject, html)
    except Exception:
        logger.exception("password-reset email send failed via %s", provider)
        return False

    logger.error("unknown EMAIL_PROVIDER=%r", provider)
    return False
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python3 tests/test_password_reset.py -k ResetLinkTest`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/email_sender.py backend/tests/test_password_reset.py
git commit -m "feat(auth): password-reset email sender"
```

---

## Task 4: Forgot/reset endpoints in `main.py`

**Files:**
- Modify: `backend/main.py` (imports ~line 21-43; request models ~line 147; endpoints after `/auth/verify` ~line 345)
- Test: `backend/tests/test_password_reset.py`

**Interfaces:**
- Consumes: `create_password_reset_token`, `verify_password_reset_token` (Task 1); `limit_forgot_password` (Task 2); `send_password_reset_email` (Task 3); existing `hash_password`, `verify_password`, `normalize_email`.
- Produces: `POST /auth/forgot-password {email} -> {"ok": true}`; `POST /auth/reset-password {token, new_password} -> {"ok": true}`.

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_password_reset.py`:

```python
def _client():
    import main as main_mod
    from models import get_db
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Session = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    main_mod.app.dependency_overrides[get_db] = override_db
    return TestClient(main_mod.app), Session, main_mod


class ResetEndpointTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client()
        from rate_limit import forgot_limiter, login_limiter
        forgot_limiter.reset(); login_limiter.reset()
        self.sent = []

        async def _fake_send(to_email, token):
            self.sent.append((to_email, token))
            return True

        self._p = mock.patch.object(self.main, "send_password_reset_email", _fake_send)
        self._p.start()
        # Seed a user with a real password.
        import auth
        db = self.Session()
        u = User(email="bob@gmail.com", password_hash=auth.hash_password("oldpass1"),
                 credits=0, email_verified=True)
        db.add(u); db.commit(); db.close()

    def tearDown(self):
        self._p.stop()
        self.main.app.dependency_overrides.clear()

    def test_forgot_unknown_email_still_ok_and_sends_nothing(self):
        r = self.client.post("/auth/forgot-password", json={"email": "nobody@gmail.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"ok": True})
        self.assertEqual(self.sent, [])

    def test_forgot_known_email_sends_and_still_ok(self):
        r = self.client.post("/auth/forgot-password", json={"email": "bob@gmail.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"ok": True})
        self.assertEqual(len(self.sent), 1)

    def test_reset_with_valid_token_changes_password(self):
        self.client.post("/auth/forgot-password", json={"email": "bob@gmail.com"})
        _, token = self.sent[0]
        r = self.client.post("/auth/reset-password", json={"token": token, "new_password": "newpass2"})
        self.assertEqual(r.status_code, 200, r.text)
        # New password now logs in; old one no longer does.
        ok = self.client.post("/auth/login", json={"email": "bob@gmail.com", "password": "newpass2"})
        self.assertEqual(ok.status_code, 200, ok.text)
        bad = self.client.post("/auth/login", json={"email": "bob@gmail.com", "password": "oldpass1"})
        self.assertEqual(bad.status_code, 401)

    def test_reset_short_password_rejected(self):
        self.client.post("/auth/forgot-password", json={"email": "bob@gmail.com"})
        _, token = self.sent[0]
        r = self.client.post("/auth/reset-password", json={"token": token, "new_password": "x"})
        self.assertEqual(r.status_code, 400)

    def test_reset_bad_token_rejected(self):
        r = self.client.post("/auth/reset-password", json={"token": "garbage", "new_password": "newpass2"})
        self.assertEqual(r.status_code, 400)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python3 tests/test_password_reset.py -k ResetEndpointTest`
Expected: FAIL — 404 on `/auth/forgot-password` (route not defined).

- [ ] **Step 3: Write minimal implementation**

In `backend/main.py` — extend imports:

```python
from auth import (
    hash_password, verify_password, create_access_token, get_current_user,
    create_email_token, verify_email_token,
    create_password_reset_token, verify_password_reset_token,
)
```
```python
from rate_limit import (
    limit_login, limit_register, limit_forgot_password, make_generation_limiter,
    limit_deploy_exchange, limit_deploy_companion, make_deploy_limiter,
)
```
```python
from email_sender import send_verification_email, send_password_reset_email
```

Add request models near `LoginRequest` (line 151):

```python
class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str
```

Add endpoints after `/auth/verify` (after line 345):

```python
@app.post("/auth/forgot-password", tags=["auth"])
async def forgot_password(
    req: ForgotPasswordRequest,
    request: Request,
    _: None = Depends(limit_forgot_password),
    db: Session = Depends(get_db),
):
    """Always returns {"ok": true} so an attacker can't tell which emails are
    registered. Sends a reset link to any existing account. (For a Google-only
    account this doubles as a "set your first password" path — harmless, since it
    requires control of the inbox — and closes the no-password gap.)"""
    email = normalize_email(req.email)
    user = db.query(User).filter(User.email == email).first()
    if user:
        token = create_password_reset_token(user.id)
        emailed = await send_password_reset_email(user.email, token)
        logger.info("password-reset email sent=%s for user %s", emailed, user.id)
    return {"ok": True}


@app.post("/auth/reset-password", tags=["auth"])
async def reset_password(req: ResetPasswordRequest, db: Session = Depends(get_db)):
    user_id = verify_password_reset_token(req.token)
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link")
    if len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link")
    user.password_hash = hash_password(req.new_password)
    db.commit()
    return {"ok": True}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python3 tests/test_password_reset.py`
Expected: PASS (all suites).

- [ ] **Step 5: Commit**

```bash
git add backend/main.py backend/tests/test_password_reset.py
git commit -m "feat(auth): forgot-password + reset-password endpoints"
```

---

## Task 5: Frontend password-reset UI

**Files:**
- Modify: `frontend-react/src/lib/auth.tsx` (add helpers to context)
- Modify: `frontend-react/src/components/AuthModal.tsx` (forgot-password view)
- Create: `frontend-react/src/pages/ResetPassword.tsx`
- Modify: `frontend-react/src/App.tsx` (route + import)
- Modify: `frontend-react/src/lib/i18n.tsx` (EN + BG strings)

**Interfaces:**
- Consumes: `POST /auth/forgot-password`, `POST /auth/reset-password` (Task 4).
- Produces: `useAuth().forgotPassword(email)`, `useAuth().resetPassword(token, newPassword)`.

- [ ] **Step 1: Add auth-context helpers**

In `frontend-react/src/lib/auth.tsx`, extend `AuthContextValue`:

```tsx
  forgotPassword: (email: string) => Promise<void>;
  resetPassword: (token: string, newPassword: string) => Promise<void>;
```

Add the implementations inside `AuthProvider` (near `register`):

```tsx
  const forgotPassword = useCallback(async (email: string): Promise<void> => {
    await apiFetch('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
    });
  }, []);

  const resetPassword = useCallback(async (token: string, newPassword: string): Promise<void> => {
    await apiFetch('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token, new_password: newPassword }),
    });
  }, []);
```

Add both to the provider `value={{ ... }}`.

- [ ] **Step 2: Add i18n strings**

In `frontend-react/src/lib/i18n.tsx`, add to the `EN` dict (near the `auth.*` block):

```tsx
  'auth.forgot': 'Forgot password?',
  'auth.forgotTitle': 'Reset your password',
  'auth.forgotSubtitle': "Enter your email and we'll send a reset link.",
  'auth.sendResetLink': 'Send reset link',
  'auth.resetSent': 'If that email is registered, a reset link is on its way.',
  'auth.backToLogin': 'Back to log in',
  'auth.newPassword': 'New password',
  'auth.confirmPassword': 'Confirm password',
  'auth.resetTitle': 'Choose a new password',
  'auth.passwordsMismatch': 'Passwords do not match',
  'auth.resetDone': 'Password updated. Please log in with your new password.',
  'auth.resetInvalid': 'This reset link is invalid or has expired.',
  'auth.or': 'or',
  'auth.google': 'Continue with Google',
```

Add the matching `BG` dict entries:

```tsx
  'auth.forgot': 'Забравена парола?',
  'auth.forgotTitle': 'Възстанови паролата си',
  'auth.forgotSubtitle': 'Въведи имейла си и ще ти изпратим линк за възстановяване.',
  'auth.sendResetLink': 'Изпрати линк',
  'auth.resetSent': 'Ако имейлът е регистриран, линк за възстановяване е на път.',
  'auth.backToLogin': 'Обратно към вход',
  'auth.newPassword': 'Нова парола',
  'auth.confirmPassword': 'Потвърди паролата',
  'auth.resetTitle': 'Избери нова парола',
  'auth.passwordsMismatch': 'Паролите не съвпадат',
  'auth.resetDone': 'Паролата е обновена. Влез с новата парола.',
  'auth.resetInvalid': 'Този линк е невалиден или е изтекъл.',
  'auth.or': 'или',
  'auth.google': 'Продължи с Google',
```

- [ ] **Step 3: Add the forgot-password view to `AuthModal.tsx`**

Extend the `mode` prop type to include `'forgot'`:

```tsx
  mode: 'login' | 'register' | 'forgot' | null;
```

Add local state + handler in the component:

```tsx
  const { login, register, forgotPassword } = useAuth();
  const [resetMsg, setResetMsg] = useState('');

  async function handleForgot(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      await forgotPassword(email);
      setResetMsg(t('auth.resetSent'));
    } catch (err: any) {
      // Still show the neutral message — never reveal whether the email exists.
      setResetMsg(t('auth.resetSent'));
    } finally {
      setBusy(false);
    }
  }
```

Under the login form (after the submit button, before `</form>`), add the link — only in login mode:

```tsx
{mode === 'login' && (
  <button type="button" onClick={() => onSwitchMode('forgot')}
    className="text-xs text-[#71717a] hover:text-[#f0f0f5] w-full text-center mt-2">
    {t('auth.forgot')}
  </button>
)}
```

Render the forgot view when `mode === 'forgot'` (replace the tab bar + form for this mode) — a single email field, `handleForgot`, the `resetMsg` neutral notice, and a "Back to log in" button that calls `onSwitchMode('login')`. Reuse `field-label`, `input-dark`, `btn-primary` classes exactly as the existing form does.

- [ ] **Step 4: Create the ResetPassword page**

Create `frontend-react/src/pages/ResetPassword.tsx`:

```tsx
import { useState, FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../lib/auth';
import { useT } from '../lib/i18n';
import { useToast } from '../lib/toast';

export default function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const { resetPassword } = useAuth();
  const t = useT();
  const { show } = useToast();
  const nav = useNavigate();
  const [pw, setPw] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    if (pw !== confirm) { setError(t('auth.passwordsMismatch')); return; }
    setBusy(true);
    try {
      await resetPassword(token, pw);
      show(t('auth.resetDone'), 'success');
      nav('/');
    } catch (err: any) {
      setError(err?.message || t('auth.resetInvalid'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-md mx-auto mt-16 px-4">
      <h1 className="text-2xl font-bold font-display mb-6">{t('auth.resetTitle')}</h1>
      {!token ? (
        <p className="text-red-400 text-sm">{t('auth.resetInvalid')}</p>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="field-label">{t('auth.newPassword')}</label>
            <input type="password" required value={pw} onChange={(e) => setPw(e.target.value)}
                   placeholder="••••••••" className="input-dark" />
          </div>
          <div>
            <label className="field-label">{t('auth.confirmPassword')}</label>
            <input type="password" required value={confirm} onChange={(e) => setConfirm(e.target.value)}
                   placeholder="••••••••" className="input-dark" />
          </div>
          <button type="submit" disabled={busy} className="btn-primary w-full justify-center">
            {busy ? '…' : t('auth.resetTitle')}
          </button>
          {error && <p className="text-center text-xs text-red-400">{error}</p>}
        </form>
      )}
    </div>
  );
}
```

- [ ] **Step 5: Wire the route**

In `frontend-react/src/App.tsx`, add the import and route:

```tsx
import ResetPassword from './pages/ResetPassword';
```
```tsx
            <Route path="/reset-password" element={<ResetPassword />} />
```
(place it above the `path="*"` catch-all.)

- [ ] **Step 6: Verify the build**

Run: `cd frontend-react && npm run build`
Expected: `tsc -b && vite build` succeeds with no type errors.

- [ ] **Step 7: Commit**

```bash
git add frontend-react/src/lib/auth.tsx frontend-react/src/components/AuthModal.tsx \
        frontend-react/src/pages/ResetPassword.tsx frontend-react/src/App.tsx \
        frontend-react/src/lib/i18n.tsx
git commit -m "feat(ui): forgot-password flow + reset-password page"
```

---

## Task 6: `google_sub` column + nullable password + migration

**Files:**
- Modify: `backend/models.py` (`User` model line 22-41; `create_tables` line 169; add `_migrate_google`)
- Test: `backend/tests/test_google_login.py` (new)

**Interfaces:**
- Produces: `User.google_sub` column; `User.password_hash` nullable; `_migrate_google(engine)`.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_google_login.py`:

```python
"""Google login: model migration, ID-token verify wrapper, /auth/google.

Run directly:  python3 tests/test_google_login.py
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, _migrate_google


class MigrationTest(unittest.TestCase):
    def test_adds_google_sub_to_preexisting_table(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        # Simulate an old users table WITHOUT google_sub.
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR, "
                "password_hash VARCHAR, credits INTEGER DEFAULT 0, "
                "email_verified BOOLEAN DEFAULT 0)"
            ))
        _migrate_google(engine)
        cols = [c["name"] for c in inspect(engine).get_columns("users")]
        self.assertIn("google_sub", cols)

    def test_migration_idempotent(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=engine)  # already has google_sub
        _migrate_google(engine)  # must not raise
        cols = [c["name"] for c in inspect(engine).get_columns("users")]
        self.assertIn("google_sub", cols)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python3 tests/test_google_login.py -k MigrationTest`
Expected: FAIL — `ImportError: cannot import name '_migrate_google'`.

- [ ] **Step 3: Write minimal implementation**

In `backend/models.py`, in the `User` model:
- change `password_hash = Column(String, nullable=False)` → `password_hash = Column(String, nullable=True)`
- add after `email_verified`:

```python
    # Set for accounts that signed in with Google (the stable Google `sub`
    # claim). Used to link/find the account instead of email, which can change.
    google_sub = Column(String, unique=True, index=True, nullable=True)
```

In `create_tables` (line 169), add the call:

```python
def create_tables():
    Base.metadata.create_all(bind=engine)
    _migrate_credits(engine)
    _migrate_security(engine)
    _migrate_generation_tiers(engine)
    _migrate_google(engine)
```

Add the migration function (after `_migrate_generation_tiers`):

```python
def _migrate_google(target_engine):
    """One-time additive migration: add `google_sub` to a pre-existing users
    table. Idempotent — added only if absent. Note: SQLite cannot DROP the
    existing NOT NULL on password_hash, so Google-only accounts store a bcrypt
    sentinel (see main.py) rather than a real NULL."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "users" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("users")]
    if "google_sub" in columns:
        return
    with target_engine.begin() as conn:
        conn.execute(text("ALTER TABLE users ADD COLUMN google_sub VARCHAR"))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python3 tests/test_google_login.py -k MigrationTest`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/models.py backend/tests/test_google_login.py
git commit -m "feat(auth): google_sub column + migration, nullable password_hash"
```

---

## Task 7: `google-auth` dependency + ID-token verify wrapper

**Files:**
- Modify: `backend/requirements.txt`
- Modify: `backend/auth.py`
- Test: `backend/tests/test_google_login.py`

**Interfaces:**
- Produces: `verify_google_id_token(credential: str) -> Optional[dict]` — returns the verified token claims (`sub`, `email`, `email_verified`, …) or `None` on any failure.

- [ ] **Step 1: Add the dependency**

In `backend/requirements.txt` add a line:

```
google-auth==2.34.0
```

Run: `cd backend && pip3 install google-auth==2.34.0`

- [ ] **Step 2: Write the failing test**

Append to `backend/tests/test_google_login.py`:

```python
class VerifyTokenTest(unittest.TestCase):
    def test_valid_token_returns_claims(self):
        import auth
        claims = {"sub": "G123", "email": "x@gmail.com", "email_verified": True}
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid"}), \
             mock.patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims):
            out = auth.verify_google_id_token("any-credential")
        self.assertEqual(out["sub"], "G123")

    def test_invalid_token_returns_none(self):
        import auth
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid"}), \
             mock.patch("google.oauth2.id_token.verify_oauth2_token", side_effect=ValueError("bad")):
            self.assertIsNone(auth.verify_google_id_token("bad"))
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && python3 tests/test_google_login.py -k VerifyTokenTest`
Expected: FAIL — `AttributeError: module 'auth' has no attribute 'verify_google_id_token'`.

- [ ] **Step 4: Write minimal implementation**

In `backend/auth.py`, add at the end:

```python
def verify_google_id_token(credential: str) -> Optional[dict]:
    """Verify a Google Identity Services ID token offline against Google's
    public keys. Returns the token's claims dict on success, else None.

    Checks signature, expiry, issuer, and that `aud` == our GOOGLE_CLIENT_ID.
    Imported lazily so the app runs without google-auth if Google login is unused.
    """
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    if not client_id:
        return None
    try:
        from google.oauth2 import id_token as google_id_token
        from google.auth.transport import requests as google_requests
        claims = google_id_token.verify_oauth2_token(
            credential, google_requests.Request(), client_id
        )
    except Exception:
        return None
    return claims
```

Note: the test patches `google.oauth2.id_token.verify_oauth2_token` directly, so `google.auth.transport.requests.Request()` still runs — that constructor is cheap and offline, so the test needs no extra mock.

- [ ] **Step 5: Run test to verify it passes**

Run: `cd backend && python3 tests/test_google_login.py -k VerifyTokenTest`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/requirements.txt backend/auth.py backend/tests/test_google_login.py
git commit -m "feat(auth): google-auth dependency + ID-token verify wrapper"
```

---

## Task 8: `/auth/google` endpoint

**Files:**
- Modify: `backend/main.py` (imports; request model; endpoint after `/auth/login`)
- Test: `backend/tests/test_google_login.py`

**Interfaces:**
- Consumes: `verify_google_id_token` (Task 7); `User.google_sub` (Task 6); existing `hash_password`, `create_access_token`, `normalize_email`, `client_ip`, `TRIAL_CREDITS`, `_user_dict`, `limit_login`.
- Produces: `POST /auth/google {credential} -> {access_token, token_type, user}`.

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_google_login.py`:

```python
import secrets as _secrets


def _client():
    import main as main_mod
    from models import get_db
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Session = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    main_mod.app.dependency_overrides[get_db] = override_db
    return TestClient(main_mod.app), Session, main_mod


class GoogleEndpointTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client()
        from rate_limit import login_limiter
        login_limiter.reset()

    def tearDown(self):
        self.main.app.dependency_overrides.clear()

    def _patch_verify(self, claims):
        return mock.patch.object(self.main, "verify_google_id_token", return_value=claims)

    def test_new_google_account_created_verified_zero_credits(self):
        claims = {"sub": "G1", "email": "new@gmail.com", "email_verified": True}
        with self._patch_verify(claims):
            r = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("access_token", r.json())
        db = self.Session()
        u = db.query(User).filter(User.email == "new@gmail.com").first()
        self.assertTrue(u.email_verified)
        self.assertEqual(u.credits, 0)
        self.assertEqual(u.google_sub, "G1")
        # The sentinel password can never be logged in with.
        import auth
        self.assertFalse(auth.verify_password("", u.password_hash))
        db.close()

    def test_existing_password_account_is_linked(self):
        import auth
        db = self.Session()
        db.add(User(email="bob@gmail.com", password_hash=auth.hash_password("pw123456"),
                    credits=5, email_verified=True))
        db.commit(); db.close()
        claims = {"sub": "G2", "email": "bob@gmail.com", "email_verified": True}
        with self._patch_verify(claims):
            r = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(r.status_code, 200, r.text)
        db = self.Session()
        rows = db.query(User).filter(User.email == "bob@gmail.com").all()
        self.assertEqual(len(rows), 1)          # linked, not duplicated
        self.assertEqual(rows[0].google_sub, "G2")
        self.assertEqual(rows[0].credits, 5)    # existing credits untouched
        db.close()

    def test_invalid_token_rejected(self):
        with self._patch_verify(None):
            r = self.client.post("/auth/google", json={"credential": "bad"})
        self.assertEqual(r.status_code, 401)

    def test_unverified_google_email_rejected(self):
        claims = {"sub": "G3", "email": "x@gmail.com", "email_verified": False}
        with self._patch_verify(claims):
            r = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(r.status_code, 400)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python3 tests/test_google_login.py -k GoogleEndpointTest`
Expected: FAIL — 404 (route not defined).

- [ ] **Step 3: Write minimal implementation**

In `backend/main.py` extend the auth import to add `verify_google_id_token`:

```python
from auth import (
    hash_password, verify_password, create_access_token, get_current_user,
    create_email_token, verify_email_token,
    create_password_reset_token, verify_password_reset_token,
    verify_google_id_token,
)
```

Add `import secrets` near the top imports if not present.

Add request model near `LoginRequest`:

```python
class GoogleAuthRequest(BaseModel):
    credential: str
```

Add the endpoint after `/auth/login` (after line 308):

```python
@app.post("/auth/google", tags=["auth"])
async def google_auth(
    req: GoogleAuthRequest,
    request: Request,
    _: None = Depends(limit_login),
    db: Session = Depends(get_db),
):
    claims = verify_google_id_token(req.credential)
    if not claims:
        raise HTTPException(status_code=401, detail="Invalid Google credential")
    if not claims.get("email_verified"):
        raise HTTPException(status_code=400, detail="Google email is not verified")

    sub = str(claims.get("sub"))
    email = normalize_email(claims.get("email") or "")

    user = db.query(User).filter(User.google_sub == sub).first()
    if user is None:
        user = db.query(User).filter(User.email == email).first()
        if user is not None:
            # Existing password account with the same email → link it.
            user.google_sub = sub
        else:
            # Brand-new Google-only account. Store a bcrypt sentinel of a random
            # secret so the NOT NULL constraint on old SQLite DBs is satisfied and
            # verify_password can never accept it (no real password exists).
            user = User(
                email=email,
                password_hash=hash_password(secrets.token_urlsafe(32)),
                google_sub=sub,
                credits=TRIAL_CREDITS,
                email_verified=True,
                signup_ip=client_ip(request),
            )
            db.add(user)
        db.commit()
        db.refresh(user)

    token = create_access_token({"sub": user.id})
    return {"access_token": token, "token_type": "bearer", "user": _user_dict(user)}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python3 tests/test_google_login.py`
Expected: PASS (all suites).

- [ ] **Step 5: Run the full backend suite (no regressions)**

Run: `cd backend && for t in tests/test_*.py; do echo "== $t =="; python3 "$t" || break; done`
Expected: every suite passes.

- [ ] **Step 6: Commit**

```bash
git add backend/main.py backend/tests/test_google_login.py
git commit -m "feat(auth): /auth/google login endpoint (GIS ID token)"
```

---

## Task 9: Frontend Google button

**Files:**
- Create: `frontend-react/src/components/GoogleButton.tsx`
- Modify: `frontend-react/src/lib/auth.tsx` (add `loginWithGoogle`)
- Modify: `frontend-react/src/components/AuthModal.tsx` (render the button + divider)
- Modify: `frontend-react/.env.example` (create/append `VITE_GOOGLE_CLIENT_ID`)

**Interfaces:**
- Consumes: `POST /auth/google` (Task 8); env `VITE_GOOGLE_CLIENT_ID`.
- Produces: `useAuth().loginWithGoogle(credential)`; `<GoogleButton onCredential={fn} />`.

- [ ] **Step 1: Add the auth-context helper**

In `frontend-react/src/lib/auth.tsx`, add to `AuthContextValue`:

```tsx
  loginWithGoogle: (credential: string) => Promise<User>;
```

Implement in `AuthProvider` (near `login`):

```tsx
  const loginWithGoogle = useCallback(async (credential: string): Promise<User> => {
    const data = await apiFetch<{ access_token: string; user: User }>('/auth/google', {
      method: 'POST',
      body: JSON.stringify({ credential }),
    });
    persist(data.access_token, data.user);
    return data.user;
  }, []);
```

Add it to the provider `value`.

- [ ] **Step 2: Create the GoogleButton component**

Create `frontend-react/src/components/GoogleButton.tsx`. It loads the GIS script once, initializes with the client id, and renders Google's button. On callback it hands the `credential` up:

```tsx
import { useEffect, useRef } from 'react';

const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;
const GSI_SRC = 'https://accounts.google.com/gsi/client';

declare global {
  interface Window { google?: any; }
}

function loadGsi(): Promise<void> {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.id) return resolve();
    const existing = document.querySelector(`script[src="${GSI_SRC}"]`);
    if (existing) { existing.addEventListener('load', () => resolve()); return; }
    const s = document.createElement('script');
    s.src = GSI_SRC; s.async = true; s.defer = true;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error('Failed to load Google script'));
    document.head.appendChild(s);
  });
}

export default function GoogleButton({ onCredential }: { onCredential: (c: string) => void }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!CLIENT_ID) return;  // not configured → render nothing
    let cancelled = false;
    loadGsi().then(() => {
      if (cancelled || !ref.current || !window.google) return;
      window.google.accounts.id.initialize({
        client_id: CLIENT_ID,
        callback: (resp: { credential: string }) => onCredential(resp.credential),
      });
      window.google.accounts.id.renderButton(ref.current, {
        theme: 'outline', size: 'large', width: 320, text: 'continue_with',
      });
    }).catch(() => { /* network/script failure — button just won't show */ });
    return () => { cancelled = true; };
  }, [onCredential]);

  if (!CLIENT_ID) return null;
  return <div ref={ref} className="flex justify-center" />;
}
```

- [ ] **Step 3: Render the button in `AuthModal.tsx`**

Import it and `loginWithGoogle`:

```tsx
import GoogleButton from './GoogleButton';
```
```tsx
  const { login, register, forgotPassword, loginWithGoogle } = useAuth();
```

Add a handler:

```tsx
  async function handleGoogle(credential: string) {
    setBusy(true); setError('');
    try {
      await loginWithGoogle(credential);
      show('Welcome to RP Forge!', 'success');
      onSuccess?.();
      onClose();
    } catch (err: any) {
      setError(err?.message || 'Google sign-in failed');
    } finally {
      setBusy(false);
    }
  }
```

Below the email/password form (only for `login`/`register` modes, not `forgot`), add a divider + the button:

```tsx
{mode !== 'forgot' && (
  <>
    <div className="flex items-center gap-3 my-4">
      <span className="h-px flex-1 bg-white/[0.07]" />
      <span className="text-xs text-[#71717a]">{t('auth.or')}</span>
      <span className="h-px flex-1 bg-white/[0.07]" />
    </div>
    <GoogleButton onCredential={handleGoogle} />
  </>
)}
```

- [ ] **Step 4: Document the env key**

Create or append `frontend-react/.env.example`:

```
VITE_GOOGLE_CLIENT_ID=your-google-oauth-client-id.apps.googleusercontent.com
```

- [ ] **Step 5: Verify the build**

Run: `cd frontend-react && npm run build`
Expected: succeeds with no type errors.

- [ ] **Step 6: Commit**

```bash
git add frontend-react/src/components/GoogleButton.tsx frontend-react/src/lib/auth.tsx \
        frontend-react/src/components/AuthModal.tsx frontend-react/.env.example
git commit -m "feat(ui): Google sign-in button (GIS) in auth modal"
```

---

## Task 10: Document config in `.env.example`

**Files:**
- Modify: `backend/.env.example`

- [ ] **Step 1: Add the new backend keys**

Append to `backend/.env.example`:

```
# Google login (Google Identity Services): OAuth Web client id (public — also
# set VITE_GOOGLE_CLIENT_ID in frontend-react/.env). No client secret needed.
GOOGLE_CLIENT_ID=
# Public origin of the React frontend — used for password-reset links.
APP_FRONTEND_URL=http://localhost:5500
# Optional forgot-password rate limit (defaults shown).
RL_FORGOT_MAX=5
RL_FORGOT_WINDOW=3600
```

- [ ] **Step 2: Commit**

```bash
git add backend/.env.example
git commit -m "docs: document Google + reset env keys in .env.example"
```

---

## Self-review notes

- **Spec coverage:** Part 1 (reset) → Tasks 1-5, 10. Part 2 (Google) → Tasks 6-9, 10. Google Cloud setup is a user prerequisite (already flagged), not a code task.
- **Enumeration safety:** Task 4 returns `{ok:true}` for known+unknown emails; Task 5 shows the neutral message on both success and error.
- **Sentinel password:** defined in Task 8, asserted un-loginnable in Task 8's test; nullable column in Task 6.
- **Type consistency:** `verify_google_id_token` (Tasks 7, 8), `google_sub` (Tasks 6, 8), `loginWithGoogle` (Tasks 8-frontend, 9), `forgotPassword`/`resetPassword` (Task 5) — names consistent across tasks.
- **Manual verification** (not automatable — needs a browser + real Google): after Tasks 5 & 9, run all three servers, confirm the Google button signs in and the reset email link opens `/reset-password` and updates the password. Requires `http://localhost:5500` in Google Console authorized origins.
```
