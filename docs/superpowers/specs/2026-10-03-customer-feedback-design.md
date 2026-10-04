# Customer feedback — design (2026-10-03)

Approved in chat. Changed after that approval, for the reasons given in §5/§6:
the rating save is POST (CORS allows no PUT); the survey token is a random
opaque string stored only as a SHA-256 hash and sent in the request body to
POST /survey/lookup and /survey/answer (a purpose-JWT would have doubled as a
login, since get_current_user ignores `purpose`); GET /admin/survey returns
the eligible list and the surveys together. Decisions taken in chat:

- Collect **both** script-quality feedback and product/pricing feedback.
- Script quality: a rating under every built/converted resource (in product).
- Product/pricing: a **one-time survey sent by email only**, answered on a page of
  the site (`/feedback`) without logging in.
- Emails are sent **manually from the admin panel** (no scheduler).
- **No reward** for answering (credits are not touched anywhere in this feature).

Non-goals: scheduled/automatic emails, rewards, translating the email (English,
like the other transactional emails), changing auth.

## 1. Data model (`backend/models.py`)

Two brand-new tables — created by `create_all`, **no `_migrate_*` needed**.

### `GenerationFeedback` → table `generation_feedback`

A user's rating of one of their own generations. One row per
(user, generation), updated in place when they change their mind.

| column | type | notes |
|---|---|---|
| `id` | Integer PK | |
| `user_id` | Integer, not null, index | |
| `generation_id` | Integer, not null, index | |
| `rating` | String, not null | `up` \| `down` |
| `ran_on_server` | String, nullable | `yes` \| `no` \| `not_tried` |
| `comment` | Text, nullable | ≤ 1000 chars, stripped, empty → NULL |
| `created_at` | DateTime, not null, default utcnow | |
| `updated_at` | DateTime, not null, default utcnow | set on every save |

Unique index `uq_generation_feedback_user_gen` on (`user_id`, `generation_id`).

### `ProductSurvey` → table `product_surveys`

The one-time product survey. One row per user, ever.

| column | type | notes |
|---|---|---|
| `id` | Integer PK | |
| `user_id` | Integer, **unique**, not null, index | once per user, enforced by the DB |
| `token_hash` | String, unique, not null, index | SHA-256 hex of the link token |
| `sent_by` | Integer, nullable | admin user id |
| `sent_at` | DateTime, not null, default utcnow | |
| `answered_at` | DateTime, nullable | set once, atomically |
| `usefulness` | Integer, nullable | 1–5 |
| `purchase_status` | String, nullable | `bought` \| `plan_to` \| `no` |
| `blocker` | String, nullable | `price` \| `script_quality` \| `not_needed` \| `missing_feature` \| `other`; always NULL when `purchase_status == "bought"` |
| `improve` | Text, nullable | ≤ 1000 chars, stripped, empty → NULL |

Also: add `send_survey` to the `AdminAction.action` comment list.

## 2. `backend/feedback_store.py` (new)

DB helpers kept out of `main.py` so they are unit-testable (same idea as
`chat_store.py`). No FastAPI imports, no credit logic.

Constants:

```python
RATINGS = ("up", "down")
RAN_ON_SERVER = ("yes", "no", "not_tried")
PURCHASE_STATUSES = ("bought", "plan_to", "no")
BLOCKERS = ("price", "script_quality", "not_needed", "missing_feature", "other")
TEXT_MAX_LEN = 1000                    # comment and survey "improve" text
SURVEY_TOKEN_TTL = timedelta(days=30)
SURVEY_SEND_MAX = 50                   # user ids per /admin/survey/send call
```

Functions (names are part of the contract the tests use):

- `new_survey_token() -> tuple[str, str]` — `secrets.token_urlsafe(32)` and its
  SHA-256 hex. The plaintext is only ever put in the email.
- `hash_survey_token(token: str) -> str`
- `clean_text(text: Optional[str]) -> Optional[str]` — strip; empty → None.
- `rateable_generation(db, user_id, generation_id) -> Optional[Generation]` —
  the generation only if it belongs to `user_id`, has `output IS NOT NULL`
  (a usable result) and `type != chat_store.PLAN_GENERATION_TYPE`.
- `save_feedback(db, user_id, generation_id, rating, ran_on_server, comment) -> GenerationFeedback`
  — **full replacement** of the user's feedback for that generation (insert or
  update; `updated_at = now`). A concurrent first insert that hits the unique
  index (double click) must roll back and update the existing row instead of
  failing. Caller commits.
- `serialize_feedback(fb) -> dict` — `{"rating", "ran_on_server", "comment", "updated_at"}`
  (`updated_at` ISO with trailing `Z`, like `chat_store._iso`).
- `feedback_for(db, user_id, generation_ids) -> dict[int, dict]` — one query,
  only that user's rows, values are `serialize_feedback` dicts.
- `survey_status(row, now=None) -> str` — `"answered"` if `answered_at`, else
  `"expired"` if `now > sent_at + SURVEY_TOKEN_TTL`, else `"open"`.
- `survey_ineligibility(db, user) -> Optional[str]` — `None` when the user may
  be sent the survey, else one of `"admin"`, `"unverified"`, `"no_generation"`,
  `"already_asked"`. Eligible = `email_verified`, not `is_admin`, at least one
  generation with `output IS NOT NULL` and `type != chat_plan`, and no
  `product_surveys` row.
- `eligible_survey_users(db) -> list[dict]` — every eligible user, newest
  activity first: `{"user_id", "email", "generations" (count of successful
  non-plan generations), "last_generation_at", "purchased" (bool: any
  `Purchase` with `payment_status == "paid"`), "trial_granted_at",
  "created_at"}`. Grouped queries, not one query per user.

## 3. Email (`backend/email_sender.py`)

- `survey_link(token) -> f"{_frontend_url()}/feedback?t={token}"` — the token
  lives in the **query string** (like the reset link), never in the path:
  `lib/presence.ts` reports `location.pathname` and `admin_metrics.clean_path`
  drops query strings, so the token never reaches `site_events`.
- `async def send_survey_email(to_email: str, token: str) -> bool` — same
  provider dispatch and **never-raises, True-only-when-a-provider-accepted**
  contract as `send_password_reset_email`. With no provider: dev logs the link
  (dev only), production logs an error **without** the link, returns False.
- Subject: `How is RP Forge working for you?`
- Body (HTML):

  > Hi,
  >
  > You've used RP Forge to generate FiveM scripts — thank you! We'd love to know how it went.
  >
  > Two quick questions, plus a couple of optional ones, about a minute:
  >
  > **[Share your feedback]**(link)
  >
  > We'll only ask this once. If the link doesn't work, paste this into your browser: (link)
  >
  > — The RP Forge team

## 4. Rate limit (`backend/rate_limit.py`)

`survey_limiter = RateLimiter(_int_env("RL_SURVEY_MAX", 30), _int_env("RL_SURVEY_WINDOW", 3600), "survey")`
and `limit_survey(request)` keyed on `ip:{client_ip(request)}`, mirroring
`limit_heartbeat`. Used by both public survey endpoints.

## 5. Endpoints (`backend/main.py`)

CORS allows only `GET, POST, PATCH, DELETE, OPTIONS` — **no PUT**, so the
rating upsert is a POST.

Error bodies use `detail={"error": "<code>", "message": "<human text>"}` so the
frontend can branch on the status code and still show a message.

### Rating (JWT, `get_current_user`)

`POST /generations/{generation_id}/feedback`

```json
{ "rating": "up" | "down", "ran_on_server": "yes" | "no" | "not_tried" | null, "comment": "string ≤1000" | null }
```

- Pydantic `Literal`s for the enums, `max_length=1000` for `comment`.
- 404 `{"error": "not_found"}` unless `rateable_generation` returns the row
  (same answer for "doesn't exist", "not yours", "failed" and "chat plan").
- Full replacement (the frontend always sends all three fields).
- 200 → `{"generation_id": int, "rating", "ran_on_server", "comment", "updated_at"}`.

Existing read endpoints expose the caller's own rating (one batched
`feedback_for` query each, never another user's rows):

- `GET /chat/conversations/{id}` — every serialized message that has `files`
  gets `"feedback": {…} | null`.
- `GET /user/generations` — every item gets `"feedback": {…} | null`.

### Survey (public, no JWT, `Depends(limit_survey)`)

The token travels in the **request body**, never in a backend URL (access logs).

`POST /survey/lookup` — body `{"token": str (1–200 chars)}`
- 404 `invalid_link` if no row has that token hash.
- 200 → `{"status": "open" | "answered" | "expired"}`.

`POST /survey/answer` — body:

```json
{
  "token": "str 1–200",
  "usefulness": 1-5,
  "purchase_status": "bought" | "plan_to" | "no",
  "blocker": "price" | "script_quality" | "not_needed" | "missing_feature" | "other" | null,
  "improve": "string ≤1000" | null
}
```

- 404 `invalid_link`; 409 `already_answered` (answered wins over expired);
  410 `expired`.
- Saved with one conditional `UPDATE … WHERE id = :id AND answered_at IS NULL`;
  0 rows → 409 (double submit).
- `blocker` forced to NULL when `purchase_status == "bought"`; `improve`
  through `clean_text`.
- 200 → `{"ok": true}`.

### Admin (`_require_admin`)

`GET /admin/feedback?limit=50&offset=0` (limit clamped 1–200) →

```json
{
  "summary": {
    "total": 0, "up": 0, "down": 0,
    "ran_yes": 0, "ran_no": 0, "ran_not_tried": 0,
    "by_tier": { "standard": { "up": 0, "down": 0 }, "other": { "up": 0, "down": 0 } }
  },
  "items": [{
    "id": 0, "generation_id": 0, "user_id": 0, "user_email": "",
    "type": "script", "title": "str | null", "tier": "standard | null", "model": "str | null",
    "rating": "up", "ran_on_server": "yes | null", "comment": "str | null",
    "created_at": "ISO", "updated_at": "ISO"
  }]
}
```

Summary covers all rows; items newest `updated_at` first. `by_tier` key is
`tier_for_model(gen.model)` or `"other"`. `title` = the generation output's
`title` (None if missing or the JSON is unreadable).

`GET /admin/survey` →

```json
{
  "eligible": [ /* eligible_survey_users(db) */ ],
  "surveys": [{
    "user_id": 0, "email": "", "sent_at": "ISO", "answered_at": "ISO | null",
    "status": "open | answered | expired",
    "usefulness": "int | null", "purchase_status": "str | null",
    "blocker": "str | null", "improve": "str | null"
  }]
}
```

`surveys` newest `sent_at` first; rows whose user no longer exists are skipped.
The token hash is never returned.

`POST /admin/survey/send` — body `{"user_ids": [int, …]}` (1–`SURVEY_SEND_MAX`,
duplicates ignored, order kept) →

```json
{ "sent": [1, 2], "skipped": [{ "user_id": 3, "reason": "already_asked" }], "failed": [4] }
```

Per user id:
1. Unknown user → skipped `not_found`; otherwise `survey_ineligibility` reason
   → skipped with that reason.
2. Insert the `ProductSurvey` row and **commit before sending** — the unique
   `user_id` is the once-per-user gate (`IntegrityError` → rollback, skipped
   `already_asked`), so two admins clicking at once can't both email.
3. `await send_survey_email(user.email, token)`. False → delete the row,
   commit, add to `failed` (the user stays eligible).
4. Success → `_log_admin_action(action="send_survey", target_user_id=…)`, commit,
   add to `sent`.

### User deletion

`DELETE /admin/users/{id}` also deletes the user's `generation_feedback` and
`product_surveys` rows (a reused SQLite id must not inherit "already asked").

## 6. Security & privacy rules

- The survey token is **not a JWT** and is never stored in plaintext, never
  returned by an endpoint, never logged in production. `get_current_user` can't
  decode it, so it can never act as a login (a test asserts `/auth/me` → 401).
- Out of scope, do not change: `get_current_user` currently accepts the
  `purpose` JWTs (email-verify, password-reset) as access tokens. Reported to
  the user separately.
- Ratings: only the owner's own usable generations; comments are rendered as
  React text (never `dangerouslySetInnerHTML`); the email body contains only
  our fixed copy and the link.
- `trackEvent` labels stay fixed strings (`'Rated script · up'`,
  `'Rated script · down'`, `'Answered feedback survey'`), never user text.

## 7. Frontend (`frontend-react/`)

### `src/lib/feedback.ts` (new)

Types and API calls for everything above: `GenerationFeedback`, `Rating`,
`RanOnServer`, `PurchaseStatus`, `Blocker`, `SurveyStatus`, `FEEDBACK_TEXT_MAX = 1000`,
`rateGeneration(id, body)`, `lookupSurvey(token)`, `answerSurvey(token, answer)`.
All through `apiFetch`.

### Rating widget — `src/components/chat/FeedbackBar.tsx` (new)

Rendered at the bottom of `FilesCard` whenever `generationId !== null`
(chat build/convert messages and the Dashboard history detail view).

- Collapsed: `Did this script work for you?` + 👍 / 👎 icon buttons (add
  `thumbUp`/`thumbDown` to `Icon.tsx` in the existing stroke style; give them
  aria-labels).
- Clicking a thumb saves immediately (`{rating, ran_on_server, comment}` from
  local state — one click already counts), then expands the follow-up:
  `Did it run on your server?` chips Yes / No / Haven't tried yet, an optional
  textarea (placeholder depends on the rating), `Send feedback`.
- After sending: `Thanks for the feedback!` with the chosen thumb highlighted
  and an `Edit` link that re-opens the follow-up.
- Existing feedback (prop) starts in the thanks state.
- Save failure: error toast, the previous state is restored.
- Reuse `.chat-icon-btn` for buttons/chips (gets the 44px coarse-pointer
  minimum for free); new styles go in the `.chat-*` block of `index.css`.
  Never put responsive `hidden` on a `.chat-icon-btn` (see CLAUDE.md).

Wiring: `FilesCard` gets `feedback?: GenerationFeedback | null` and
`onFeedbackSaved?: (fb) => void`; `MessageList` passes `m.feedback`
(`ChatMessage.feedback` in `lib/chat.ts`); `Dashboard` passes `gen.feedback`
(`Generation.feedback` in `types.ts`) and updates its list entry on save so
reopening the detail view shows the saved rating.

### Survey page — `src/pages/Feedback.tsx` (new), route `/feedback`

- Token from `?t=`. Add `/feedback` to `ROUTE_SEO` with `noindex: true`.
- States: no token / loading (lookup) / invalid (404) / expired / already
  answered / form / thanks / network error with retry.
- Form: usefulness 1–5 button group (end labels "Not useful" / "Very useful"),
  purchase status (3 options), blocker (5 options, shown only when the
  purchase status is not `bought`, optional), improve textarea (optional,
  1000-char counter). Submit enabled once usefulness and purchase status are
  chosen. 409 → answered state, 410 → expired, 404 → invalid.
- Works signed in or out; layout like `ResetPassword.tsx`; responsive to 375px.

### Copy (`src/lib/i18n.tsx`, EN + BG)

Every new key exists in both `EN` and `BG` (natural Bulgarian, consistent with
the existing BG strings). Keys: `feedback.*` for the widget, `survey.*` for the
page. English copy:

| key | EN |
|---|---|
| `feedback.prompt` | Did this script work for you? |
| `feedback.up` | Yes, it works |
| `feedback.down` | No, something is wrong |
| `feedback.ranQuestion` | Did it run on your server? |
| `feedback.ran.yes` | Yes |
| `feedback.ran.no` | No |
| `feedback.ran.not_tried` | Haven't tried yet |
| `feedback.commentUp` | Anything we could do better? (optional) |
| `feedback.commentDown` | What went wrong? Errors, missing features… (optional) |
| `feedback.send` | Send feedback |
| `feedback.thanks` | Thanks for the feedback! |
| `feedback.edit` | Edit |
| `feedback.saveFailed` | Couldn't save your feedback. Try again. |
| `survey.title` | How is RP Forge working for you? |
| `survey.intro` | Two quick questions, plus a couple of optional ones. It takes about a minute and helps us decide what to fix next. |
| `survey.usefulness` | How useful has RP Forge been for you? |
| `survey.usefulness.low` | Not useful |
| `survey.usefulness.high` | Very useful |
| `survey.purchase` | Have you bought credits? |
| `survey.purchase.bought` | Yes, I bought a pack |
| `survey.purchase.plan_to` | Not yet, but I plan to |
| `survey.purchase.no` | No, and I don't plan to right now |
| `survey.blocker` | What's holding you back the most? |
| `survey.blocker.price` | The price |
| `survey.blocker.script_quality` | The scripts don't work well enough |
| `survey.blocker.not_needed` | I don't need more scripts right now |
| `survey.blocker.missing_feature` | A feature I need is missing |
| `survey.blocker.other` | Something else |
| `survey.improve` | What's one thing we should improve? (optional) |
| `survey.charsLeft` | {n} characters left |
| `survey.submit` | Send answers |
| `survey.thanks.title` | Thank you! |
| `survey.thanks.body` | Your answers go straight to the team building RP Forge. |
| `survey.answered` | You've already answered this survey — thank you! |
| `survey.expired` | This survey link has expired. |
| `survey.invalid` | This survey link isn't valid. Check that you copied the whole link from the email. |
| `survey.error` | Couldn't reach the server. Try again in a moment. |
| `survey.retry` | Try again |
| `survey.backHome` | Go to RP Forge |

### Admin — `src/components/AdminFeedback.tsx` (new) + a `Feedback` tab in `Admin.tsx`

English-only, like the rest of the admin page; loads its own data when the tab
opens and has its own reload button.

- **Script ratings:** tiles (total, 👍 with %, 👎, ran on server yes/no/not
  tried), a per-tier 👍/👎 table, then the list (date, user email, title, tier,
  rating, ran, comment) with "Load 50 more".
- **Product survey:** a summary (sent, answered %, average usefulness,
  purchase-status counts, blocker counts — computed client-side from
  `surveys`); the eligible-users table with checkboxes, select-all and
  `Send survey to N selected` (a `confirm()` that says each user can only be
  asked once → `POST /admin/survey/send` → toast `Sent X · skipped Y · failed Z`
  → reload); and the surveys table (email, sent, status, answers).
- Admin types go in `src/types.ts`.

### Privacy policy (`src/pages/Legal.tsx`)

Bump the privacy version to `2026-10-03` and add:

- to *Prompts, generated content and usage*: "If you rate a generated script or
  answer our feedback survey, we store your rating, answers and any comment you
  write, linked to your account (and, for a rating, to that generation). We may
  email you once to ask for feedback about RPForge; answering is optional."
- to *Purposes and legal bases*: "Optional feedback you give us, and the
  one-time email asking for it, are processed on the basis of our legitimate
  interest in improving the service."

## 8. Tests

`backend/tests/test_feedback.py` (plain `unittest`, in-memory SQLite, harness
like `TrialApiBase` in `test_trial_credits.py`; the email sender is always
mocked). Covers: rating create/replace, ownership/failed/plan → 404, enum and
length validation, empty comment → NULL, the double-insert race path,
`feedback` on `GET /chat/conversations/{id}` and `GET /user/generations` (and
no leak of another user's rating); eligibility (each reason); send (row +
email + audit, second send skipped, ineligible skipped, email failure deletes
the row and reports failed, >50 ids → 422, non-admin → 403, token in the email
link hashes to the stored row); lookup/answer (open/answered/expired/unknown,
second answer 409, expired 410, blocker cleared for `bought`, validation);
`/auth/me` with a survey token → 401; admin feedback summary/items; user
deletion removes both tables' rows.

Frontend: `npm run build` and `npm test` must pass.
