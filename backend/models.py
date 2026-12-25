from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, Float, Index, LargeBinary, create_engine, text
from sqlalchemy.orm import declarative_base, deferred, sessionmaker, validates
from datetime import datetime
import os
from dotenv import load_dotenv

from security import canonical_email, network_key

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./rpforge.db")

# Render/Heroku hand out "postgres://" URLs; SQLAlchemy 2.x needs "postgresql://".
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# check_same_thread is a SQLite-only connect arg; passing it to psycopg2 errors.
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
# pool_pre_ping: a connection the database closed while it sat idle (Render's
# Postgres does after a quiet spell) is noticed and replaced when it is taken
# from the pool; without it the first request after the pause was a 500.
engine = create_engine(DATABASE_URL, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    # Nullable so Google-only accounts (no password) are valid at the ORM level.
    # NOTE: pre-existing SQLite DBs keep the old NOT NULL at the DB level (SQLite
    # can't DROP it via ALTER), so Google accounts store a bcrypt sentinel rather
    # than a real NULL — see main.py's /auth/google.
    password_hash = Column(String, nullable=True)
    # Legacy subscription columns — kept so old rows/history stay intact, no
    # longer consulted anywhere. `credits` is the single source of truth.
    plan = Column(String, default="free")
    generations_used = Column(Integer, default=0)  # lifetime counter (stats only)
    generations_limit = Column(Integer, default=3)
    credits = Column(Integer, default=0, nullable=False)
    # Tester trial (2026-09-30): a separate bucket an admin grants once per user
    # (POST /admin/grant-trial). Pays for the Standard tier only, is spent before
    # `credits`, and is ignored everywhere once `trial_expires_at` has passed —
    # checked at read time, nothing sweeps it. `trial_granted_at` stays set after
    # the bucket is spent or expired: it is what makes the grant once-per-user.
    trial_credits = Column(Integer, default=0, nullable=False)
    trial_expires_at = Column(DateTime, nullable=True)
    trial_granted_at = Column(DateTime, nullable=True)
    stripe_customer_id = Column(String, nullable=True)
    is_admin = Column(Boolean, default=False)
    # Credits are granted at signup but only usable after the email is verified
    # — blocks disposable-email credit farming. Existing users are grandfathered
    # to verified in _migrate_security.
    email_verified = Column(Boolean, default=False, nullable=False)
    # Set for accounts that signed in with Google (the stable Google `sub`
    # claim). Used to link/find the account instead of email, which can change.
    google_sub = Column(String, unique=True, index=True, nullable=True)
    signup_ip = Column(String, nullable=True)  # for per-IP signup abuse review
    created_at = Column(DateTime, default=datetime.utcnow)
    # When resend_contacts last made this verified user a Resend contact; NULL
    # means not yet, and the sync loop picks them up (_migrate_resend_contacts).
    resend_synced_at = Column(DateTime, nullable=True)
    # Raised by a password reset and by a Google sign-in that takes over a
    # never-verified row; a login token carries the version it was issued at
    # and auth.get_current_user refuses any other (_migrate_token_version).
    token_version = Column(Integer, default=0, nullable=False, server_default="0")
    # Monthly subscription (2026-10-18, subscriptions.py): this period's unspent
    # plan credits, what carried over from the period before, the plan size that
    # granted `sub_credits` (the next carry-over's cap) and when both expire —
    # the period's end, checked at read time like the trial. Spent before
    # `credits`, after the trial (main._reserve_credits).
    sub_credits = Column(Integer, default=0, nullable=False)
    sub_carry_credits = Column(Integer, default=0, nullable=False)
    sub_plan_credits = Column(Integer, nullable=True)
    sub_expires_at = Column(DateTime, nullable=True)
    # Automatic account emails (2026-10-25, lifecycle_emails.py): when the user
    # stopped them (a link in one of them, the Account switch, or a lead
    # unsubscribe for the same address). NULL = they may be sent.
    email_opt_out_at = Column(DateTime, nullable=True)
    # Anti-farming (2026-11-16, _migrate_anti_farming; spec
    # docs/superpowers/specs/2026-11-16-anti-farming-design.md). The first
    # three are derived — set by the validators below whenever `email`,
    # `signup_ip` or `verify_ip` is — so every path that makes a user fills
    # them. `email_canonical` is security.canonical_email (one inbox, one
    # account: register and a new Google account refuse one that exists; not
    # unique in the database, which may already hold aliases). The networks
    # are security.network_key (IPv4 exact, IPv6 its /64; NULL never matches).
    email_canonical = Column(String, nullable=True, index=True)
    signup_net = Column(String, nullable=True, index=True)
    verify_ip = Column(String, nullable=True)          # the request that verified the email
    verify_net = Column(String, nullable=True, index=True)
    # The page's random device id (X-Device-Id, lib/device.ts) at signup, and
    # the last one seen at a sign-in or verification.
    signup_device = Column(String, nullable=True, index=True)
    last_device = Column(String, nullable=True, index=True)
    last_device_at = Column(DateTime, nullable=True)
    # When verification withheld the signup credit and why (network, device,
    # banned_device, banned_email, flagged): the Account page says so.
    bonus_withheld_at = Column(DateTime, nullable=True)
    bonus_withheld_reason = Column(String, nullable=True)
    # Flagged for review at signup: the abuse guard's multi-account flag
    # (2026-11-15, _migrate_abuse_guard — the SIGNUP_IP_FLAG_ACCOUNTS-th or
    # later account from its signup IP in SIGNUP_IP_FLAG_HOURS, listed in
    # Admin → Abuse) and anti-farming's (2026-11-16: a banned account's device
    # id or inbox, main._flag_new_account; a badge in Admin → Users). Either
    # way no signup credit (main._bonus_block_reason) and signup itself goes on.
    signup_flagged_at = Column(DateTime, nullable=True)
    signup_flag_reason = Column(String, nullable=True)
    # An admin's ban (POST /admin/users/{id}/ban): auth.get_current_user, the
    # sign-in routes and the deploy companion refuse the account with a 403.
    banned_at = Column(DateTime, nullable=True)
    ban_reason = Column(Text, nullable=True)

    @validates("email")
    def _set_email_canonical(self, _key, value):
        self.email_canonical = canonical_email(value) if value else None
        return value

    @validates("signup_ip")
    def _set_signup_net(self, _key, value):
        self.signup_net = network_key(value)
        return value

    @validates("verify_ip")
    def _set_verify_net(self, _key, value):
        self.verify_net = network_key(value)
        return value


class StripeEvent(Base):
    """Processed Stripe webhook event ids — makes credit grants idempotent
    when Stripe retries webhook delivery."""
    __tablename__ = "stripe_events"

    id = Column(String, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Purchase(Base):
    """One checkout attempt and its fulfillment evidence; no card data or IPs.

    Created before contacting Stripe. Legacy sessions may be recorded with NULL
    consent (unknown), never fabricated acceptance. New table: create_all handles
    existing SQLite/Postgres deployments without altering their historical rows.
    """
    __tablename__ = "purchases"

    id = Column(String, primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    stripe_session_id = Column(String, unique=True, nullable=True)
    stripe_payment_intent_id = Column(String, nullable=True, index=True)
    stripe_customer_id = Column(String, nullable=True)
    stripe_event_id = Column(String, nullable=True)
    pack = Column(String, nullable=False)
    credits_purchased = Column(Integer, nullable=False)
    amount = Column(Integer, nullable=False)  # quoted amount in minor units
    currency = Column(String, nullable=False)
    amount_paid = Column(Integer, nullable=True)
    paid_currency = Column(String, nullable=True)
    presentment_amount = Column(Integer, nullable=True)
    presentment_currency = Column(String, nullable=True)
    terms_accepted = Column(Boolean, nullable=True)
    terms_version = Column(String, nullable=True)
    refund_policy_version = Column(String, nullable=True)
    consent_text = Column(Text, nullable=True)
    accepted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    purchased_at = Column(DateTime, nullable=True)  # successful Stripe event time
    granted_at = Column(DateTime, nullable=True)
    credits_granted = Column(Integer, default=0, nullable=False)  # includes bonus
    bonus_credits = Column(Integer, default=0, nullable=False)     # every bonus: new-buyer + promo
    payment_status = Column(String, default="pending", nullable=False)
    # A pack promo decided when the checkout was created (pricing.pack_promo_id,
    # e.g. "black_friday_2026") and the bonus credits it promised — part of
    # bonus_credits once granted. Written before Stripe is contacted, so a
    # checkout opened in the window and paid after it still gets what it
    # showed (the webhook reads the same figures back from the session's
    # metadata and checks them against this row). Added by _migrate_pack_promos.
    promo = Column(String, nullable=True)
    promo_bonus_credits = Column(Integer, default=0, nullable=False)
    # A paid subscription invoice is a Purchase too (pack "subscription"), so
    # revenue, profit and the Payments list need nothing new. Unique: an
    # invoice grants once whatever events refer to it (_migrate_subscriptions).
    stripe_invoice_id = Column(String, unique=True, nullable=True)
    # The unit its credit figures are in (credits v2, _migrate_credits_v2):
    # 1 = an old credit (one Standard build), 2 = a v2 credit. Stamped when the
    # checkout is created; a v1 checkout paid after the switch is granted in
    # v2 credits and restamped 2 with its figures converted (credits_v2.to_live).
    credit_unit = Column(Integer, default=1, server_default=text("1"), nullable=False)


class FxRate(Base):
    """The last exchange rate read from the ECB's daily reference file
    (crypto_pay.current_rate): one row per pair. `rate` is the decimal as the
    ECB printed it, `rate_date` the day the ECB gives it for, `fetched_at`
    when this server read it — what the 12-hour cache and the 72-hour limit
    count from. In the database so a restart does not lose the last good rate.
    Brand-new table — created by create_all, no migration."""
    __tablename__ = "fx_rates"

    pair = Column(String, primary_key=True)          # "EURUSD": US dollars for one euro
    rate = Column(String, nullable=False)
    rate_date = Column(String, nullable=True)
    fetched_at = Column(DateTime, nullable=False)


class CryptoOrder(Base):
    """One order to pay for a credit pack with USDC on Base (crypto_pay.py,
    2026-12-09). Everything the payer was shown is locked on the row when it
    is created: the pack, its credits and promo bonus, the EUR price, the
    rate, the USDC amount and the address to send it to.

    `status`: `pending` (waiting for a transaction hash until `expires_at`),
    `submitted` (a hash was entered; an admin decides), `approved` (credits
    granted: `purchase_id` is the Purchase row main._apply_credit_purchase
    wrote), `rejected` (`reject_reason` is shown to the user), `expired` (no
    hash before `expires_at`: the order can no longer be used).

    Two rules live in the database itself: `tx_hash` is unique over every
    order, and no two open orders (pending or submitted) share `usdc_cents` —
    the partial unique index below. A rejected order gives its hash back
    (`rejected_tx_hash` keeps it for the record), so the hash of a payment
    entered on the wrong order can still be entered on the right one.

    `auto_check` is what the chain said about the hash — match / mismatch /
    not_found / too_early, NULL when it could not be read — with
    `auto_check_detail` in words. It never grants anything.
    Brand-new table — created by create_all, no migration."""
    __tablename__ = "crypto_orders"

    id = Column(String, primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    pack = Column(String, nullable=False)
    credits = Column(Integer, nullable=False)                    # the pack's own count
    bonus_credits = Column(Integer, default=0, nullable=False)   # the pack promo's bonus, as at checkout
    promo = Column(String, nullable=True)
    credit_unit = Column(Integer, default=1, nullable=False)     # 1 = old credits, 2 = credits v2
    eur_cents = Column(Integer, nullable=False)                  # the pack's price when the order was made
    fx_rate = Column(String, nullable=False)                     # USD for one EUR (ECB)
    fx_date = Column(String, nullable=True)
    fx_buffer = Column(String, nullable=False)                   # CRYPTO_FX_BUFFER as a share
    usdc_cents = Column(Integer, nullable=False)                 # the exact amount to send, in 0.01 USDC
    address = Column(String, nullable=False)                     # where to send it (CRYPTO_USDC_ADDRESS then)
    status = Column(String, default="pending", nullable=False, index=True)
    tx_hash = Column(String, unique=True, nullable=True)
    rejected_tx_hash = Column(String, nullable=True)
    auto_check = Column(String, nullable=True)
    auto_check_detail = Column(Text, nullable=True)
    checked_at = Column(DateTime, nullable=True)
    tx_block_time = Column(DateTime, nullable=True)
    tx_from = Column(String, nullable=True)                      # who sent the matching (or only) transfer
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    submitted_at = Column(DateTime, nullable=True)
    decided_at = Column(DateTime, nullable=True)
    decided_by = Column(Integer, nullable=True)                  # the admin who approved or rejected
    reject_reason = Column(Text, nullable=True)
    purchase_id = Column(String, nullable=False)                 # the id its Purchase row gets when approved
    # The same evidence a card checkout keeps on its Purchase row.
    terms_version = Column(String, nullable=True)
    refund_policy_version = Column(String, nullable=True)
    consent_text = Column(Text, nullable=True)
    accepted_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("uq_crypto_orders_open_amount", "usdc_cents", unique=True,
              sqlite_where=text("status IN ('pending', 'submitted')"),
              postgresql_where=text("status IN ('pending', 'submitted')")),
    )


class LaunchBonus(Base):
    """Audit record for the launch promo: one row per user who received the
    'first N paying customers' bonus. The row's existence is what makes the
    bonus once-per-user (user_id is unique), and the global row count is the
    slots-used counter (first LAUNCH_BONUS_LIMIT customers only). Written inside
    the same Stripe-webhook transaction as the pack credits, so a replayed event
    never double-grants. Brand-new table — created by create_all, no migration."""
    __tablename__ = "launch_bonuses"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, unique=True, nullable=False, index=True)  # once per user
    credits = Column(Integer, nullable=False)            # bonus amount granted (audit)
    stripe_event_id = Column(String, nullable=True)      # the checkout event that triggered it
    created_at = Column(DateTime, default=datetime.utcnow)
    # 1..LAUNCH_BONUS_LIMIT, unique: a slot is taken by one INSERT … SELECT, so
    # two webhooks racing for the last one can't both get it (_migrate_subscriptions).
    slot = Column(Integer, unique=True, nullable=True)
    # The unit `credits` is in (credits v2, _migrate_credits_v2): 1 old, 2 v2.
    unit = Column(Integer, default=1, server_default=text("1"), nullable=False)


class Subscription(Base):
    """A monthly subscription (2026-10-18). Created when checkout opens
    (`pending`), then kept in step with Stripe by the webhook. `id` is our own
    reference, sent to Stripe as `sub_ref` in the subscription's metadata.
    `credits_per_month` and `amount_cents` are what the NEXT invoice bills (a
    plan change takes effect at the next renewal); what this period granted is
    on the user (`sub_plan_credits`). `allowed_plans` (JSON [[credits, cents]])
    is every plan this server ever set on the subscription: the webhook grants
    an invoice only for one of them — the price lock. Brand-new table."""
    __tablename__ = "subscriptions"

    id = Column(String, primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    # pending | expired (checkout never paid) | Stripe's own: incomplete, active,
    # past_due, unpaid, canceled, incomplete_expired, paused, trialing
    status = Column(String, nullable=False, default="pending")
    credits_per_month = Column(Integer, nullable=False)
    amount_cents = Column(Integer, nullable=False)
    currency = Column(String, nullable=False)
    allowed_plans = Column(Text, nullable=False)
    stripe_checkout_session_id = Column(String, unique=True, nullable=True)
    stripe_subscription_id = Column(String, unique=True, nullable=True, index=True)
    stripe_customer_id = Column(String, nullable=True)
    cancel_at_period_end = Column(Boolean, default=False, nullable=False)
    current_period_start = Column(DateTime, nullable=True)
    current_period_end = Column(DateTime, nullable=True)
    payment_failed_at = Column(DateTime, nullable=True)
    invoice_url = Column(Text, nullable=True)          # Stripe's hosted page to pay a failed invoice
    first_paid_at = Column(DateTime, nullable=True)
    first_bonus_credits = Column(Integer, default=0, nullable=False)
    last_event_created = Column(Integer, nullable=True)  # newest Stripe event applied (unix)
    terms_version = Column(String, nullable=True)
    refund_policy_version = Column(String, nullable=True)
    consent_text = Column(Text, nullable=True)
    accepted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    canceled_at = Column(DateTime, nullable=True)
    # The promo the subscription was started under (pricing.pack_promo_id's
    # sibling for plans: "black_friday_2026") and how many renewals still carry
    # unused credits over at 100% instead of the plan's 50%
    # (pricing.BLACK_FRIDAY_ROLLOVER_MONTHS at checkout; one fewer at each
    # renewal that applied it; 0 on cancellation). Decided at checkout, also
    # written into the Stripe subscription's metadata. _migrate_pack_promos.
    promo = Column(String, nullable=True)
    full_rollover_months_left = Column(Integer, default=0, nullable=False)
    # Credits v2 (_migrate_credits_v2): the v2 plan the NEXT invoice bills —
    # basic | pro | max — or NULL for a plan from before the switch (a size of
    # the old slider, kept on its own terms until it is moved:
    # tools/move_subscribers_v2.py). Its credits_per_month and allowed_plans
    # are in the server's current unit either way: the switch converts them.
    plan_key = Column(String, nullable=True)


class Lead(Base):
    """An email address left on the site (leads.py, 2026-10-18): consent,
    the double opt-in, the funnel (captured → viewed pricing → signed up →
    paid) and the email bookkeeping behind the caps. Brand-new table."""
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    status = Column(String, nullable=False, default="no_consent")  # no_consent|pending|subscribed|unsubscribed
    source_page = Column(String, nullable=True)        # the page of the first capture
    consent_at = Column(DateTime, nullable=True)
    consent_text = Column(Text, nullable=True)         # the exact text the box showed
    consent_source = Column(String, nullable=True)     # the page the box was ticked on
    confirm_sent_at = Column(DateTime, nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    unsubscribed_at = Column(DateTime, nullable=True)
    user_id = Column(Integer, nullable=True, index=True)
    viewed_pricing_at = Column(DateTime, nullable=True)
    signed_up_at = Column(DateTime, nullable=True)
    paid_at = Column(DateTime, nullable=True)
    emails_sent = Column(Integer, default=0, nullable=False)
    last_email_at = Column(DateTime, nullable=True)
    reminder_sent_at = Column(DateTime, nullable=True)
    pricing_email_sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class CreditLedger(Base):
    """Credits granted outside a purchase or an admin action — those keep their
    own records (`purchases`, `launch_bonuses`, `admin_actions`), as generation
    charges do (`generations.credits_charged`). Reasons: `signup_bonus`
    (SIGNUP_FREE_CREDITS on first email verification), `bonus_revoked` (an
    admin took back what was left of it — a negative delta, 2026-11-16) and a
    payment reversal's `refund` / `dispute` (a reversed plan invoice writes up
    to two: the bonus taken out of `credits`, and what was left of the month in
    the plan's bucket). The partial unique indexes make the
    bonus and its revocation once per user in the database itself, not just in
    code. The table came from create_all; the second index from
    _migrate_anti_farming."""
    __tablename__ = "credit_ledger"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    delta = Column(Integer, nullable=False)        # credits added (negative: removed) — users.credits, or the plan's bucket
    reason = Column(String, nullable=False)        # signup_bonus | bonus_revoked | refund | dispute | credits_v2_migration
    created_at = Column(DateTime, default=datetime.utcnow)
    # Credits v2 (_migrate_credits_v2): the unit `delta` is in (1 = old
    # credits, 2 = v2 credits), and for a `credits_v2_migration` row — one per
    # account that held anything at the switch — a JSON note of every bucket
    # before and after and the factor; for a `refund` / `dispute` row, the id
    # of the purchase reversed (2026-12-09: Admin → Payments shows the credits
    # it removed; NULL on rows from before).
    unit = Column(Integer, default=1, server_default=text("1"), nullable=False)
    note = Column(Text, nullable=True)

    __table_args__ = (
        Index("uq_credit_ledger_signup_bonus", "user_id", unique=True,
              sqlite_where=text("reason = 'signup_bonus'"),
              postgresql_where=text("reason = 'signup_bonus'")),
        Index("uq_credit_ledger_bonus_revoked", "user_id", unique=True,
              sqlite_where=text("reason = 'bonus_revoked'"),
              postgresql_where=text("reason = 'bonus_revoked'")),
    )


class CreditHold(Base):
    """One row per credit hold (main._reserve_credits), inserted in the same
    transaction as the debit: how much was taken and from which columns —
    `trial` from trial_credits, `carry` from sub_carry_credits, `fresh` from
    sub_credits, `paid` from credits; `cost` is their sum. `status` goes from
    `held` to `kept` (the run was delivered and charged; `generation_id` says
    which) or `released` (given back: `reason` is `refund` for the run's own
    release, `swept` for credit_holds.sweep, which returns a hold whose
    process died). Each of those is one conditional UPDATE … WHERE status =
    'held', so a hold is settled once. Until 2026-11-09 a hold existed only
    as the missing credits, and a killed process left nothing to restore them
    from. Brand-new table — created by create_all, no migration."""
    __tablename__ = "credit_holds"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    cost = Column(Integer, nullable=False)
    trial = Column(Integer, nullable=False, default=0)
    carry = Column(Integer, nullable=False, default=0)
    fresh = Column(Integer, nullable=False, default=0)
    paid = Column(Integer, nullable=False, default=0)
    status = Column(String, nullable=False, default="held")
    reason = Column(String, nullable=True)
    generation_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    settled_at = Column(DateTime, nullable=True)
    # Credits v2 (_migrate_credits_v2). `unit`: the unit the hold was taken in
    # (1 = old credits, 2 = v2) — a v1 hold released after the switch goes
    # back converted. `charged`: what a kept hold really charged when that is
    # less than `cost` (a metered run); the rest went back to its columns.
    unit = Column(Integer, default=1, server_default=text("1"), nullable=False)
    charged = Column(Integer, nullable=True)
    # The once-per-account price this hold was taken at (credit_holds.FIRST_PRO;
    # _migrate_hold_offer), else NULL. The index below is what makes it once.
    offer = Column(String, nullable=True)

    __table_args__ = (
        Index("ix_credit_holds_status_created", "status", "created_at"),
        Index("uq_credit_holds_offer", "user_id", "offer", unique=True,
              sqlite_where=text("offer IS NOT NULL AND status <> 'released'"),
              postgresql_where=text("offer IS NOT NULL AND status <> 'released'")),
    )


class CreditsV2State(Base):
    """The switch to credits v2, as one row (id 1) written in the same
    transaction that converted every balance — its primary key is the
    conversion's idempotency guard: a second run cannot insert it. `factor`
    is what one old credit became (the credits of one Standard build that
    day) and is what every later conversion of an old figure uses, whatever
    the prices are by then. `report` is the conversion's summary (JSON).
    Brand-new table — created by create_all."""
    __tablename__ = "credits_v2_state"

    id = Column(Integer, primary_key=True)
    migrated_at = Column(DateTime, nullable=False)
    factor = Column(Integer, nullable=False)
    credit_value_eur = Column(String, nullable=False)
    target_margin = Column(String, nullable=False)
    report = Column(Text, nullable=True)


class AdminAction(Base):
    """Audit trail of everything an admin does: every change (credit grants,
    trials, admin rights, deletions, surveys), every 2FA event (set up, unlock,
    wrong code, re-auth, reset, logout) and every admin page read ("view",
    reason = the request line). Who (`actor_id`), what, when and from where
    (`ip`, `user_agent`; added by _migrate_admin_audit). Append-only — one row
    per action, never updated."""
    __tablename__ = "admin_actions"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, nullable=False, index=True)       # admin who acted
    target_user_id = Column(Integer, nullable=True, index=True)  # user acted upon
    action = Column(String, nullable=False)                      # add_credits | grant_trial | toggle_admin | delete_user | send_survey | 2fa_* | reauth* | view
    amount = Column(Integer, nullable=True)                      # e.g. credit delta
    # The unit a credit `amount` is in (credits v2, _migrate_credits_v2): 1 =
    # old credits, 2 = v2 credits.
    credit_unit = Column(Integer, default=1, server_default=text("1"), nullable=False)
    reason = Column(Text, nullable=True)
    ip = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AdminMfa(Base):
    """An admin's authenticator app (TOTP, 2026-10-06). `secret_enc` is the
    secret encrypted by admin_security; `confirmed_at` stays NULL until the
    first code proves the app was set up. `last_step` is the last code's time
    step — a code is never accepted twice. `backup_codes` is a JSON list of the
    HMACs of the unused backup codes. One row per admin; a 2FA reset deletes it.
    Brand-new table — created by create_all, no migration."""
    __tablename__ = "admin_mfa"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, unique=True, nullable=False, index=True)
    secret_enc = Column(Text, nullable=False)
    confirmed_at = Column(DateTime, nullable=True)
    last_step = Column(Integer, nullable=True)
    backup_codes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AdminSession(Base):
    """An admin session opened with an authenticator code: the browser sends
    the token as X-Admin-Session next to the login token. Only its SHA-256 is
    stored. It ends after admin_security.IDLE_MINUTES without an admin request
    or MAX_HOURS after it started; `reauth_at` is the last fresh code, which
    money and access actions need within REAUTH_MINUTES. Brand-new table —
    created by create_all, no migration."""
    __tablename__ = "admin_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    token_hash = Column(String, unique=True, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(DateTime, nullable=False)
    reauth_at = Column(DateTime, nullable=True)
    ip = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)


class AuthFailure(Base):
    """One failed sign-in step, for temporary lockouts (lockout.py): `kind`
    "login" (subject = the normalized email), "admin_2fa" or "admin_password"
    (subject = the user id). Rows older than lockout.KEEP_DAYS are pruned as new
    ones arrive. Brand-new table — created by create_all, no migration."""
    __tablename__ = "auth_failures"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String, nullable=False, index=True)
    subject = Column(String, nullable=False, index=True)
    ip = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class Generation(Base):
    __tablename__ = "generations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    type = Column(String, nullable=False)          # lore | mission | npc | business
    input_params = Column(Text, nullable=False)    # JSON string
    output = Column(Text, nullable=True)           # JSON string — null if AI failed
    # ScriptForge model-tier accounting (added 2026-08-02). `model` is the
    # Anthropic model id that produced this generation (null for local-model
    # generators). `token_usage` is a JSON dict of Anthropic token counts so the
    # admin cost view can price real spend. `credits_charged` is what was
    # actually deducted (0 for failures — mirrors the deduct-on-usable rule).
    model = Column(String, nullable=True)
    token_usage = Column(Text, nullable=True)
    credits_charged = Column(Integer, default=0, nullable=False)
    # Screenshots sent with this generation (Screenshot → script, 2026-10-08;
    # added by _migrate_generation_images). They cost no extra credits; the
    # count sits next to token_usage so /admin/costs can price image builds.
    image_count = Column(Integer, default=0, nullable=False)
    # Why a generation delivered nothing (2026-10-28, _migrate_generation_failure):
    # "<category>: <text>" (main._failure_record), NULL on a delivered one and on
    # rows from before. Until then the reason was only in the chat and the logs,
    # and Admin → Generations showed "Failed" alone.
    failure = Column(Text, nullable=True)
    # How the run went (2026-11-30, _migrate_generation_run): every model
    # call's stop reason in order ("end_turn", "max_tokens,end_turn",
    # "refusal:cyber,refusal:cyber", "interrupted"), the output tokens it was
    # billed, how many model calls it made and the stage it was in when it
    # ended ("writing", "continuing", "checking", "correcting", a step of a
    # build in parts). Until then the stop reason was only in the logs, and a
    # failed row could not say whether the model had been cut off, had refused
    # or had never been reached. NULL on rows from before, and where no call
    # was tracked.
    stop_reason = Column(String, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    attempts = Column(Integer, nullable=True)
    last_stage = Column(String, nullable=True)
    # UI Preview (2026-10-26): the version shown (NULL = the output itself,
    # version 1) and how many of the free element edits are used.
    ui_version = Column(Integer, nullable=True)
    ui_free_edits_used = Column(Integer, default=0, nullable=False)
    # The unit `credits_charged` is in (credits v2, _migrate_credits_v2): 1 =
    # old credits, 2 = v2 credits — the unit of the hold that paid for it.
    # `credits_quoted` is what a v2 run was shown and held before it ran (a
    # metered run may be charged less, never more); NULL on rows from before.
    credit_unit = Column(Integer, default=1, server_default=text("1"), nullable=False)
    credits_quoted = Column(Integer, nullable=True)
    # What the run brought in and what it cost (2026-12-07, size_quote.py;
    # _migrate_generation_margin). `flow`/`tier`: what it was (admin_metrics.
    # generation_flow, the model's tier). `est_*`: its size quote, NULL for a
    # run without one — `est_input_tokens` the request, `est_content_tokens`
    # the user's part of it. `input_tokens` beside the row's `output_tokens`:
    # what it was really billed. `actual_cost_eur`: its model calls at list
    # prices. `revenue_eur` = credits_charged × `net_per_credit_eur`, what a
    # credit of the bucket it was paid from nets (`revenue_source`: pack,
    # subscription, mixed, or floor when nobody is known to have paid for it);
    # 0 for a failed run, whose `margin_eur` is then its whole cost, negative.
    flow = Column(String, nullable=True)
    tier = Column(String, nullable=True)
    input_tokens = Column(Integer, nullable=True)
    est_input_tokens = Column(Integer, nullable=True)
    est_content_tokens = Column(Integer, nullable=True)
    est_output_tokens = Column(Integer, nullable=True)
    est_cost_eur = Column(Float, nullable=True)
    actual_cost_eur = Column(Float, nullable=True)
    net_per_credit_eur = Column(Float, nullable=True)
    revenue_source = Column(String, nullable=True)
    revenue_eur = Column(Float, nullable=True)
    margin_eur = Column(Float, nullable=True)
    margin_pct = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class GenerationVersion(Base):
    """A later version of a generation's files, made in the UI Preview
    (2026-10-26): an element edit or a new NUI design. The generation's own
    output is version 1 and is never rewritten (it is the build's billing
    record); `generations.ui_version` names the version shown (NULL = 1), and
    every reader of the resource's files goes through ui_versions.current_files.
    `files` is the whole file set after the change; `base_version` the version
    it was made from, which Undo goes back to. `billing_generation_id` is the
    ui_edit / ui_redesign generation row that recorded its model, tokens and
    credits. Brand-new table — created by create_all."""
    __tablename__ = "generation_versions"

    id = Column(Integer, primary_key=True, index=True)
    generation_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    version = Column(Integer, nullable=False)
    base_version = Column(Integer, nullable=False)
    kind = Column(String, nullable=False)            # ui_edit | ui_redesign
    files = Column(Text, nullable=False)             # JSON [{name, language, content}]
    changes = Column(Text, nullable=True)            # JSON [{name, status, diff, added, removed}]
    instruction = Column(Text, nullable=True)
    selector = Column(Text, nullable=True)           # the picked element (element edits)
    verification = Column(Text, nullable=True)       # JSON report of the files after the change
    credits_charged = Column(Integer, default=0, nullable=False)
    free = Column(Boolean, default=False, nullable=False)
    billing_generation_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (Index("uq_generation_versions_version", "generation_id", "version", unique=True),)


class UploadedImage(Base):
    """A screenshot uploaded for Screenshot → script (2026-10-08), already
    cleaned by image_upload.process_image (no metadata, ≤ 1568 px). `data` is
    the image itself and goes back to NULL when it expires — 24 h after upload
    while no generation used it, and IMAGE_TTL_AFTER_USE after the last
    generation that used it finished (image_store). The row stays so the chat
    can say a screenshot was there. Attached to the user message it was sent
    with (`message_id`) at its place in that turn's image_ids (`position`).
    Created by create_all; `position` came later (_migrate_uploaded_image_position).
    `data` is deferred: checking, attaching or listing images never reads it."""
    __tablename__ = "uploaded_images"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    media_type = Column(String, nullable=False)
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)
    size_bytes = Column(Integer, nullable=False)
    data = deferred(Column(LargeBinary, nullable=True))
    conversation_id = Column(Integer, nullable=True, index=True)
    message_id = Column(Integer, nullable=True, index=True)
    # Its place (0, 1) in the turn's image_ids — the order the user attached
    # them. Ids are given as uploads finish, and the browser shrinks a big
    # screenshot first, so the one attached first can get the higher id.
    # NULL on rows sent before the column (they keep their id order).
    position = Column(Integer, nullable=True)
    generation_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    deleted_at = Column(DateTime, nullable=True)


class GenerationJob(Base):
    """A paid chat run on record (2026-11-30, generation_jobs.py): a build, a
    conversion or a fix that runs as a job of the server's own, not of the
    HTTP response that started it. `status` goes from `running` to `done`
    (delivered: `generation_id` says which), `failed` or `cancelled` — or to
    `interrupted` when a shutdown ended the process under it, and back to
    `running` when the next process starts it again from `spec` (JSON: what
    main._start_chat_build needs; NULL for a job that cannot be started
    again). `runner` is the process running it and `heartbeat_at` when that
    process last said so: a running job whose runner stopped beating is taken
    over, at most generation_jobs.MAX_RESUMES times (`attempts`).
    `pending_message_id` is its placeholder in the thread and `hold_id` its
    credit hold, both kept across a restart. Brand-new table — created by
    create_all, no migration."""
    __tablename__ = "generation_jobs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    conversation_id = Column(Integer, nullable=False, index=True)
    kind = Column(String, nullable=False)              # build | convert | fix
    status = Column(String, nullable=False, default="running", index=True)
    runner = Column(String, nullable=False)
    heartbeat_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    attempts = Column(Integer, nullable=False, default=0)
    spec = Column(Text, nullable=True)
    # What the starts before this one spent (token usage, JSON): a job a
    # shutdown interrupted keeps it, and the row the job ends as carries it.
    usage = Column(Text, nullable=True)
    pending_message_id = Column(Integer, nullable=True)
    hold_id = Column(Integer, nullable=True)
    generation_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)


class Conversation(Base):
    """ScriptForge chat thread (2026-09-26). Brand-new table — created by
    create_all, no migration. `framework`/`tier` remember the composer's last
    selection so reopening a chat restores it. `platform` (platforms.py) is
    the game every build of the chat is for: set by its first turn, never
    changed after it."""
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    title = Column(String, nullable=False, default="New chat")
    framework = Column(String, nullable=False, default="QBCore")
    platform = Column(String, nullable=False, default="gta5-fivem", server_default="gta5-fivem")
    tier = Column(String, nullable=False, default="standard")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class ChatMessage(Base):
    """One message in a Conversation. `kind` is text|plan|build|convert|error.
    Build/convert messages point at their `generations` row (which holds the
    files and the billing record) instead of duplicating the output here."""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, nullable=False, index=True)
    role = Column(String, nullable=False)          # user | assistant
    kind = Column(String, nullable=False)          # text | plan | build | convert | error
    content = Column(Text, nullable=False, default="")
    generation_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class DeployServer(Base):
    """A FiveM server the companion resource (rpforge_deploy) has paired to a
    user's account. Authenticated on deploy endpoints by a long-lived opaque
    deploy token whose SHA-256 hash is stored here — the plaintext is shown to
    the companion exactly once at pairing and never persisted. Revocation =
    deleting this row, so a revoked token stops working on the very next call.
    Deploying costs nothing; this table is unrelated to credits."""
    __tablename__ = "deploy_servers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    # Client-generated stable id (a UUID the companion self-assigns), unique so a
    # deploy token resolves to exactly one server row.
    server_id = Column(String, unique=True, index=True, nullable=False)
    token_hash = Column(String, index=True, nullable=False)  # sha256 hex of the deploy token
    name = Column(String, nullable=True)                 # human label for the UI
    last_seen = Column(DateTime, nullable=True)          # updated on each poll
    created_at = Column(DateTime, default=datetime.utcnow)


class DeployPairCode(Base):
    """A short-lived, single-use pairing code minted by the web UI (POST
    /deploy/pair) and consumed by the companion (POST /deploy/exchange) to obtain
    a deploy token. Only the code's SHA-256 hash is stored. `used` + `expires_at`
    make it one-shot and time-bound so a leaked/guessed code has a tiny window."""
    __tablename__ = "deploy_pair_codes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    code_hash = Column(String, unique=True, index=True, nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Deployment(Base):
    """One queued install of a generation's files onto a paired server. Queued by
    the owner from the web UI, polled/fulfilled by that server's companion. Status
    moves queued → installing → installed | action_required | failed. The
    companion can never auto-start a freshly-deployed resource (FXServer's
    filesystem sandbox blocks a runtime permission grant, and nested resource
    folders aren't auto-discovered — see companion/rpforge_deploy/server.lua), so
    a normal successful deploy ends at `action_required`: files are staged inside
    the companion's own folder and `error` carries the exact manual step (move +
    `ensure <slug>`) instead of a real error. `failed` is reserved for deploys
    that didn't even get that far. No credits are involved — the generation was
    already paid for at creation time."""
    __tablename__ = "deployments"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    server_id = Column(String, nullable=False, index=True)
    generation_id = Column(Integer, nullable=False, index=True)
    status = Column(String, default="queued", nullable=False)  # queued|installing|installed|action_required|failed
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class SiteSession(Base):
    """One visit (one browser tab) — how long people stay on the site, for the
    admin panel. `id` is a random id the tab makes for itself and keeps in
    sessionStorage; no IP, user agent or cookie is stored. The tab sends a
    heartbeat while it is visible and the visitor is active, and each heartbeat
    adds the time since the previous one to `active_seconds` (see
    site_analytics.credit_heartbeat), so an idle or background tab stops counting."""
    __tablename__ = "site_sessions"

    id = Column(String, primary_key=True)
    user_id = Column(Integer, nullable=True, index=True)   # set once the visitor is signed in
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    active_seconds = Column(Integer, default=0, nullable=False)


class SiteEvent(Base):
    """One step of a visit, for the admin panel's visit journeys: a page the tab
    was on (`kind` "page", `label` = the path without query string, `seconds` =
    active time spent there, grown by heartbeats), or something that happened on
    it ("action" like "Build · RPForge 2.0" / "Opened checkout", "error" with the
    message shown). The last events before a visit went quiet are the best
    available answer to "why did they leave"."""
    __tablename__ = "site_events"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, nullable=False, index=True)
    kind = Column(String, nullable=False)          # page | action | error
    label = Column(String, nullable=False)
    seconds = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class GuidedGate(Base):
    """One time the Plan step asked its questions before a first plan
    (first_build.py, 2026-12-10): why (`trigger` short = under
    first_build.SHORT_WORDS words, model = the question model judged it
    vague), the idea's words, the question step's 0-credit chat_plan row and
    how it ended — `outcome` answered (the card), composer (typed in the
    composer instead), skipped ("Plan anyway", paid accounts only) or NULL
    while open. `first_build`: the user had no delivered build then. The
    build it led to is read off the chat (Admin → Overview). Brand-new table
    — created by create_all. Credits are not involved."""
    __tablename__ = "guided_gates"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    conversation_id = Column(Integer, nullable=False, index=True)
    generation_id = Column(Integer, nullable=True)      # the question step's chat_plan row
    message_id = Column(Integer, nullable=True)         # the questions message
    trigger = Column(String, nullable=False)            # short | model
    words = Column(Integer, nullable=False, default=0)
    language = Column(String, nullable=True)
    fallback = Column(Boolean, nullable=False, default=False)  # fixed questions: the model failed
    first_build = Column(Boolean, nullable=False, default=False)
    outcome = Column(String, nullable=True)             # answered | composer | skipped
    answered_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class FeatureMark(Base):
    """When a change went live: one row per name, written once, the first
    time a server with the change starts (models.mark_feature). Admin →
    Overview splits a measure into before and since it (the guided first
    build's Down rate). Brand-new table — created by create_all."""
    __tablename__ = "feature_marks"

    name = Column(String, primary_key=True)
    started_at = Column(DateTime, nullable=False)


class GenerationFeedback(Base):
    """A user's rating of one of their own generations (2026-10-03): thumbs up or
    down, whether it ran on their server, and an optional comment. One row per
    (user, generation), enforced by the unique index and replaced in place when
    they change their mind (feedback_store.save_feedback). Only the owner of a
    usable, non-plan generation can rate it. Brand-new table — created by
    create_all, no migration. Credits are not involved."""
    __tablename__ = "generation_feedback"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    generation_id = Column(Integer, nullable=False, index=True)
    rating = Column(String, nullable=False)          # up | down
    ran_on_server = Column(String, nullable=True)    # yes | no | not_tried
    comment = Column(Text, nullable=True)            # ≤ 1000 chars, NULL when empty
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)  # set on every save

    __table_args__ = (
        Index("uq_generation_feedback_user_gen", "user_id", "generation_id", unique=True),
    )


class ProductSurvey(Base):
    """The one-time product survey (2026-10-03): an admin emails it from the
    admin panel, and the user answers on the site's /feedback page without
    logging in. One row per user, ever — the unique `user_id` is the gate, so
    two admins sending at once can't both email the same person. The link's
    token is random and opaque (not a JWT, so it can never act as a login), and
    only its SHA-256 hash is stored, like a deploy pairing code. Answers are
    written once, by a conditional UPDATE on `answered_at IS NULL`. Brand-new
    table — created by create_all, no migration. Credits are not involved."""
    __tablename__ = "product_surveys"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, unique=True, nullable=False, index=True)       # once per user
    token_hash = Column(String, unique=True, nullable=False, index=True)    # sha256 hex of the link token
    sent_by = Column(Integer, nullable=True)                                # admin user id
    sent_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    answered_at = Column(DateTime, nullable=True)
    usefulness = Column(Integer, nullable=True)        # 1–5
    purchase_status = Column(String, nullable=True)    # bought | plan_to | no
    # price | script_quality | not_needed | missing_feature | other; always NULL
    # when purchase_status is "bought"
    blocker = Column(String, nullable=True)
    improve = Column(Text, nullable=True)              # ≤ 1000 chars, NULL when empty


class CheckerStat(Base):
    """Aggregate counters for the free Script Checker (2026-11-09): `checks`,
    `checks:<paste|zip>`, `rule:<id>` (checks in which the rule fired) and
    `cta:<fix|convert|generate>`. The only thing the checker writes — never
    code, file names or IPs. Brand-new table — created by create_all."""
    __tablename__ = "checker_stats"

    key = Column(String, primary_key=True)
    count = Column(Integer, nullable=False, default=0)


class UserEmail(Base):
    """One automatic account email sent to a user (lifecycle_emails.py,
    2026-10-25). The unique (user_id, kind, key) makes each one once-only: the
    row is committed before the email goes out and deleted again if the send
    fails. Brand-new table — created by create_all, no migration."""
    __tablename__ = "user_emails"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    kind = Column(String, nullable=False)     # plan_expiring | credits_out | first_script | inactive | crypto_approved
    key = Column(String, nullable=False)      # a period end, a purchase time, "once", a last activity, a crypto order
    sent_at = Column(DateTime, nullable=False, index=True)

    __table_args__ = (Index("uq_user_emails_once", "user_id", "kind", "key", unique=True),)


class ModelCall(Base):
    """One request to an endpoint that runs a model (abuse_guard, 2026-11-15):
    `status` "admitted" — it passed the guard; `ended_at` stays NULL while it
    runs (a paid stream until its run ends, even after the client left) — or
    "refused", a request the 10-minute window turned away, which the strike
    rule counts. Rate windows and concurrency per user and per IP are read
    from here, so they hold across restarts (an account's own across workers
    and instances too: abuse_guard locks its row for each admission). While a
    call runs, its process sets `seen_at` every abuse_guard.HEARTBEAT_SECONDS;
    a row with no `ended_at` that it stopped setting for
    abuse_guard.SILENT_AFTER — the process died mid-run — no longer counts as
    running, nor any after main.RUN_MAX_SECONDS plus a margin. Deleted after
    retention.MODEL_CALL_RETENTION. New table — created by create_all;
    `seen_at` came later (_migrate_abuse_guard)."""
    __tablename__ = "model_calls"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    ip = Column(String, nullable=True, index=True)
    endpoint = Column(String, nullable=False)
    kind = Column(String, nullable=False)                  # free | paid
    status = Column(String, nullable=False, default="admitted")  # admitted | refused
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    ended_at = Column(DateTime, nullable=True)
    seen_at = Column(DateTime, nullable=True)              # the running call's last heartbeat


class AbuseStrike(Base):
    """A request only a client that bypasses the site's own pages can send
    (abuse_guard): an input over STRIKE_OVERSIZE_FACTOR times its cap, or the
    STRIKE_RATE_LIMITED-th request the rate window refused. Who, from where,
    which endpoint, how big against what cap, and when. `suspension_id` is the
    suspension it led to (a strike counts toward one suspension only);
    `cleared_at`/`cleared_by` an admin's Clear strikes. Brand-new table."""
    __tablename__ = "abuse_strikes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    ip = Column(String, nullable=True)
    endpoint = Column(String, nullable=False)
    reason = Column(String, nullable=False)                # oversized_input | rate_limited
    field = Column(String, nullable=True)                  # the capped input, for oversized_input
    input_size = Column(Integer, nullable=True)
    limit_value = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    suspension_id = Column(Integer, nullable=True)
    cleared_at = Column(DateTime, nullable=True)
    cleared_by = Column(Integer, nullable=True)


class AccountSuspension(Base):
    """An account that may not run models (abuse_guard): `suspended` until
    `ends_at` (automatic, SUSPEND_HOURS), `banned_pending_review` (automatic, a
    second suspension within REPEAT_SUSPENSION_DAYS) or `banned` (an admin's),
    both with no end until an admin lifts them. `created_by` NULL = automatic.
    Login, history, Deploy and purchases are unaffected; credits are never
    touched. The active one is the newest with `lifted_at` NULL whose `ends_at`
    is NULL or still ahead. Brand-new table — created by create_all."""
    __tablename__ = "account_suspensions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    status = Column(String, nullable=False)                # suspended | banned_pending_review | banned
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    ends_at = Column(DateTime, nullable=True)
    created_by = Column(Integer, nullable=True)
    lifted_at = Column(DateTime, nullable=True)
    lifted_by = Column(Integer, nullable=True)


class AbuseAlert(Base):
    """An email the abuse guard sent the admins: an automatic suspension, or a
    paying account over REFUNDED_DAILY_BUDGET_EUR (one a user per budget
    window — this row is what says one went out). Brand-new table."""
    __tablename__ = "abuse_alerts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    kind = Column(String, nullable=False)                  # suspended | banned_pending_review | refunded_budget
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class MetaEvent(Base):
    """One Purchase for Meta's Conversions API (meta_tracking.py, 2026-12-18),
    keyed by the Stripe Checkout Session id — the event_id the browser's Pixel
    sends too, so Meta counts the purchase once. Written when a checkout
    starts, and only for a buyer who accepted marketing cookies: no row, no
    server event. The browser context (fbp, fbc, IP, user agent, page) is
    wiped once the event is sent or has failed; a row never sent is deleted
    after meta_tracking.CONTEXT_RETENTION. The unique (event_name, event_id)
    and the conditional waiting → sending UPDATE make the send once-only.
    Brand-new table — created by create_all, no migration."""
    __tablename__ = "meta_events"

    id = Column(Integer, primary_key=True, index=True)
    event_name = Column(String, nullable=False)              # Purchase
    event_id = Column(String, nullable=False)                # the Stripe Checkout Session id
    user_id = Column(Integer, nullable=False, index=True)
    kind = Column(String, nullable=False)                    # pack | subscription
    status = Column(String, nullable=False, default="waiting")   # waiting | sending | sent | failed
    fbp = Column(String, nullable=True)
    fbc = Column(String, nullable=True)
    client_ip = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    source_url = Column(String, nullable=True)
    value_cents = Column(Integer, nullable=True)
    currency = Column(String, nullable=True)
    attempts = Column(Integer, nullable=False, default=0)
    http_status = Column(Integer, nullable=True)
    error = Column(String, nullable=True)                    # Meta's own message, short; never the token
    test = Column(Boolean, nullable=False, default=False)    # sent with META_TEST_EVENT_CODE
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    sent_at = Column(DateTime, nullable=True, index=True)    # the last attempt, sent or failed

    __table_args__ = (Index("uq_meta_events_once", "event_name", "event_id", unique=True),)


def _migrate_abuse_guard(target_engine):
    """Additive migration (2026-11-15): the multi-account flag on a
    pre-existing users table (`signup_flagged_at`, `signup_flag_reason`), each
    only if absent; existing accounts read NULL, never flagged. The guard's
    own tables are new and come from create_all; `model_calls.seen_at` (the
    heartbeat) is added to one created before it."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    if "model_calls" in tables and "seen_at" not in [c["name"] for c in inspector.get_columns("model_calls")]:
        with target_engine.begin() as conn:
            conn.execute(text("ALTER TABLE model_calls ADD COLUMN seen_at TIMESTAMP"))
    if "users" not in tables:
        return
    columns = [c["name"] for c in inspector.get_columns("users")]
    with target_engine.begin() as conn:
        if "signup_flagged_at" not in columns:
            conn.execute(text("ALTER TABLE users ADD COLUMN signup_flagged_at TIMESTAMP"))
        if "signup_flag_reason" not in columns:
            conn.execute(text("ALTER TABLE users ADD COLUMN signup_flag_reason VARCHAR"))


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


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables():
    Base.metadata.create_all(bind=engine)
    _migrate_credits(engine)
    _migrate_security(engine)
    _migrate_generation_tiers(engine)
    _migrate_google(engine)
    _migrate_trial_credits(engine)
    _migrate_admin_audit(engine)
    _migrate_generation_images(engine)
    _migrate_generation_failure(engine)
    _migrate_generation_run(engine)
    _migrate_generation_margin(engine)
    _migrate_uploaded_image_position(engine)
    _migrate_resend_contacts(engine)
    _migrate_token_version(engine)
    _migrate_indexes(engine)
    _migrate_subscriptions(engine)
    _migrate_lifecycle_emails(engine)
    _migrate_pack_promos(engine)
    _migrate_generation_versions(engine)
    _migrate_abuse_guard(engine)
    _migrate_anti_farming(engine)
    _migrate_credits_v2(engine)
    _migrate_hold_offer(engine)
    _migrate_conversation_platform(engine)
    mark_feature(engine, "guided_first_build")


def mark_feature(target_engine, name: str) -> None:
    """Record when `name` went live (FeatureMark), once: an existing row is
    never moved, so a restart or a second instance keeps the first start."""
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    try:
        with target_engine.begin() as conn:
            have = conn.execute(text("SELECT 1 FROM feature_marks WHERE name = :n"), {"n": name}).first()
            if have is None:
                conn.execute(text("INSERT INTO feature_marks (name, started_at) VALUES (:n, :at)"),
                             {"n": name, "at": datetime.utcnow()})
    except IntegrityError:
        pass    # another instance starting at the same moment wrote it first


def _migrate_credits_v2(target_engine):
    """Additive migration (2026-12-06) for credits v2: the unit stamps —
    purchases.credit_unit, generations.credit_unit / credits_quoted,
    credit_ledger.unit / note, credit_holds.unit / charged,
    launch_bonuses.unit, admin_actions.credit_unit — and
    subscriptions.plan_key, only if absent. Every existing row is unit 1 (an
    old credit), which is what the defaults say; nothing is converted here —
    the switch itself is credits_v2.migrate."""
    from sqlalchemy import inspect, text

    wanted = {
        "purchases": (("credit_unit", "INTEGER NOT NULL DEFAULT 1"),),
        "generations": (("credit_unit", "INTEGER NOT NULL DEFAULT 1"), ("credits_quoted", "INTEGER")),
        "credit_ledger": (("unit", "INTEGER NOT NULL DEFAULT 1"), ("note", "TEXT")),
        "credit_holds": (("unit", "INTEGER NOT NULL DEFAULT 1"), ("charged", "INTEGER")),
        "subscriptions": (("plan_key", "VARCHAR"),),
        "launch_bonuses": (("unit", "INTEGER NOT NULL DEFAULT 1"),),
        "admin_actions": (("credit_unit", "INTEGER NOT NULL DEFAULT 1"),),
    }
    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    with target_engine.begin() as conn:
        for table, columns in wanted.items():
            if table not in tables:
                continue
            have = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns:
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def _migrate_hold_offer(target_engine):
    """Additive migration (2026-12-25): `offer` on a pre-existing credit_holds
    table and the partial unique index that gives an account each offer once.
    Safe to re-run; older rows read NULL (no offer)."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "credit_holds" not in inspector.get_table_names():
        return
    have = {c["name"] for c in inspector.get_columns("credit_holds")}
    with target_engine.begin() as conn:
        if "offer" not in have:
            conn.execute(text("ALTER TABLE credit_holds ADD COLUMN offer VARCHAR"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_credit_holds_offer ON credit_holds (user_id, offer) "
                          "WHERE offer IS NOT NULL AND status <> 'released'"))


# _migrate_anti_farming's columns on a pre-existing users table, and their
# indexes (create_all names a new table's `index=True` columns the same way).
_ANTI_FARMING_COLUMNS = (
    ("email_canonical", "VARCHAR"),
    ("signup_net", "VARCHAR"),
    ("verify_ip", "VARCHAR"),
    ("verify_net", "VARCHAR"),
    ("signup_device", "VARCHAR"),
    ("last_device", "VARCHAR"),
    ("last_device_at", "TIMESTAMP"),
    ("bonus_withheld_at", "TIMESTAMP"),
    ("bonus_withheld_reason", "VARCHAR"),
    ("signup_flagged_at", "TIMESTAMP"),
    ("signup_flag_reason", "VARCHAR"),
    ("banned_at", "TIMESTAMP"),
    ("ban_reason", "TEXT"),
)
_ANTI_FARMING_INDEXES = ("email_canonical", "signup_net", "verify_net", "signup_device", "last_device")


def _migrate_anti_farming(target_engine):
    """Additive migration (2026-11-16) for the anti-farming rules and the ban:
    the users columns in _ANTI_FARMING_COLUMNS and their indexes, each only if
    absent, and the partial unique index that makes `bonus_revoked` once per
    user. `email_canonical` and `signup_net` are backfilled for rows that have
    none, computed in Python by the same functions the model uses
    (security.canonical_email / network_key), so it is the same on Postgres and
    SQLite; a second run finds nothing to fill. `signup_flagged_at` /
    `signup_flag_reason` are PR #55's column names: whichever migration runs
    first adds them and the other skips them. Old accounts are not re-judged —
    no one loses a bonus they have."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    if "users" in tables:
        columns = {c["name"] for c in inspector.get_columns("users")}
        with target_engine.begin() as conn:
            for name, sql_type in _ANTI_FARMING_COLUMNS:
                if name not in columns:
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN {name} {sql_type}"))
            for column in _ANTI_FARMING_INDEXES:
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_users_{column} ON users ({column})"))
            rows = conn.execute(text(
                "SELECT id, email, email_canonical, signup_ip, signup_net FROM users "
                "WHERE email_canonical IS NULL OR (signup_net IS NULL AND signup_ip IS NOT NULL "
                "AND signup_ip <> '' AND LOWER(signup_ip) <> 'unknown')")).fetchall()
            fills = []
            for row in rows:
                canonical = row.email_canonical or (canonical_email(row.email) if row.email else None)
                net = row.signup_net or network_key(row.signup_ip)
                if (canonical, net) != (row.email_canonical, row.signup_net):
                    fills.append({"id": row.id, "canonical": canonical, "net": net})
            if fills:
                conn.execute(text("UPDATE users SET email_canonical = :canonical, signup_net = :net WHERE id = :id"),
                             fills)
    if "credit_ledger" in tables:
        with target_engine.begin() as conn:
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_credit_ledger_bonus_revoked "
                              "ON credit_ledger (user_id) WHERE reason = 'bonus_revoked'"))


def _migrate_generation_versions(target_engine):
    """Additive migration for the UI Preview (2026-10-26): `ui_version` and
    `ui_free_edits_used` on a pre-existing generations table. Each added only
    if absent, so safe to re-run; older rows read NULL (version 1, never
    edited) and 0 free edits used."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "generations" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("generations")]
    with target_engine.begin() as conn:
        if "ui_version" not in columns:
            conn.execute(text("ALTER TABLE generations ADD COLUMN ui_version INTEGER"))
        if "ui_free_edits_used" not in columns:
            conn.execute(text("ALTER TABLE generations ADD COLUMN ui_free_edits_used INTEGER NOT NULL DEFAULT 0"))


def _migrate_subscriptions(target_engine):
    """Additive migration (2026-10-18) for subscriptions and the bonus slots:
    the users' subscription bucket, purchases.stripe_invoice_id (unique), and
    launch_bonuses.slot (unique), numbered for existing rows in id order. Each
    piece only if absent, so safe to re-run. New tables come from create_all."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    with target_engine.begin() as conn:
        if "users" in tables:
            columns = [c["name"] for c in inspector.get_columns("users")]
            if "sub_credits" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN sub_credits INTEGER NOT NULL DEFAULT 0"))
            if "sub_carry_credits" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN sub_carry_credits INTEGER NOT NULL DEFAULT 0"))
            if "sub_plan_credits" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN sub_plan_credits INTEGER"))
            if "sub_expires_at" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN sub_expires_at TIMESTAMP"))
        if "purchases" in tables:
            columns = [c["name"] for c in inspector.get_columns("purchases")]
            if "stripe_invoice_id" not in columns:
                conn.execute(text("ALTER TABLE purchases ADD COLUMN stripe_invoice_id VARCHAR"))
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_purchases_stripe_invoice_id "
                                  "ON purchases (stripe_invoice_id)"))
        if "launch_bonuses" in tables:
            columns = [c["name"] for c in inspector.get_columns("launch_bonuses")]
            if "slot" not in columns:
                conn.execute(text("ALTER TABLE launch_bonuses ADD COLUMN slot INTEGER"))
                conn.execute(text("UPDATE launch_bonuses SET slot = (SELECT COUNT(*) FROM launch_bonuses b2 "
                                  "WHERE b2.id <= launch_bonuses.id) WHERE slot IS NULL"))
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_launch_bonuses_slot "
                                  "ON launch_bonuses (slot)"))


def _migrate_lifecycle_emails(target_engine):
    """Additive migration (2026-10-25): `email_opt_out_at` on a pre-existing
    users table. Added only if absent, so safe to re-run. An account whose
    address had already unsubscribed from the lead emails starts opted out, on
    the date of that unsubscribe (an objection to our emails covers these too);
    everyone else reads NULL (not opted out). Standard SQL, for Postgres and
    SQLite alike; runs once, with the column."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    if "users" not in tables:
        return
    columns = [c["name"] for c in inspector.get_columns("users")]
    if "email_opt_out_at" in columns:
        return
    with target_engine.begin() as conn:
        conn.execute(text("ALTER TABLE users ADD COLUMN email_opt_out_at TIMESTAMP"))
        if "leads" in tables:
            conn.execute(text(
                "UPDATE users SET email_opt_out_at = ("
                " SELECT COALESCE(leads.unsubscribed_at, leads.updated_at) FROM leads"
                " WHERE leads.email = LOWER(users.email) AND leads.status = 'unsubscribed')"
                " WHERE email_opt_out_at IS NULL AND EXISTS ("
                " SELECT 1 FROM leads"
                " WHERE leads.email = LOWER(users.email) AND leads.status = 'unsubscribed')"))


# Columns the admin panel, the plan caps and the retention jobs filter or sort
# by on every request, on tables that only grow. create_all never adds an index
# to a table that already exists, so they are created here by name.
_ADDED_INDEXES = (
    ("ix_generations_created_at", "generations", "created_at"),
    ("ix_generations_type", "generations", "type"),
    ("ix_site_events_created_at", "site_events", "created_at"),
    ("ix_chat_messages_generation_id", "chat_messages", "generation_id"),
)


def _migrate_indexes(target_engine):
    """Additive (2026-11-09): the indexes in _ADDED_INDEXES, each only when
    its table exists. IF NOT EXISTS makes it safe to re-run."""
    from sqlalchemy import inspect, text

    tables = set(inspect(target_engine).get_table_names())
    with target_engine.begin() as conn:
        for name, table, column in _ADDED_INDEXES:
            if table in tables:
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({column})"))


def _migrate_token_version(target_engine):
    """Additive migration (2026-11-09): `token_version` on a pre-existing users
    table, 0 for everyone — the version of every token already out there."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "users" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("users")]
    if "token_version" in columns:
        return
    with target_engine.begin() as conn:
        conn.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"))


def _migrate_resend_contacts(target_engine):
    """Additive migration (2026-10-14): `resend_synced_at` on a pre-existing
    users table. Added only if absent, so safe to re-run; every existing user
    reads NULL, which is what makes the first sync the backfill."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "users" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("users")]
    if "resend_synced_at" in columns:
        return
    with target_engine.begin() as conn:
        conn.execute(text("ALTER TABLE users ADD COLUMN resend_synced_at TIMESTAMP"))


def _migrate_uploaded_image_position(target_engine):
    """Additive migration (2026-10-10): `position` on a pre-existing
    uploaded_images table. Added only if absent, so safe to re-run; rows sent
    before it read NULL and keep their id order."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "uploaded_images" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("uploaded_images")]
    if "position" in columns:
        return
    with target_engine.begin() as conn:
        conn.execute(text("ALTER TABLE uploaded_images ADD COLUMN position INTEGER"))


def _migrate_generation_images(target_engine):
    """Additive migration for Screenshot → script (2026-10-08): `image_count`
    on a pre-existing generations table. Added only if absent, so safe to
    re-run; older rows read 0 (they had no screenshots)."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "generations" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("generations")]
    if "image_count" in columns:
        return
    with target_engine.begin() as conn:
        conn.execute(text("ALTER TABLE generations ADD COLUMN image_count INTEGER NOT NULL DEFAULT 0"))


def _migrate_conversation_platform(target_engine):
    """Additive migration for GTA VI builds (2026-12-25): `platform` on a
    pre-existing conversations table. Added only if absent, so safe to re-run;
    every chat from before is a GTA V (FiveM) one, and so is one the previous
    version still writes during a deploy (the column's default)."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "conversations" not in inspector.get_table_names():
        return
    if "platform" in [c["name"] for c in inspector.get_columns("conversations")]:
        return
    with target_engine.begin() as conn:
        conn.execute(text("ALTER TABLE conversations ADD COLUMN platform VARCHAR NOT NULL DEFAULT 'gta5-fivem'"))


def _migrate_pack_promos(target_engine):
    """Additive migration (2026-11-08) for Black Friday: purchases.promo and
    purchases.promo_bonus_credits (the pack bonus), subscriptions.promo and
    subscriptions.full_rollover_months_left (the rollover perk), only if absent."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    with target_engine.begin() as conn:
        if "purchases" in tables:
            columns = [c["name"] for c in inspector.get_columns("purchases")]
            if "promo" not in columns:
                conn.execute(text("ALTER TABLE purchases ADD COLUMN promo VARCHAR"))
            if "promo_bonus_credits" not in columns:
                conn.execute(text("ALTER TABLE purchases ADD COLUMN promo_bonus_credits INTEGER NOT NULL DEFAULT 0"))
        if "subscriptions" in tables:
            columns = [c["name"] for c in inspector.get_columns("subscriptions")]
            if "promo" not in columns:
                conn.execute(text("ALTER TABLE subscriptions ADD COLUMN promo VARCHAR"))
            if "full_rollover_months_left" not in columns:
                conn.execute(text("ALTER TABLE subscriptions ADD COLUMN full_rollover_months_left INTEGER NOT NULL DEFAULT 0"))


def _migrate_generation_failure(target_engine):
    """Additive migration (2026-10-28): `failure` on a pre-existing generations
    table. Added only if absent, so safe to re-run; older rows read NULL."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "generations" not in inspector.get_table_names():
        return
    if "failure" in [c["name"] for c in inspector.get_columns("generations")]:
        return
    with target_engine.begin() as conn:
        conn.execute(text("ALTER TABLE generations ADD COLUMN failure TEXT"))


_GENERATION_RUN_COLUMNS = (("stop_reason", "VARCHAR"), ("output_tokens", "INTEGER"), ("attempts", "INTEGER"),
                           ("last_stage", "VARCHAR"))


def _migrate_generation_run(target_engine):
    """Additive migration (2026-11-30): how each run went — `stop_reason`,
    `output_tokens`, `attempts` and `last_stage` — on a pre-existing
    generations table. Each added only if absent, so safe to re-run; older
    rows read NULL."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "generations" not in inspector.get_table_names():
        return
    have = {c["name"] for c in inspector.get_columns("generations")}
    with target_engine.begin() as conn:
        for name, kind in _GENERATION_RUN_COLUMNS:
            if name not in have:
                conn.execute(text(f"ALTER TABLE generations ADD COLUMN {name} {kind}"))


_GENERATION_MARGIN_COLUMNS = (
    ("flow", "VARCHAR"), ("tier", "VARCHAR"), ("input_tokens", "INTEGER"), ("est_input_tokens", "INTEGER"),
    ("est_content_tokens", "INTEGER"), ("est_output_tokens", "INTEGER"), ("est_cost_eur", "FLOAT"),
    ("actual_cost_eur", "FLOAT"), ("net_per_credit_eur", "FLOAT"), ("revenue_source", "VARCHAR"),
    ("revenue_eur", "FLOAT"), ("margin_eur", "FLOAT"), ("margin_pct", "FLOAT"),
)


def _migrate_generation_margin(target_engine):
    """Additive migration (2026-12-07): what each generation brought in and
    cost — its flow and tier, its size quote's estimate, its real cost,
    revenue and margin — on a pre-existing generations table. Each added only
    if absent, so safe to re-run; older rows read NULL (Admin shows them
    without a margin)."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "generations" not in inspector.get_table_names():
        return
    have = {c["name"] for c in inspector.get_columns("generations")}
    with target_engine.begin() as conn:
        for name, kind in _GENERATION_MARGIN_COLUMNS:
            if name not in have:
                conn.execute(text(f"ALTER TABLE generations ADD COLUMN {name} {kind}"))


def _migrate_admin_audit(target_engine):
    """Additive migration for the admin audit log (2026-10-06): `ip` and
    `user_agent` on a pre-existing admin_actions table. Each column is added
    only if absent, so this is safe to re-run; older rows keep NULL there."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "admin_actions" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("admin_actions")]
    with target_engine.begin() as conn:
        if "ip" not in columns:
            conn.execute(text("ALTER TABLE admin_actions ADD COLUMN ip VARCHAR"))
        if "user_agent" not in columns:
            conn.execute(text("ALTER TABLE admin_actions ADD COLUMN user_agent VARCHAR"))


def _migrate_credits(target_engine):
    """One-time migration to the prepaid credit system.

    Adds the `credits` column to a pre-existing users table and grandfathers
    active subscribers: everyone keeps their unused quota as credits
    (limit − used, floor 0); 'unlimited' studio plans are capped at 150
    credits (the largest pack). Runs exactly once — the column's absence is
    the migration marker.
    """
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "users" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("users")]
    if "credits" in columns:
        return

    with target_engine.begin() as conn:
        conn.execute(text(
            "ALTER TABLE users ADD COLUMN credits INTEGER NOT NULL DEFAULT 0"
        ))
        conn.execute(text(
            "UPDATE users SET credits = CASE "
            "WHEN generations_limit >= 9000000 THEN 150 "
            "ELSE MAX(generations_limit - generations_used, 0) "
            "END"
        ))


def _migrate_security(target_engine):
    """One-time additive migration for the security-hardening columns.

    Adds `email_verified` and `signup_ip` to a pre-existing users table.
    Existing users are grandfathered as verified (email_verified = 1) so the new
    verification gate never locks out accounts that predate it. Runs exactly
    once — the `email_verified` column's absence is the migration marker.
    """
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "users" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("users")]
    if "email_verified" in columns:
        return

    with target_engine.begin() as conn:
        conn.execute(text(
            "ALTER TABLE users ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT 0"
        ))
        conn.execute(text(
            "ALTER TABLE users ADD COLUMN signup_ip VARCHAR"
        ))
        # Grandfather everyone who existed before verification was introduced.
        conn.execute(text("UPDATE users SET email_verified = 1"))


def _migrate_generation_tiers(target_engine):
    """One-time additive migration for the model-tier accounting columns.

    Adds `model`, `token_usage`, and `credits_charged` to a pre-existing
    generations table. Each column is added only if absent, so this is safe to
    run repeatedly and on partially-migrated tables. Old rows keep NULL model /
    usage and credits_charged = 0 (their cost is simply unknown to the new
    admin view — they predate token logging)."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "generations" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("generations")]

    with target_engine.begin() as conn:
        if "model" not in columns:
            conn.execute(text("ALTER TABLE generations ADD COLUMN model VARCHAR"))
        if "token_usage" not in columns:
            conn.execute(text("ALTER TABLE generations ADD COLUMN token_usage TEXT"))
        if "credits_charged" not in columns:
            conn.execute(text(
                "ALTER TABLE generations ADD COLUMN credits_charged INTEGER NOT NULL DEFAULT 0"
            ))


def _migrate_trial_credits(target_engine):
    """Additive migration for the tester-trial bucket (2026-09-30).

    Adds `trial_credits`, `trial_expires_at` and `trial_granted_at` to a
    pre-existing users table. Each column is added only if absent, so this is
    safe to re-run and on partially-migrated tables. Existing users get an
    empty, never-granted trial (0 credits, NULL dates); paid `credits` are not
    touched. TIMESTAMP rather than DATETIME so the DDL is valid on Postgres too."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "users" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("users")]

    with target_engine.begin() as conn:
        if "trial_credits" not in columns:
            conn.execute(text(
                "ALTER TABLE users ADD COLUMN trial_credits INTEGER NOT NULL DEFAULT 0"
            ))
        if "trial_expires_at" not in columns:
            conn.execute(text("ALTER TABLE users ADD COLUMN trial_expires_at TIMESTAMP"))
        if "trial_granted_at" not in columns:
            conn.execute(text("ALTER TABLE users ADD COLUMN trial_granted_at TIMESTAMP"))
