# Subscriptions, two packs, new-buyer bonus, email leads — Implementation Plan

> Executed inline (this session) with TDD per task. Steps use checkbox syntax.

**Goal:** monthly credit subscriptions on a slider, packs cut to 10/50, "≈ N generations"
everywhere, a race-safe first-10-buyers bonus for packs and subscriptions, and
double-opt-in email leads with a capped follow-up job.

**Architecture:** pure pricing math in `pricing.py`; the subscription bucket on `users`
with its Stripe state in a `subscriptions` table and pure helpers in `subscriptions.py`;
Stripe API calls in `stripe_handler.py`; leads in `leads.py` (store, tokens, scheduler,
email copy); endpoints in `main.py` as everywhere else.

**Tech Stack:** FastAPI, SQLAlchemy (SQLite/Postgres), stripe-python 9.12 (API 2024-04-10;
the account renders webhooks in 2026-03-25.dahlia), React + Vite, node:test.

**Spec:** `docs/superpowers/specs/2026-10-18-subscriptions-and-leads-design.md`

## Global Constraints

- EUR only; never convert currencies ourselves; Adaptive Pricing is a dashboard toggle.
- Packs: starter 10 cr €4.99 / launch €3.49; builder 50 cr €19.99 / launch €15.99. No Studio.
- Subscription: 20..500 step 10; ≤49 €0.35, 50–149 €0.32, 150–299 €0.31, 300+ €0.30; one constant.
- No rate below `COST_FLOOR_PER_CREDIT` (0.30).
- Carry-over once, ≤ 50 % of the plan; spend trial → sub carry → sub fresh → packs.
- Bonus: +3 for the first 10 paying customers, first successful payment, atomic.
- Consent text exactly: "Send me RPForge updates. Unsubscribe anytime."
- Lead email: ≤ 1 per 48 h, ≤ 3 total (confirmation included), plain calm English.
- Tests never send real email; never call Stripe except the manual simulation.

---

### Task 1: Pricing — two packs + subscription constant
**Files:** `backend/pricing.py`, `backend/tests/test_pricing.py`, `backend/tests/test_credits.py`,
`backend/tests/test_purchase_evidence.py`, `backend/tests/test_model_tiers.py` (Studio fixtures stay
as historical purchases where they test history).
**Produces:** `SUBSCRIPTION_PLAN`, `valid_subscription_credits(c) -> bool`,
`subscription_rate_cents(c) -> int`, `subscription_price_cents(c) -> int`,
`subscription_options() -> list[dict]`, `subscription_catalog() -> dict`, `catalog()` gains `subscription`.
- [ ] tests: only starter/builder; brackets at 20/40/50/140/150/290/300/500; off-grid ValueError;
      every rate ≥ floor; strictly non-increasing rate; catalog options = price function.
- [ ] implement, run, commit.

### Task 2: Subscription bucket + hold split
**Files:** `backend/models.py` (User columns, `Subscription`, `Purchase.stripe_invoice_id`,
`LaunchBonus.slot`, migrations), `backend/subscriptions.py` (pure: `SubHold`, `split_hold`,
`carry_over`, `bucket_live`), `backend/main.py` (`_reserve_credits`, `_refund_credits`,
`_sync_balance`, `_user_dict`, `/user/credits`), `backend/tests/test_subscriptions.py`.
- [ ] tests: spend order, split across buckets, expired bucket ignored, refunds per part,
      no live bucket = old path, 402 counts sub credits, concurrent holds never negative (file SQLite threads).
- [ ] implement, run (incl. test_credits/test_trial_credits/test_payment_races), commit.

### Task 3: Stripe subscription checkout + account endpoints
**Files:** `backend/stripe_handler.py` (`ensure_customer`, `create_subscription_checkout`,
`expire_checkout`, `schedule_plan_change`, `set_cancel_at_period_end`, `cancel_now`, `refund_invoice`),
`backend/main.py` (`/subscription*`), `backend/legal.py`, tests.
- [ ] tests (Stripe faked): price tamper 409, off-grid 400, live sub 409, terms, previous open session expired,
      change/cancel/resume call Stripe and update the row, ownership.
- [ ] implement, run, commit.

### Task 4: Webhook — invoices, subscription sync, bonus slots
**Files:** `backend/main.py` (`_apply_stripe_event`, `_apply_subscription_invoice`,
`_apply_subscription_update`, `_apply_invoice_failed`, `_link_subscription_checkout`, `_maybe_launch_bonus`),
tests in `test_subscriptions.py` + `test_credits.py`.
- [ ] tests: first invoice grants + expiry; renewal carry-over (cap, once, contiguity); replayed event once;
      same invoice twice once; amount/currency/plan mismatch → 500 (Stripe retries), no grant; failed payment;
      out-of-order subscription.updated ignored; deleted; past period grants 0; duplicate live subscription →
      cancel + refund; both payload shapes; bonus first payment pack or sub, 10 not 11 (sequential and threaded).
- [ ] implement, run, commit.

### Task 5: Leads backend
**Files:** `backend/leads.py`, `backend/email_sender.py` (`send_lead_email`), `backend/models.py` (`Lead`),
`backend/main.py` (`/leads*`, lifespan job, signup/paid hooks, user deletion), `backend/tests/test_leads.py`.
- [ ] tests: capture w/ and w/o consent, consent text mismatch 409, DOI confirm/expired/forged, unsubscribe +
      one-click, signup linking (register, Google), pricing views by key and by account, paid marking, scheduler
      rules (24 h, 48 h, 3 total, stops), atomic claim, failure revert, unsubscribe link + headers in every email,
      retention purge, deletion.
- [ ] implement, run, commit.

### Task 6: Frontend
**Files:** `src/lib/catalog.ts`, `buildPricing.ts`, `src/lib/generations.ts`, `src/lib/credits.tsx`,
`src/lib/shortfall.ts`, `src/lib/subscription.ts`, `src/lib/leads.ts`, `src/pages/Pricing.tsx`,
`src/pages/Dashboard.tsx`, `src/pages/Home.tsx`, `src/pages/Landing.tsx`, `src/pages/EmailUpdates.tsx`,
`src/components/LeadCapture.tsx`, `src/components/SubscriptionCard.tsx`, `src/lib/structuredData.ts`,
`src/lib/legal.ts`, `src/pages/Legal.tsx`, `src/lib/routes.ts`, `vercel.json`, `App.tsx`, tests.
- [ ] node tests: catalog parse (2 packs + subscription + tiers), build-time parse, generations text,
      subscription view helpers, lead helpers, routes.
- [ ] implement, `npm test`, `npm run build`, commit.

### Task 7: Copy checks + docs
**Files:** `tools/check_claims.py`, `CLAUDE.md`, `backend/.env.example`.

### Task 8: Stripe test-mode simulation + local run
**Files:** `backend/tests/manual_stripe_simulation.py`.
- [ ] pack → credits; subscription → credits + expiry; renewal via test clock (carry-over); replayed webhook;
      cancel → period end → expired; bonus 10th yes / 11th no; spend order; lead flows (fake time, no real email).

### Task 9: Hostile audit, fixes, full re-run, report.
