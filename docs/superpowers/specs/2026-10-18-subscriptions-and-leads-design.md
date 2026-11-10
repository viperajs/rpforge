# Monthly subscriptions, two packs, new-buyer bonus and email leads — design

Date: 2026-10-18. Branch `feature/subscriptions-leads` (off `main`; `feature/launch-pricing`
is already merged). EUR only; Stripe Adaptive Pricing stays a dashboard toggle (the
Checkout Session, its PaymentIntents and the subscription invoices stay in EUR, with
`presentment_details` for the local amount — docs.stripe.com, Adaptive Pricing, "Event
destinations and reporting"); no FX of our own.

Owner decisions (2026-10-18): double opt-in for marketing email; a plan change takes
effect at the next renewal (no proration); the "viewed pricing, did not buy" email also
goes to leads who signed up; a form sent without the consent box is stored for funnel
tracking only and never emailed.

## 1. Packs

`pricing.CREDIT_PACKS` keeps only `starter` (10 credits, €4.99 / launch €3.49) and
`builder` (50, €19.99 / launch €15.99). Studio (150) is off sale. Credits already bought
are untouched (they are a number on `users.credits`), and a Studio checkout opened before
the deploy is still honoured: the webhook verifies a purchase against its own `Purchase`
row (pack, credits, locked amount), never against `CREDIT_PACKS`. Launch vs regular is
still `LAUNCH_PROMO_ENDS_AT`; the page shows the launch price and the price after launch
as text, never a strikethrough or a "−30%" badge.

## 2. Subscription

### Price — one constant, server only

`pricing.SUBSCRIPTION_PLAN` (one dict): `min_credits` 20, `max_credits` 500, `step` 10,
`rates` `((20, 35), (50, 32), (150, 31), (300, 30))` — cents per credit from that many
credits a month (≤49 €0.35, 50–149 €0.32, 150 and up €0.31; a 300+ step at €0.30 was dropped on 2026-11-09 — it netted €0.295 after Stripe), `carry_over_pct` 50.
`subscription_price_cents(credits)` is the only price function; anything off the
20..500 step-10 grid is a `ValueError`. `GET /credits/packs` carries `subscription`
with every option already priced by the server (`options: [{credits, amount_cents,
cents_per_credit}]`); the page looks prices up, it never computes one. Checkout sends the
price it showed and the server answers 409 when it isn't its own price.

### Credits — a separate, expiring bucket on `users`

`sub_credits` (this period's grant, unspent), `sub_carry_credits` (carried from the
previous period), `sub_plan_credits` (the plan size that granted `sub_credits`) and
`sub_expires_at` (the period end; both parts expire then). Expiry is read-time, like the
trial: nothing sweeps it.

On each paid subscription invoice (`invoice.paid`, `billing_reason` subscription_create
or subscription_cycle), in one `UPDATE users`:

- `sub_carry_credits` = min(`sub_credits`, `sub_plan_credits` × 50 %) when the previous
  grant's period ended where this one starts (±1 day), else 0. The old carry is dropped:
  carried credits carry over once.
- `sub_credits` = `sub_plan_credits` = the invoice's plan, `sub_expires_at` = the
  invoice line's period end.

An invoice for a period that has already ended is recorded as paid but grants nothing
(logged for a manual refund).

### Spend order

`main._reserve_credits`: the tester trial first (Standard only, whole hold, unchanged),
then the subscription bucket — carried credits, then this period's — topped up from
pack credits, then pack credits alone. The hold is split across those buckets
(`SubHold(carry, fresh, paid)`), taken in one conditional `UPDATE` that refuses to make
any part negative (retried after a concurrent change), and every release path already
passes the hold back (`trial=`), so `_refund_credits` returns each part to its own
column. A user with no live subscription credits takes exactly the old paid-only path.

### Stripe objects

- One Stripe Customer per user (`users.stripe_customer_id`, created on the first
  subscription checkout), so renewals, the hosted invoice page and test clocks work.
- Checkout Session `mode=subscription`, `line_items[0].price_data` = EUR, the server's
  amount, `recurring.interval=month`, product `rpforge_monthly_credits` (created once
  with that fixed id). `subscription_data.metadata` = `{user_id, sub_ref, credits}`.
- Local table `subscriptions`: the Stripe ids, `status`, `credits_per_month` and
  `amount_cents` (what the next invoice bills), `allowed_plans` (every
  [credits, amount] this server ever set on it — the webhook's price lock),
  `cancel_at_period_end`, period start/end, `payment_failed_at` + `invoice_url`,
  the policy versions and consent text accepted at checkout, and the `created` time of
  the newest Stripe event applied (older `customer.subscription.*` events are ignored).

### Webhook

`/stripe/webhook` dispatches by type; every handled event is idempotent by
`stripe_events.id` written in the same transaction as its effect, and an invoice grants
once because its `Purchase` row (`pack='subscription'`) has a unique `stripe_invoice_id`.
Each paid invoice is a `Purchase` row, so revenue, profit, the realised price per credit
and the admin Payments tab include subscriptions without new code.

| event | effect |
|---|---|
| `checkout.session.completed` (subscription) | link the session/subscription/customer ids to the local row |
| `invoice.paid` | verify user, plan (in `allowed_plans`), amount and currency; grant; bonus; clear a failed payment |
| `invoice.payment_failed` | `payment_failed_at`, hosted `invoice_url` (pay / update card) |
| `customer.subscription.created/updated/deleted` | status, `cancel_at_period_end`, period, plan |

Payloads are read in both the library's pinned API version (2024-04-10) and the
account's (2026-03-25.dahlia: `invoice.parent.subscription_details`, item-level
periods).

A second subscription paid while the user already has a live one (two checkout tabs) is
cancelled and its invoice refunded through the API, granting nothing. Opening a new
checkout expires the user's previous open one.

### Account endpoints

`GET /subscription`, `POST /subscription/checkout`, `POST /subscription/change`
(next renewal, no proration: the Stripe item gets the new price and the metadata the new
plan), `POST /subscription/cancel` (`cancel_at_period_end`; access and credits until the
period end), `POST /subscription/resume`, `GET /subscription/checkout-status`.
Deleting a user (admin) cancels their Stripe subscription first.

## 3. Generations shown

`GET /credits/packs` adds `tiers: {standard: {label, credits}, pro: {label, credits}}`
from `model_tiers.TIERS`; the build-time catalog reads the same numbers from
`model_tiers.py`. Every pack and the slider show "≈ N Standard or ≈ M RPForge 2.0
generations" = floor(credits / tier credits), live as the slider moves.

## 4. New-buyer bonus

`LAUNCH_BONUS_CREDITS` (3) for each of the first `LAUNCH_BONUS_LIMIT` (10) paying
customers, on their first successful payment (pack or subscription), into the
non-expiring `credits`. Slots get a number: `launch_bonuses.slot` is unique, allocated by
one `INSERT … SELECT max(slot)+1 … HAVING max(slot) < limit` inside a savepoint, so
customer 11 never gets one even when two webhooks race on Postgres. Written in the same
transaction as the grant.

## 5. Email leads

Table `leads`: `email` (unique, normalised), `status` `no_consent | pending | subscribed
| unsubscribed`, consent time + exact consent text + source page, confirm/unsubscribe
times, `user_id`, and the funnel: created (captured), `viewed_pricing_at`,
`signed_up_at`, `paid_at`; email bookkeeping: `emails_sent`, `last_email_at`,
`confirm_sent_at`, `reminder_sent_at`, `pricing_email_sent_at`.

- Form (`LeadCapture`, signed-out visitors on Home, Pricing and the landing pages):
  email + an unchecked box "Send me RPForge updates. Unsubscribe anytime." Ticked →
  `pending` and a confirmation email (double opt-in); not ticked → `no_consent`, never
  emailed. The response never says whether the email has an account.
- Tokens are HMACs of the lead id (+ email, + confirm-sent time) with
  `LEAD_TOKEN_SECRET` (or a key derived from `JWT_SECRET`): nothing to store, every
  unsubscribe link keeps working. Confirm and unsubscribe links go to the frontend page
  `/email-updates`, which posts the token in the body; mail clients also get RFC 8058
  `List-Unsubscribe` + `List-Unsubscribe-Post` one-click.
- Funnel: the capture response carries a lead key the browser keeps
  (`localStorage rpforge_lead`); Pricing reports a view with it (and, signed in, for the
  account's own lead). Signup (password or Google) links a lead by email; a paid grant
  marks it paid.
- Scheduled job (`main.lifespan`, every 10 min, off unless `LEAD_EMAILS_ENABLED=1`):
  confirmed leads only; a signup reminder 24 h after capture if not signed up; a pricing
  email 24 h after a pricing view if not paid (signed up or not); purchase or
  unsubscribe stops everything, signup stops the reminder. At most one email per 48 h
  and three in total — the confirmation counts — each claimed by a conditional
  `UPDATE` committed before sending and undone if the send fails.
- Plain text, calm, only facts the server can check at send time (prices read from
  `pricing.py`, tier costs from `model_tiers.py`); every email has an unsubscribe link.
- Retention: `no_consent` and never-confirmed leads are deleted after
  `LEAD_RETENTION_DAYS` (180); deleting a user deletes their leads.

## 6. Legal copy

Terms, Refund Policy and Privacy Policy get a new version (2026-10-18): pack credits
never expire; subscription credits expire at the period end with the one-time 50 %
carry-over; monthly renewal until cancelled; cancel in Account, effective at the period
end; plan changes at the next renewal; the leads processing and its retention. The
subscription checkout's consent adds the renewal sentence (`legal.SUBSCRIPTION_CONSENT_TEXT`).

## Testing

New suites `test_subscriptions.py` and `test_leads.py`; `test_pricing.py`,
`test_credits.py` and the frontend tests follow the two packs. Stripe test mode
end-to-end with `stripe listen` + Playwright on Checkout + test clocks for renewals:
`backend/tests/manual_stripe_simulation.py` (not part of the `test_*.py` loop).
