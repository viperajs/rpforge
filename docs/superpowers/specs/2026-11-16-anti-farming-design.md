# Anti-farming and admin ban — design

Date: 2026-11-16. Branch `feature/anti-farming` (from `origin/main` d14caef).

Owner's brief: stop free-credit farming with several accounts, and give admins a
ban. Kept from main: the bonus only on email verification (`_verify_and_grant`),
one bonus per signup network (was `_signup_ip_already_rewarded`, exact IP), the
client IP from `CLIENT_IP_HEADER`. `SIGNUP_FREE_CREDITS` stays 1.

Rules from the brief: a shared network (dorm, mobile CGNAT) only loses the bonus,
never the account; paying users are never blocked except by an explicit ban; no
third-party fingerprinting; no secrets in code.

## 1. Email aliases

`security.canonical_email(email)`: lowercase, strip a `+tag` for every domain;
for gmail.com and googlemail.com also drop the dots and use gmail.com. A
local part that would be empty after the `+` cut keeps its text.

`users.email_canonical` (indexed, not unique — production may already hold two
aliases of one inbox, which a unique index would refuse to build). The model
sets it whenever `email` is set (`User._email_canonical`), so every path that
creates a user fills it; the migration backfills old rows.

- `/auth/register`: the exact address keeps "Email already registered"; another
  address on an inbox that has a **verified** account is a 400 "An account with
  this email already exists". An unverified one blocks nobody: anyone can
  register a stranger's alias (`v.ictim+x@gmail.com`), only the inbox's owner can
  verify it — otherwise a squat would lock the owner out (found in review).
- `/auth/google`: the account is the one with this Google id, else the exact
  address, else — for gmail.com / googlemail.com only, where Gmail delivers every
  spelling to one inbox Google has just proved — a verified account on the same
  inbox. A new account on an inbox with a verified account gets the same 400:
  outside Gmail `+` may be part of another mailbox, so it is never linked.
- Password sign-in and password reset accept any spelling of the inbox: the
  exact row, else the one row on that inbox (two or more: none). The reset still
  goes to the stored address. Sign-in failures and the per-address reset limit
  are counted per inbox, so spellings can't multiply guesses.
- Register and a new Google account hash first, then check and insert with no
  await between them: a burst sent at once can't pass the checks together.
- `email` keeps the address as typed (lowercased, as before): mail goes there.

## 2. Disposable domains

`backend/data/disposable_domains.txt` is `domains.txt` from
github.com/disposable/disposable-email-domains (MIT, licence and commit in
`backend/data/DISPOSABLE_DOMAINS_LICENSE.txt`), vendored byte for byte, 108,546
domains. Two small files of ours: `disposable_allowlist.txt` (never blocked:
the big free providers, the Bulgarian ones included — a safety net, none of them
is in the list today) and `disposable_extra.txt` (blocked as well: the two alias
services the old hardcoded set had and the list does not, 33mail.com and
burnermail.io). Loaded once, on the first check.

A domain is checked from its full name up to its second level
(`a.b.mailinator.com` → `a.b.mailinator.com`, `b.mailinator.com`,
`mailinator.com`); the most specific match wins, the allowlist over the lists.

## 3. Network

`security.network_key(ip)`: IPv4 as is, an IPv4-mapped IPv6 address as its IPv4,
any other IPv6 address as its /64 (`2001:db8:1:2::/64`), `unknown`/empty/NULL →
none (never a network). A host that is not an IP (the test client's
`testclient`) is its own key, so tests and dev keep matching like before.

`users.signup_net` and `users.verify_net` (indexed) are set by the model from
`signup_ip` / `verify_ip`; `verify_ip` is stored when the email is verified (the
request that verified it), and for a new Google account it is its signup IP.

- **Bonus**: withheld when another account that got the bonus has the same
  network as this one's signup or verify network, in either of its two (and
  when one is on the same inbox: reason `email`).
- **Velocity**: a new account (password or Google) whose network already made
  `SIGNUP_NETWORK_MAX` (3) accounts in `SIGNUP_NETWORK_WINDOW_HOURS` (24) → 429
  `signup_network_limit` with `Retry-After` (when the oldest of them ages out).
  Env can change both. The in-memory 5-an-hour `limit_register` stays.

## 4. Device

`lib/device.ts`: a random id (`crypto.randomUUID`) kept in localStorage and a
first-party cookie (`rpforge_device`, two years, SameSite=Lax); either one
restores the other. Sent as `X-Device-Id` on register, login, Google sign-in and
email verification only. The server keeps it only when it looks like one
(`[A-Za-z0-9_-]{16,64}`): `users.signup_device`, `users.last_device`,
`users.last_device_at`.

The verification email links to the frontend's `/verify-email` page when
`APP_FRONTEND_URL` is set (production), so the confirm button's request carries
the id; the page moves the token out of the address bar and POSTs it in the body.
The backend's own page (`GET /auth/verify`) still works for links already sent.

Bonus: withheld when another account that got the bonus, or a banned one, has
this account's device id (signup, last, or the verifying request's) as its
signup or last device. Soft: never blocks signup, login or buying.

## 5. Honest message

When the bonus is withheld the account records when and why
(`users.bonus_withheld_at`, `bonus_withheld_reason`: `email`, `network`, `device`,
`banned_device`, `banned_email`, `flagged`). `/auth/me` carries
`signup_bonus_withheld`. The verify page (and the old backend page) and the
Account page (while the balance is 0) say exactly:
"The free credit was already claimed from this network or device. You can still
buy credits." One constant on each side (`main.BONUS_WITHHELD_MESSAGE`,
`lib/antiFarming.ts`), kept equal by a test.

## 6. Ban

`users.banned_at`, `users.ban_reason`. `auth.get_current_user` answers 403
`{"error": "banned", "message": "Account suspended"}` (not PR #55's
`account_banned`, which stops model calls only) for a banned
account, so every signed-in route refuses it at once, tokens issued before the
ban included. `/auth/login` (after the password check, so the answer tells
nothing to someone without it), `/auth/google` and email verification refuse it
the same way; a deploy token of a banned account's server is refused too. The
page signs out and says "Account suspended" on that answer — only for a
request sent with its own login token, and never for the sign-in, sign-up and
verify routes, whose answer is about the account in the request body. A banned account
gets none of the automatic account emails and is never offered the survey.

Admin (every route behind the 2FA session; changes also need a fresh code — the
re-auth of money and access actions — and write `admin_actions`):

- `GET /admin/users/{id}/linked` — accounts sharing the canonical email, a
  network (signup or verify) or a device id (signup or last), each with why,
  created date, bonus (granted / revoked / withheld / none), credits used, paid,
  banned, flagged, admin.
- `POST /admin/users/{id}/ban` `{reason, linked_ids}` — bans the account and the
  listed linked accounts (each must be in its linked list; never an admin or the
  admin themself). A live monthly plan of each is set to end at its period end
  (Stripe), so a banned account is never charged again, and its plan or pack
  checkouts opened in the last day are closed; if Stripe can't be reached the
  ban still happens and the answer says which plan to cancel by hand.
- `POST /admin/users/{id}/unban` `{reason}` — lifts it (a plan set to end stays
  so; the user can resume it).
- `POST /admin/users/{id}/remove-bonus` `{reason}` — for an account that never
  paid: takes back what is left of the signup credit (a `bonus_revoked` ledger
  row with the negative delta; once per user, a partial unique index). Refused
  when the account paid, was given credits by an admin (the balance can't tell
  them apart), never got the bonus, already lost it, or spent it.

New signups whose device id or canonical email matches a banned account are
flagged at signup (`users.signup_flagged_at`, `signup_flag_reason` — the same columns as
PR #55's multi-account flag) and get no bonus. Admin → Users shows Banned,
Flagged and the bonus state, and a Review dialog per user with the linked
accounts and the Ban / Ban + linked (a confirm listing every account) / Unban /
Remove bonus buttons.

## Overlap with PR #55 (abuse guard, open)

PR #55 adds `account_suspensions` (automatic suspensions and an admin "ban" that
stops model endpoints only) and the same two flag columns. This branch's ban is a
whole-account lock on `users`. Merging: keep both migrations (each adds a flag
column only when it is missing); point Admin → Abuse's Ban at
`/admin/users/{id}/ban` or keep it as the model-only block; its error code
the two error codes stay apart (`banned` signs the page out, `account_banned`
only blocks generating).

## Migration

`_migrate_anti_farming` (additive, every piece only when missing, Postgres and
SQLite): the user columns above; their indexes; `email_canonical` and
`signup_net` backfilled in Python for rows where they are NULL (computed with the
same functions as new rows); the partial unique index
`uq_credit_ledger_bonus_revoked`. Old accounts are not re-judged: nobody loses a
bonus they already have.

## Tests

`backend/tests/test_anti_farming.py`: aliases (Gmail dots, googlemail, `+tag`
everywhere, refusal on register and on a new Google account), subdomain
disposable matching and the allowlist, IPv6 /64 vs IPv4 exact, device reuse,
banned device/email flag, the velocity 429, the honest message, 403 on every
route that needs a signed-in user (found by walking the app's dependencies),
ban + linked, unban, remove bonus, the migration backfill on an old-shape
database. Frontend: `tests/device.test.mjs`, `tests/antiFarming.test.mjs`.
