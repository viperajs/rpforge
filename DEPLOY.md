# Going live on Render (real payments)

This takes RP Forge from local test mode to a public site that accepts real
card payments. Follow the steps in order — a few must be done in the Stripe and
Render dashboards (only you can, they need your logins).

## What's already handled in code
- `models.py` now supports Postgres (normalizes Render's `postgres://` URL and
  drops the SQLite-only `check_same_thread` arg).
- `psycopg2-binary` is in `backend/requirements.txt`.
- `render.yaml` blueprint: Postgres + backend, with prod env vars. The frontend
  is a Vercel project (root directory `frontend-react`, `VITE_API_URL` = the
  backend's URL), served at `https://www.rpforge.co`.
- CORS, checkout `success_url`/`cancel_url`, and `VITE_API_URL` are all
  environment/request-driven — no code edits needed to change domains.

## Step 1 — Push the repo to GitHub
Render deploys from a Git repo. `render.yaml` and the code changes must be on
your default branch (`main`). Your `.env` files are gitignored, so **no secrets
are committed** — you paste them into Render later.

## Step 2 — Create the services from the blueprint
Render Dashboard → **New → Blueprint** → pick this repo → **Apply**.
Render reads `render.yaml` and creates `rpforge-db` and `rpforge-backend`. It
will prompt for every `sync: false` secret (Step 4).

> The live backend answers at `https://rpforge.onrender.com`. If a new service
> gets another URL, fix the URL vars in Step 5.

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
| `RPFORGE_PRO_MODEL` | leave unset. `claude-sonnet-5-5` puts Pro back on the model before it; the service restarts and nothing else changes |
| `RPFORGE_2_MODEL` | leave unset. `claude-opus-5-5` puts RPForge 2.0 back on the model before it (also the one to use if the Anthropic organization has zero data retention) |
| `RESEND_API_KEY` | your Resend API key (see Step 7) |
| `EMAIL_FROM` | e.g. `RP Forge <noreply@yourdomain.com>` |
| `STRIPE_WEBHOOK_SECRET` | fill in Step 6 |

`DATABASE_URL`, `JWT_SECRET`, `RPFORGE_ENV`, `APP_BASE_URL`, `CORS_ORIGINS`,
`EMAIL_PROVIDER` are set automatically by the blueprint, and so are
`API_DOCS` = `0` (no public `/docs`, `/redoc` or `/openapi.json`) and
`LEGACY_API` = `off` (the API-only endpoints the site no longer calls answer
410). A service made before 2026-11-18 does not have those two: add them by
hand under **Environment**, and check that its health check path is `/health`.

## Step 5 — Confirm the URLs match
Once deployed, your real URLs are on each service's page. They must agree:
- backend `CORS_ORIGINS` = the frontend's origins
  (`https://www.rpforge.co,https://rpforge.co`) — any other value and the
  browser blocks every request the site makes
- backend `APP_FRONTEND_URL` = `https://www.rpforge.co`
- backend `APP_BASE_URL`  = the backend's own URL
- Vercel `VITE_API_URL` = the backend's URL

If any differ, edit them and redeploy. The frontend must be **rebuilt** after
changing `VITE_API_URL` (it's baked in at build time) — redeploy it in Vercel.
Vercel preview deployments need `CORS_ORIGIN_REGEX` on the backend (a regex
their origins match; see `backend/.env.example`).

## Step 6 — Register the live Stripe webhook (this is what grants credits)
Stripe (live mode) → **Developers → Webhooks → Add endpoint**:
- Endpoint URL: `https://<your-backend>.onrender.com/stripe/webhook`
- Events: `checkout.session.completed`, `checkout.session.async_payment_succeeded`,
  `checkout.session.expired`, `invoice.paid`, `invoice.payment_failed`,
  `customer.subscription.created`, `customer.subscription.updated`,
  `customer.subscription.deleted`, `charge.refunded`, `charge.dispute.created`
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
  own IP. The panel also tests the header itself: it sends one request with a
  made-up address in it and must answer in green ("Checked: … a visitor cannot
  set it"). A red notice there means requests reach the backend without the
  proxy that sets the header, and every per-IP limit can be bypassed — fix the
  routing before relying on them.
- The backend now needs Python 3.10+ (`PYTHON_VERSION` 3.12.8 already is).

Then open `/admin`: confirm your password, scan the QR code with an
authenticator app (Google Authenticator, 1Password, Authy…), enter the code,
and store the 10 backup codes somewhere safe. Every later visit asks for a
code; credit grants, trials, admin rights and deletions ask for a fresh one.

## Abuse guard (2026-11-15)
Nothing to set: every threshold has a default (`backend/abuse_config.py`,
listed in `backend/.env.example`), and a value set on the service applies after
the restart that saves it. Worth knowing:
- The emails about automatic suspensions and paying accounts over their
  refunded-runs budget go to every admin account's address, or to
  `ABUSE_ALERT_EMAILS` (comma-separated) when it is set. They need the email
  provider of Step 7.
- Blocked accounts and the strikes behind them are in Admin → Abuse
  (`/admin/abuse`): unsuspend, ban and clear strikes ask for a fresh code.
- The guard's counters (calls per 10 minutes, calls running, strikes, budgets)
  are in the database, so they hold across deploys. With more workers or
  instances an account's own limits still hold (each admission locks the
  account's row first), but the per-network ones — calls running and per 10
  minutes from one IP — could be passed by requests landing on two workers at
  the same moment. The service runs one instance with one uvicorn worker
  (`render.yaml`: no `--workers`; uvicorn reads `WEB_CONCURRENCY` when it is
  set — keep it unset). The older per-minute request limiters are in memory,
  per process.

## Ongoing notes
- **Health check**: the Render service's health check path must be `/health`
  (Settings → Health & Alerts): `API_DOCS=0`, which the blueprint sets, turns
  off the public `/docs`, `/redoc` and `/openapi.json`, so a health check
  still pointed at `/docs` would fail every deploy. After a deploy,
  `curl -s -o /dev/null -w "%{http_code}" https://<your-backend>/docs` must
  print `404`, and the same for `/openapi.json`.
- **Legacy API**: `LEGACY_API=off` (the blueprint's value, and the code's own
  default in production) retires `/generate/script`, `/generate/script/stream`,
  `/generate/script/chat`, `/generate/convert`, `/convert/stream`,
  `/generate/convert/zip` and `/generate/expand-prompt` — each answers 410.
  The site calls none of them. `LEGACY_API=on` brings them back.
- **Deploys while a build is running**: set the service's **Max shutdown
  delay** to 300 seconds (Settings → Deploy; `maxShutdownDelaySeconds` in
  `render.yaml`) and keep the start command's
  `--timeout-graceful-shutdown 200` (also in `render.yaml`; a service made
  before 2026-11-30 has the old command — change it in Settings → Start
  Command). A chat build is a job of the server's own
  (`backend/generation_jobs.py`): a deploy gives the running ones four of
  those five minutes to end; one still running then keeps its credit hold
  and its place in the chat and is started again by the new instance
  (`job … starts again` in the logs), at most once more. A build killed
  without that mark (an out-of-memory restart) is started again too, about
  90 seconds after its old instance stops answering. One that is given up —
  interrupted twice — is not charged: its hold goes back and the chat says
  so. A hold nobody settles at all is a `credit_holds` row, and the backend
  gives it back two hours after the build started (`credits.hold_swept` in
  the logs). Builds that were
  running during the one deploy that introduced this (2026-11) have no row,
  and the code they ran on wrote no log line for a hold, so nothing returns
  their credits. What such a build left behind is its placeholder in the chat,
  which never became a result. An hour or more after that deploy, run this on
  the database (`psql` with the external connection string from its page):

  ```sql
  SELECT m.id, m.created_at, m.content AS action, c.tier, c.id AS chat,
         u.id AS user_id, u.email
  FROM chat_messages m
  JOIN conversations c ON c.id = m.conversation_id
  JOIN users u ON u.id = c.user_id
  WHERE m.kind = 'pending'
    AND m.created_at < (now() AT TIME ZONE 'utc') - interval '60 minutes'
  ORDER BY m.created_at;
  ```

  Every row is a build, conversion or fix that started and never finished
  (`created_at` is UTC). One started after that deploy needs nothing: its hold
  is on record and comes back by itself. For each one started before it:
  1. Work out what it held. A `build` held its `tier`'s price (Standard 1,
     Pro 2, RPForge 2.0 8; Advanced, sold until 2026-12-25, 4). A `convert` held 1 credit for a single file
     and 4 for a whole resource; a `fix` held 1 or 2 on Standard, 2 or 3 on Pro
     and 4 or 6 on RPForge 2.0, by the size of the code. The row does not say which of the
     two, so return the larger.
  2. Admin → Users → find the email → **Add credits**: that amount, and why
     ("build lost in the 2026-11 deploy"). It asks for a fresh authenticator
     code and is written to the audit log. The credits arrive as pack credits,
     also when a tester's trial had paid.
  3. Leave the chat as it is: the thread already says that the build never
     finished, and the user can build again.

  Rows from long before that deploy are builds lost to earlier restarts in the
  same way. A Design mode edit (1 or 2 credits) lost like this has no
  placeholder and cannot be found.
- **Backups**: the `basic-256mb` Postgres plan keeps Render's point-in-time
  recovery for a few days only. Before any risky migration, and on a schedule
  you choose, take a logical backup from your own machine
  (`pg_dump "$DATABASE_URL" -Fc -f rpforge-$(date +%F).dump`, the external
  connection string from the database's page) and keep it off Render.
- **Lost authenticator**: unlock with one of your backup codes, then Admin →
  Security → **Replace authenticator** and scan the new QR code. No backup
  codes left: run `python3 tools/admin_2fa_reset.py --email …` in the Render
  Shell.
- **Refunds/disputes**: a pack refunded in full, or disputed with the card's
  bank, takes its credits back automatically (what is left of them, never below
  zero) once the webhook endpoint sends `charge.refunded` and
  `charge.dispute.created` (Step 6). A partial refund changes nothing — adjust
  the balance in the admin panel. A plan's invoice refunded in full, or
  disputed: when it is the invoice of the month the account is in, what is
  left of that month's credits is removed, and the new-buyer bonus it came
  with too; an older invoice leaves the current month alone. A refund never
  cancels the plan — cancel it in Stripe yourself if it should not renew. A
  dispute cancels it at Stripe at once (if that fails the log says
  `stripe.dispute: subscription … could not be cancelled` — cancel it by hand).
- **Credits held by a killed process**: every hold writes `credits.hold` to the
  log and every release `credits.release`; a kept one ends in
  `generation.billed`. After a crash or a forced redeploy mid-build, a
  `credits.hold` with neither after it is one to give back by hand.
- Keep `sk_live_` keys out of the repo and out of screenshots.
