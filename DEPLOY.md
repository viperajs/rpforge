# Going live on Render (real payments)

This takes RP Forge from local test mode to a public site that accepts real
card payments. Follow the steps in order — a few must be done in the Stripe and
Render dashboards (only you can, they need your logins).

## What's already handled in code
- `models.py` now supports Postgres (normalizes Render's `postgres://` URL and
  drops the SQLite-only `check_same_thread` arg).
- `psycopg2-binary` is in `backend/requirements.txt`.
- `render.yaml` blueprint: Postgres + backend + frontend, with prod env vars.
- CORS, checkout `success_url`/`cancel_url`, and `VITE_API_URL` are all
  environment/request-driven — no code edits needed to change domains.

## Step 1 — Push the repo to GitHub
Render deploys from a Git repo. `render.yaml` and the code changes must be on
your default branch (`main`). Your `.env` files are gitignored, so **no secrets
are committed** — you paste them into Render later.

## Step 2 — Create the services from the blueprint
Render Dashboard → **New → Blueprint** → pick this repo → **Apply**.
Render reads `render.yaml` and creates: `rpforge-db`, `rpforge-backend`,
`rpforge-frontend`. It will prompt for every `sync: false` secret (Step 4).

> If Render can't use the names `rpforge-backend` / `rpforge-frontend` (already
> taken globally), it appends a suffix. If so, note the real URLs and fix the
> three URL vars in Step 5.

## Step 3 — Get your LIVE Stripe keys
In Stripe, toggle **Test mode → OFF** (top-right), then:
- **Developers → API keys** → copy the **live** secret key (`sk_live_…`).
- Leave this tab open; you'll add the webhook secret in Step 6.

## Step 4 — Paste secrets into the backend service
On the `rpforge-backend` service → **Environment**, set:

| Key | Value |
|-----|-------|
| `STRIPE_SECRET_KEY` | your `sk_live_…` |
| `ANTHROPIC_API_KEY` | your Anthropic key (ScriptForge) |
| `RESEND_API_KEY` | your Resend API key (see Step 7) |
| `EMAIL_FROM` | e.g. `RP Forge <noreply@yourdomain.com>` |
| `STRIPE_WEBHOOK_SECRET` | fill in Step 6 |

`DATABASE_URL`, `JWT_SECRET`, `RPFORGE_ENV`, `APP_BASE_URL`, `CORS_ORIGINS`,
`EMAIL_PROVIDER` are set automatically by the blueprint.

## Step 5 — Confirm the URLs match
Once deployed, your real URLs are on each service's page. They must agree:
- backend `CORS_ORIGINS` = the frontend's URL
- backend `APP_BASE_URL`  = the backend's own URL
- frontend `VITE_API_URL` = the backend's URL

If any differ from the predicted `*.onrender.com`, edit them and redeploy. The
frontend must be **rebuilt** after changing `VITE_API_URL` (it's baked in at
build time) — trigger a manual deploy of `rpforge-frontend`.

## Step 6 — Register the live Stripe webhook (this is what grants credits)
Stripe (live mode) → **Developers → Webhooks → Add endpoint**:
- Endpoint URL: `https://<your-backend>.onrender.com/stripe/webhook`
- Events: **`checkout.session.completed`**
- Create, then copy the **Signing secret** (`whsec_…`).
- Put it in backend env as `STRIPE_WEBHOOK_SECRET` → save (backend redeploys).

Without this, payments succeed but **no credits are granted** — the whole point
of this step.

## Step 7 — Email provider (mandatory, not optional)
New users sign up **unverified**, and unverified users **cannot spend credits**.
With no email provider the verification link is only logged server-side, so real
customers would be stuck. Create a free [Resend](https://resend.com) account,
verify your sending domain, create an API key → that's `RESEND_API_KEY`, and set
`EMAIL_FROM` to an address on the verified domain.

## Step 8 — Smoke test the real flow
1. Open the frontend URL, register a real account, verify via the email you get.
2. Buy the Starter pack with a **real card** (this charges real money now).
3. After redirect, your balance should increase — that confirms the webhook.
   If it doesn't: Stripe → Webhooks → your endpoint → check delivery attempts
   for errors (usually a URL typo or a mismatched `whsec_`).

## Step 9 — Security settings (admin two-factor, client IP)
Set these on `rpforge-backend` **before** the first admin opens `/admin` after
the 2026-10 security release:
- `ADMIN_MFA_KEY` — any random string of 32+ characters
  (`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`). It
  encrypts the admins' authenticator secrets; adding or changing it after an
  admin has set up 2FA makes that setup unreadable (fix: run
  `python3 tools/admin_2fa_reset.py --email you@example.com` in the Render Shell
  and set 2FA up again).
- `CLIENT_IP_HEADER=cf-connecting-ip` — the visitor's real IP from Cloudflare,
  for every per-IP limit and the audit log. After deploying, open Admin →
  Security → **Connection check**: "Your IP as the server sees it" must be your
  own IP.
- The backend now needs Python 3.10+ (`PYTHON_VERSION` 3.12.8 already is).

Then open `/admin`: confirm your password, scan the QR code with an
authenticator app (Google Authenticator, 1Password, Authy…), enter the code,
and store the 10 backup codes somewhere safe. Every later visit asks for a
code; credit grants, trials, admin rights and deletions ask for a fresh one.

## Ongoing notes
- **Custom domain**: add it on both Render services, then update the three URL
  vars + the Stripe webhook URL to the custom domain and redeploy.
- **Lost authenticator**: unlock with one of your backup codes, then Admin →
  Security → **Replace authenticator** and scan the new QR code. No backup
  codes left: run `python3 tools/admin_2fa_reset.py --email …` in the Render
  Shell.
- **Refunds/disputes** reduce your Stripe balance but do **not** auto-remove
  granted credits — handle those manually (admin panel) if needed.
- Keep `sk_live_` keys out of the repo and out of screenshots.
