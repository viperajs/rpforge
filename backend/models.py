from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./rpforge.db")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    # Legacy subscription columns — kept so old rows/history stay intact, no
    # longer consulted anywhere. `credits` is the single source of truth.
    plan = Column(String, default="free")
    generations_used = Column(Integer, default=0)  # lifetime counter (stats only)
    generations_limit = Column(Integer, default=3)
    credits = Column(Integer, default=0, nullable=False)
    stripe_customer_id = Column(String, nullable=True)
    is_admin = Column(Boolean, default=False)
    # Credits are granted at signup but only usable after the email is verified
    # — blocks disposable-email credit farming. Existing users are grandfathered
    # to verified in _migrate_security.
    email_verified = Column(Boolean, default=False, nullable=False)
    signup_ip = Column(String, nullable=True)  # for per-IP signup abuse review
    created_at = Column(DateTime, default=datetime.utcnow)


class StripeEvent(Base):
    """Processed Stripe webhook event ids — makes credit grants idempotent
    when Stripe retries webhook delivery."""
    __tablename__ = "stripe_events"

    id = Column(String, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AdminAction(Base):
    """Audit trail for privileged admin mutations (credit grants, admin-toggle,
    user deletion). Append-only — one row per action, never updated."""
    __tablename__ = "admin_actions"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, nullable=False, index=True)       # admin who acted
    target_user_id = Column(Integer, nullable=True, index=True)  # user acted upon
    action = Column(String, nullable=False)                      # add_credits | toggle_admin | delete_user
    amount = Column(Integer, nullable=True)                      # e.g. credit delta
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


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
    created_at = Column(DateTime, default=datetime.utcnow)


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
