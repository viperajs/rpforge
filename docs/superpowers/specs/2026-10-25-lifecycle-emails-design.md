# Automatic emails to registered users — design

Date: 2026-10-25. Branch `feature/lifecycle-emails` (off `origin/main` at 05e857b).

Owner decisions (2026-10-25): three kinds of automatic email to registered users —
after the first script, paying customers, inactive users; the texts live in code
(written once, numbers filled from `pricing.py`/`model_tiers.py`, tested like the lead
emails), not in an admin editor or in Resend; inactive users with no credits get nothing
(that email would be pure advertising, and nobody ticked a marketing box at signup).

Why not Resend Automations: still a private alpha per its docs, the server would still
have to detect every condition and send the event, and the texts are meant to be in
code. Why not a Render cron job: it costs extra, and `main.lifespan` already runs the
same kind of loop for leads and Resend contacts.

## 1. The emails

All four go only to a user who is email-verified, not an admin, and not opted out
(`users.email_opt_out_at IS NULL`), and only while `LIFECYCLE_EMAILS_ENABLED=1`.
A user's "balance" below is pack credits + live subscription credits
(`subscriptions.live_sub_credits`) + live trial credits — what the navbar shows.

| kind | due when | key (once per) |
|---|---|---|
| `plan_expiring` | `sub_expires_at` is between now + 12 h and now + 3 days, live subscription credits > 0, and the user's subscription is not `past_due`/`unpaid` | `sub_expires_at` (one per period) |
| `credits_out` | at least one paid `Purchase`; balance is 0; the newest generation that charged credits (`credits_charged > 0`) is newer than the newest paid purchase, at least 1 day old and at most 14 days old; no live subscription that renews (status in `LIVE_STATUSES` and not `cancel_at_period_end`) | the newest paid purchase's time (one per purchase) |
| `first_script` | the first usable generation (`feedback_store._usable`) is at least 2 days old and at most 14 days old; no `product_surveys` row | `once` |
| `inactive` | balance > 0; last activity — the newest of `users.created_at`, the newest generation of any type, the newest `site_sessions.last_seen_at` for the user — at least 21 days ago; no `inactive` email in the last 60 days | the last activity's timestamp (one per stretch of inactivity) |

The 14-day windows on `credits_out` and `first_script` keep the first pass after the
switch is turned on from mailing people about a script or a purchase from weeks ago;
older users stay with the admin panel's manual survey button. `plan_expiring` stops 12 h
before the end so it never arrives after the credits are gone.

### What each says (plain text, English, the lead emails' tone)

- `plan_expiring` — "Your monthly credits expire on {date}". If the subscription is
  active and not cancelling: it renews on {date}; up to {carry} of this month's
  {sub_credits} unused credits carry over (half of the {plan} plan, `carry_cap`);
  {sub_carry_credits} carried from last month expire then. If it is cancelling or no
  longer live: all {n} expire on {date}, pack credits never expire. (`past_due`/`unpaid`
  get none: the Account page already shows the failed payment's link.)
- `credits_out` — "You've used all your RPForge credits": the packs on sale and their
  prices, the monthly plan from {price}, what a script costs on each tier; when the
  launch promo is running, the date its prices end (`promoLastDay` rule: the sale's last
  day, not the first regular one). Links to /pricing.
- `first_script` — "How did your first script go?": the survey link (a new
  `product_surveys` row, `sent_by` NULL, the same random token as the admin's send) and
  one sentence on what to try next (Fix my script, the converter).
- `inactive` — "You still have {n} credits": the balance and, for each part that
  expires (plan credits, trial credits), when; what they can be used for. Links to
  /scriptforge.

Every email ends with the unsubscribe link and the same footer as the lead emails
(`LEGAL_OPERATOR`/`LEGAL_ADDRESS` when set). Nothing in the copy that the server
can't check: no "tested", "one-click", "every check kept" (see the claim rules in the
marketing vault's offer/FACTS.md).

## 2. Limits

- **At most one of these emails every 72 h per user**, counting lead emails to the same
  address too (`leads.last_email_at`), so nobody gets two in a day.
- At most one email per user per pass; within a pass the order is `plan_expiring`,
  `credits_out`, `first_script`, `inactive` (the time-bound ones first).
- At most 50 emails per pass, one every 0.5 s (Resend's 10/s is shared with the
  verification emails, as in `resend_contacts`). A pass runs every 10 minutes.

## 3. Data

- New table `user_emails`: `id`, `user_id` (indexed), `kind`, `key`, `sent_at`; unique
  (`user_id`, `kind`, `key`). Brand-new table → `create_all`, no migration.
- New column `users.email_opt_out_at` (nullable), added by `_migrate_lifecycle_emails`.
- Deleting a user (`/admin/users/{id}`) deletes their `user_emails` rows.

## 4. Sending

`backend/lifecycle_emails.py` (pure where it can be, like `leads.py`):

- `due(db, now, limit)` → `[(user_id, kind, key)]`, grouped queries, not one per user.
  Each kind is kept from repeating by the time of the last one of its kind (`credits_out`
  after the newest purchase, `plan_expiring` within 3 days, `inactive` after the last
  activity), so `due` never returns one already sent; the unique key is the gate when
  two passes race.
- `claim(db, user_id, kind, key, now)`: INSERT the `user_emails` row (and, for
  `first_script`, the `product_surveys` row) and commit **before** the send; an
  `IntegrityError` means another send got there first → skip. The 72 h cap is re-checked
  in the same transaction.
- `release(db, claim)`: the send failed → delete the rows again, so the next pass retries.
- `compose(kind, facts, user_data, links)` → (subject, body). `facts` is the lead
  emails' `leads.Facts` (built by `main._lead_facts()` from `pricing.py` at send time)
  plus the promo end.
- Sent with `email_sender.send_lead_email` (plain text, `List-Unsubscribe` +
  `List-Unsubscribe-Post` one-click headers, the same provider dispatch).
- `main.lifespan` starts `_lifecycle_email_loop`; a pass does nothing unless
  `LIFECYCLE_EMAILS_ENABLED=1`. Logged as `lifecycle email sent user=… kind=…`.

### Seeing it before it goes live

`EMAIL_DRY_RUN` counts a send as done (it does for leads), so in production it would mark
users as emailed without emailing them. Instead, `backend/tools/preview_lifecycle_emails.py`
prints who is due what right now and each composed email (links shortened to their
path), against the database it is pointed at, without writing anything. Run it on the
Render shell before turning the switch on. Locally, `EMAIL_DRY_RUN` works as it does for
leads.

## 5. Unsubscribing

- Token: an HMAC over (purpose `account-emails-off`, user id, email) with the lead
  emails' secret (`LEAD_TOKEN_SECRET`, else derived from `JWT_SECRET`); no expiry —
  an unsubscribe link must work months later.
- `POST /emails/unsubscribe` (token in the body) and `POST /emails/unsubscribe/one-click?t=`
  (RFC 8058, the `List-Unsubscribe` target; mail clients send no Origin, so the CSRF
  guard lets it through like the lead one-click). Both: set `email_opt_out_at`,
  unsubscribe a lead with the same address, and mark the Resend contact unsubscribed
  (`resend_contacts.unsubscribe_contact`, best effort, a no-op when the sync is off) so
  the owner's manual broadcasts stop too. Same answer whether or not it was already set;
  400 for a forged token.
- The reverse: a lead's unsubscribe also sets `email_opt_out_at` on an account with the
  same address. An objection to direct marketing stops all of it.
- The Resend contact sync (`resend_contacts._pending`) skips opted-out users, so a user
  who unsubscribes before the sync reached them is never added as a subscribed contact.
- Not affected: verification, password-reset and the subscription emails Stripe sends.
- Frontend: `/email-updates?stop=<token>` (the page that already handles the lead
  links; the token moves into history state and goes in a POST body, as there), view
  "You won't get emails about your account any more. You can turn them back on in
  Account."
- Account page: one switch, "Emails about my account" (credits running out, plan
  renewal, a feedback question; never more than one every 3 days) —
  `GET`/`PATCH /user/email-preferences`. Turning it back on clears `email_opt_out_at`
  only; it never resubscribes the Resend contact or a lead (an unsubscribe made there
  stays theirs to undo).

Known limit: an unsubscribe made from a Resend broadcast's own link stops broadcasts
only; our emails go through the transactional API, which doesn't read the contact.
The link in our emails stops both.

## 6. Privacy Policy

`pages/Legal.tsx`, Last Updated 2026-10-25:

- New section "Emails about your account": which four emails, when (the constants), the
  72 h cap, that inactive users without credits get none, the unsubscribe link and the
  Account switch, that unsubscribing also stops email updates and broadcasts.
- "Purposes and legal bases": these emails are sent on the basis of our legitimate
  interest in telling customers about their own credits, plan and scripts, with an
  objection (unsubscribe) honoured at any time.
- `test_lifecycle_emails.PolicyCopyTest` builds the numbers in that text from the
  module's constants, as `test_leads.PolicyCopyTest` does.

## 7. Tests

`backend/tests/test_lifecycle_emails.py`:

- each kind: due exactly at its edges (2 days / 14 days, 1 day, 21 days, 12 h / 3 days,
  60 days), not due for unverified, admin, opted-out users or outside its window;
  `credits_out` not for a renewing subscriber, `inactive` not at balance 0, expired
  trial and plan credits counted as 0;
- once per key: two claims racing on a file SQLite send one; a new purchase or a new
  stretch of inactivity is a new key; `first_script` never after an admin's manual survey;
- the 72 h cap, including a lead email to the same address; one email per user per pass;
- a failed send releases the claim and the next pass sends it;
- the copy: prices and tier costs read from `pricing.py`/`model_tiers.py` (a patched
  price shows up), the carry-over figure matches `subscriptions.carry_over` for the
  renewal, no claim-rule words, unsubscribe link and headers present;
- unsubscribe: token, forged token, one-click, both directions with leads, the Resend
  call against a faked API, the Account switch, user deletion removes the rows;
- off unless enabled; the preview tool writes nothing.

Frontend: `tests/leads.test.mjs` gets the `stop` link; the Account switch's copy.

## 8. Not in this version

An admin tab for these emails (sends are in the log and the table), HTML templates
(plain text like the lead emails), a welcome/onboarding series and emails to inactive
users without credits (not chosen), an admin-editable copy.

## 9. Docs

CLAUDE.md (a paragraph next to Email leads, and the test list), `backend/.env.example`
(`LIFECYCLE_EMAILS_ENABLED`).
