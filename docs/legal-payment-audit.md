# RPForge legal/payment audit — 2026-09-08

## Audit before edits

The working tree was clean. Reviewed routes, shared layout/footer, all credit purchase entry points, API request models, Stripe session creation and signed webhooks, SQLAlchemy models/migrations, generation charging/history, security/IP handling, transactional email configuration, and deployment rewrites.

| Requirement | Initial status | Evidence |
| --- | --- | --- |
| Terms of Service | MISSING | No page, route or legal source |
| Refund Policy | MISSING | No page or route |
| Privacy Policy | MISSING | No page or route |
| Checkout consent | MISSING | Pricing buttons immediately called `/credits/purchase`; API accepted only pack/return URLs |
| Purchase description | EXISTS BUT INCOMPLETE | Pack credits, EUR prices and tier costs existed; no selected-package confirmation or legal disclosure |
| Credit terms | EXISTS BUT INCOMPLETE | No-expiry implementation and existing copy; no virtual-only/no-cash-value terms |
| Footer legal links | MISSING | Footer contained product navigation only |
| Purchase audit/evidence | EXISTS BUT INCOMPLETE | `stripe_events` stored event IDs and timestamps; no purchase/acceptance records |
| Credit usage evidence | EXISTS | `Generation.user_id`, ID, `credits_charged`, `created_at`, inputs/output/model/usage |
| Support/operator details | MISSING | No established support or legal operator constant; owner supplied `rpforgeai@proton.me` during this task |

Already working: server-owned credit pack prices, card-only one-time Stripe Checkout, signed webhook verification, event-ID deduplication, launch-bonus records, atomic generation credit reservation and release on failure, shared responsive layout, SPA deep-link rewrite. No expiry process or balance expiry field exists.

Problems found: no explicit paid-status gate; deduplication only by event, not Checkout Session; balance grant used read/modify/write; hardcoded “Stripe Test Mode / No real charges” banner; success URL falsely asserted that credits had already been granted; authentication callback could retry checkout using stale component state.

## Added / changed

- `/terms`, `/refund-policy`, `/privacy`: English legal copy, Last Updated dates, shared RPForge layout, inter-policy links and support email. No duplicate routes.
- Terms cover AI output review/testing, accounts, payments, credits, acceptable use, fraud, IP, availability, liability, suspension, termination and mandatory consumer rights.
- Refund policy distinguishes unused credit purchases, consumed services, verified technical failures and lawful fraud handling. Immediate-access consent is not described as a blanket waiver.
- Pricing: current catalog and currency fetched from the API; selected-package summary; required unchecked consent with clickable policy links; server-enforced boolean consent, policy versions and quoted price. Selecting a different pack clears consent. Sign-in returns to the review instead of automatically charging.
- Explicit virtual-credit/no-cash-value disclosure, true no-expiry statement, email verification requirement and support contact.
- Footer legal links. No purchase IP collection, new analytics or duplicate credit-usage ledger.

## Database changes

One additive table, `purchases`, created by the existing `Base.metadata.create_all()` startup mechanism. No existing table is altered and no historical consent is inferred. `stripe_events` is retained: it is a webhook receipt table, not a suitable place to record a checkout before any Stripe event exists.

Fields: internal purchase/user IDs; unique nullable Stripe Session ID; PaymentIntent/customer/event IDs; package; purchased credits; quoted amount/currency in minor units; paid amount/currency; optional local presentment amount/currency; terms accepted; Terms/Refund versions; exact consent text; server acceptance/creation times; successful Stripe event timestamp; grant timestamp; total/bonus credits granted; payment status.

A pending record is committed before calling Stripe. A failed/uncertain API call remains pending, never paid; its acceptance evidence is retained. Confirmed successful payment writes fulfillment and credits in one transaction. Amount, currency and package metadata must match the stored purchase. Legacy in-flight sessions without a purchase ID can still be fulfilled using the existing catalog, with acceptance fields NULL (unknown).

`payment_status` currently tracks initial purchase fulfillment (`pending`/`paid`), not subsequent refund/dispute lifecycle. The existing manual refund/credit-correction workflow remains unchanged. The event timestamp is the successful event time, not Checkout Session creation time.

Historical events already processed before rollout cannot be reconstructed into full purchase evidence from the two-column `stripe_events` table alone. Existing event IDs still prevent replay. Existing generation history is an account-level usage record, not a FIFO allocation to individual purchased packs; legacy generation rows may have unknown historical cost and admin account deletion removes generation history. No fabricated retroactive evidence is added.

## Stripe changes

- Preserved pack prices, EUR base currency, card payment methods, one-time `payment` mode, redirect flow and signature verification; no dashboard configuration or API version change.
- Added clear product description, purchase ID metadata, `client_reference_id`, matching PaymentIntent metadata, and Stripe request idempotency key tied to the internal purchase ID.
- Fulfill only paid payment-mode sessions. Continue handling `checkout.session.completed`; support `checkout.session.async_payment_succeeded` defensively without enabling new payment methods.
- Keep event-ID guard and add unique Session ID plus conditional database fulfillment claim. Balance increment is atomic. Duplicate/racing delivery does not grant twice; transaction failure rolls back evidence and credits.
- Preserve actual local-currency presentment details when supplied by Stripe Adaptive Pricing.

## Verification

Baseline: 433 tests, two errors caused by missing local `google-auth` (already declared in requirements). Installed that dependency into `/tmp/rpforge-test-deps`, without changing the project's dependency files or virtual environment.

Automated backend verification: 448 tests passed, including 15 new tests for missing/false/coerced consent, stale policy/price/credit quantity, complete purchase evidence, unpaid sessions, delayed success, mismatches, legacy sessions, Stripe failure, transaction rollback, generation usage linkage Adaptive Pricing presentment data and concurrent distinct events for one session. Existing signed webhook, pricing, charging and launch-bonus tests also pass.

Frontend production build passes; Vite reports the existing large bundle warning. `git diff --check` passes.

Real Stripe sandbox verification completed: selected Starter in the browser, confirmed the disabled checkout button before consent and enabled button after consent, created a real Stripe test Session, paid EUR 5.00 with the Stripe test card, received the signed event through Stripe CLI, and returned to the app with exactly 10 credits. Inspected the temporary purchase record: accepted policy versions and timestamp, Session/PaymentIntent linkage, EUR 500 minor units, paid/granted timestamps, 10 credits, `paid` status. Retrieved the actual test event and posted it twice using the test listener signature; both returned HTTP 200 and the balance stayed 10. No live payment or production database was used. Launch bonus was disabled only in this isolated test environment to verify exact package credit delivery; existing automated tests cover launch bonuses.

Visual/browser checks: desktop 1440×1000 and mobile 375×812; package review, consent state, legal navigation and overflow. Mobile purchase summary showed Builder / 50 credits / EUR 18.00 correctly. All three legal routes opened through their links; mobile document width equalled viewport width on Terms, Refund and Privacy. Desktop Terms was inspected at 1440px. No JavaScript exceptions were reported by the browser check. Screenshots were inspected; the mobile scroll target was adjusted to keep the review heading clear of the sticky navbar.

## Operator action before publication

Provide the real operator legal name and contact address via `VITE_LEGAL_OPERATOR` and `VITE_LEGAL_ADDRESS` (or replace the corresponding defaults in `src/lib/legal.ts`). Explicit TODO text remains on legal pages until supplied. Support is already configured as `rpforgeai@proton.me`; `VITE_SUPPORT_EMAIL` is an optional override.

Publish backend and frontend together: older frontends intentionally cannot bypass the new server consent requirement. Normal backend startup creates the new table. This task does not deploy to production.

For future policy changes, retain the released page source, update versions in both `backend/legal.py` and `frontend-react/src/lib/legal.ts`, and keep the exact checkout wording synchronized. Historical rows retain their original versions and consent text.

## Sources consulted

- [Stripe fulfillment](https://docs.stripe.com/checkout/fulfillment): paid status and idempotent session fulfillment.
- [Stripe Adaptive Pricing presentment fields](https://docs.stripe.com/changelog/basil/2025-03-31/add_presentment_details): integration versus presented currency.
- [Your Europe: returns and withdrawal](https://europa.eu/youreurope/citizens/consumers/shopping/returns/index_en.htm): digital content/services and mandatory cancellation rights.
- [Your Europe: GDPR](https://europa.eu/youreurope/business/governance-and-sustainability/digital-and-data-compliance/data-protection-gdpr/index_en.htm): transparency, processing purposes and individual rights.

## Files changed

- `backend/legal.py` — policy versions and exact consent wording.
- `backend/models.py` — additive Purchase model.
- `backend/main.py` — request validation, catalog currency, purchase persistence and atomic paid fulfillment.
- `backend/stripe_handler.py` — Stripe description, metadata and Session result.
- `backend/tests/test_credits.py` — realistic paid Session fixtures for existing tests.
- `backend/tests/test_purchase_evidence.py` — consent/evidence/payment regression tests.
- `frontend-react/src/lib/legal.ts` — versioned wording and real support/configurable operator details.
- `frontend-react/src/pages/Legal.tsx` — three shared-design legal pages.
- `frontend-react/src/pages/Pricing.tsx` — purchase review, consent, disclosures and accurate payment messages.
- `frontend-react/src/components/Footer.tsx` — legal links.
- `frontend-react/src/App.tsx` — legal routes.
- `frontend-react/.env.example` — optional public legal contact settings.
- `docs/legal-payment-audit.md` — this audit, implementation and verification record.
