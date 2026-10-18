"""The money races on a real PostgreSQL (production runs Postgres; the
automated suite runs SQLite, which serialises writers on one lock and so can't
show a READ COMMITTED race). Not part of the test_*.py loop.

    PG_URI=postgresql://user:pass@host/db .venv/bin/python tests/manual_postgres_races.py
    # or, with no server around: pip install --target /tmp/pg pgserver, then
    PYTHONPATH=/tmp/pg .venv/bin/python tests/manual_postgres_races.py

It creates and drops its own tables in a scratch schema-less database — never
point it at a database with data in it.

Checks: the schema and _migrate_subscriptions (also on an old schema, with the
bonus slots numbered); the new-buyer bonus's last slot raced by eight
webhooks; one subscription invoice delivered by six workers at once; twelve
holds racing over a split bucket; holds racing a renewal grant.
"""
import asyncio
import json
import os
import sys
import threading
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("JWT_SECRET", "pg-race-check-" + "x" * 40)

from sqlalchemy import create_engine, inspect, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

import main  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from models import Base, LaunchBonus, Purchase, Subscription, User, _migrate_subscriptions  # noqa: E402
from subscriptions import SubHold  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  — ' + str(detail)) if detail else ''}", flush=True)


def uri() -> str:
    if os.getenv("PG_URI"):
        return os.environ["PG_URI"]
    import pgserver  # noqa: WPS433 — optional, scratch install
    srv = pgserver.get_server(os.getenv("PGDATA_DIR", "/tmp/rpforge-pg-race"), cleanup_mode="stop")
    return srv.get_uri()


def fresh_engine(u: str):
    engine = create_engine(u.replace("postgresql://", "postgresql+psycopg2://", 1), pool_size=20, max_overflow=20)
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    return engine


def run_threads(n, fn):
    barrier = threading.Barrier(n)
    out, errors = [], []

    def wrap(i):
        try:
            barrier.wait()
            out.append(fn(i))
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=wrap, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out, errors


def make_user(Session, email, **kw):
    s = Session()
    u = User(email=email, password_hash="x", credits=kw.pop("credits", 0), generations_used=0, **kw)
    s.add(u)
    s.commit()
    uid = u.id
    s.close()
    return uid


def checkout_event(uid, event_id):
    return {"id": event_id, "type": "checkout.session.completed", "created": int(datetime.utcnow().timestamp()),
            "data": {"object": {"id": "cs_" + event_id, "payment_status": "paid", "mode": "payment",
                                "amount_total": 499, "currency": "eur", "customer": None,
                                "metadata": {"user_id": str(uid), "pack": "starter", "credits": "10"}}}}


def main_checks(u):
    print("schema")
    engine = fresh_engine(u)
    Base.metadata.create_all(engine)
    _migrate_subscriptions(engine)
    _migrate_subscriptions(engine)
    cols = {c["name"] for c in inspect(engine).get_columns("users")}
    check("create_all + migration (twice) on Postgres", {"sub_credits", "sub_expires_at"} <= cols)

    print("old schema")
    old = fresh_engine(u)
    with old.begin() as c:
        c.execute(text("CREATE TABLE users (id SERIAL PRIMARY KEY, email VARCHAR, credits INTEGER NOT NULL DEFAULT 0)"))
        c.execute(text("CREATE TABLE purchases (id VARCHAR PRIMARY KEY, user_id INTEGER)"))
        c.execute(text("CREATE TABLE launch_bonuses (id SERIAL PRIMARY KEY, user_id INTEGER UNIQUE, credits INTEGER)"))
        c.execute(text("INSERT INTO launch_bonuses (id, user_id, credits) VALUES (3, 10, 3), (8, 11, 3)"))
    _migrate_subscriptions(old)
    with old.begin() as c:
        slots = c.execute(text("SELECT id, slot FROM launch_bonuses ORDER BY id")).all()
    check("old launch_bonuses get slots 1..n in id order", [tuple(r) for r in slots] == [(3, 1), (8, 2)], slots)
    old.dispose()

    engine = fresh_engine(u)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    print("bonus: the last slot, eight webhooks at once")
    main.LAUNCH_BONUS_LIMIT, main.LAUNCH_BONUS_CREDITS = 10, 3
    s = Session()
    for i in range(9):
        s.add(LaunchBonus(user_id=100000 + i, credits=3, slot=i + 1))
    s.commit()
    s.close()
    buyers = [make_user(Session, f"b{i}@pg.io") for i in range(8)]

    def buy(i):
        s2 = Session()
        try:
            return main._apply_credit_purchase(s2, checkout_event(buyers[i], f"evt_pg_{i}"))
        finally:
            s2.close()

    out, errors = run_threads(8, buy)
    s = Session()
    credits = sorted(c for (c,) in s.query(User.credits).filter(User.id.in_(buyers)).all())
    slots = sorted(b.slot for b in s.query(LaunchBonus).all())
    s.close()
    check("every purchase granted", out.count(True) == 8 and not errors, f"{out} {errors}")
    check("exactly one bonus: customer 11 never gets one", credits == [10] * 7 + [13], credits)
    check("slots 1..10, each once", slots == list(range(1, 11)), slots)

    print("one invoice, six deliveries at once")
    uid = make_user(Session, "sub@pg.io")
    s = Session()
    s.add(Subscription(id="ref_pg", user_id=uid, status="pending", credits_per_month=100, amount_cents=3200,
                       currency="eur", allowed_plans=json.dumps([[100, 3200]])))
    s.commit()
    s.close()
    start = datetime.utcnow().replace(microsecond=0)
    end = start + timedelta(days=30)
    ts = lambda d: int((d - datetime(1970, 1, 1)).total_seconds())  # noqa: E731
    inv = {"id": "evt_inv_pg", "type": "invoice.paid", "created": ts(start), "data": {"object": {
        "id": "in_pg", "status": "paid", "billing_reason": "subscription_create", "customer": "cus_pg",
        "currency": "eur", "subtotal": 3200, "amount_paid": 3200,
        "parent": {"subscription_details": {"subscription": "sub_pg",
                                            "metadata": {"user_id": str(uid), "sub_ref": "ref_pg", "credits": "100"}}},
        "lines": {"data": [{"period": {"start": ts(start), "end": ts(end)}}]}}}}

    def deliver(i):
        s2 = Session()
        try:
            evt = json.loads(json.dumps(inv))
            if i % 2:
                evt["id"] = f"evt_inv_pg_other_{i}"   # the same invoice in another event
            return asyncio.run(main._apply_stripe_event(s2, evt))
        finally:
            s2.close()

    out, errors = run_threads(6, deliver)
    s = Session()
    u_row = s.query(User).filter(User.id == uid).one()
    n_purchases = s.query(Purchase).filter(Purchase.stripe_invoice_id == "in_pg").count()
    s.close()
    check("granted once", out.count(True) == 1 and n_purchases == 1 and u_row.sub_credits == 100,
          f"results={out} errors={[type(e).__name__ for e in errors]} purchases={n_purchases} sub={u_row.sub_credits}")

    print("twelve holds over a split bucket")
    uid = make_user(Session, "hold@pg.io", credits=3)
    s = Session()
    s.query(User).filter(User.id == uid).update({User.sub_credits: 4, User.sub_carry_credits: 1,
                                                 User.sub_plan_credits: 4,
                                                 User.sub_expires_at: datetime.utcnow() + timedelta(days=5)})
    s.commit()
    s.close()

    def hold(i):
        s2 = Session()
        try:
            user = s2.query(User).filter(User.id == uid).one()
            return main._reserve_credits(s2, user, 1)
        except HTTPException as e:
            return e.status_code
        finally:
            s2.close()

    out, errors = run_threads(12, hold)
    s = Session()
    row = s.query(User).filter(User.id == uid).one()
    s.close()
    held = [r for r in out if r is False or isinstance(r, SubHold)]
    check("8 holds, 4 refused, nothing negative",
          len(held) == 8 and out.count(402) == 4 and (row.sub_carry_credits, row.sub_credits, row.credits) == (0, 0, 0),
          f"{out} {errors} → {(row.sub_carry_credits, row.sub_credits, row.credits)}")

    print("holds racing a renewal grant")
    uid = make_user(Session, "renew@pg.io", credits=0)
    prev_end = datetime.utcnow().replace(microsecond=0) + timedelta(minutes=5)
    s = Session()
    s.query(User).filter(User.id == uid).update({User.sub_credits: 40, User.sub_carry_credits: 0,
                                                 User.sub_plan_credits: 100, User.sub_expires_at: prev_end})
    s.commit()
    s.close()

    def work(i):
        s2 = Session()
        try:
            if i == 0:
                main._grant_subscription_credits(s2, uid, 100, prev_end, prev_end + timedelta(days=30))
                s2.commit()
                return "granted"
            user = s2.query(User).filter(User.id == uid).one()
            return main._reserve_credits(s2, user, 1)
        except HTTPException as e:
            return e.status_code
        finally:
            s2.close()

    out, errors = run_threads(9, work)
    s = Session()
    row = s.query(User).filter(User.id == uid).one()
    s.close()
    spent = sum(r.total for r in out if isinstance(r, SubHold))
    # Whatever the interleaving: 40 left + 100 granted − 8 spent = 132, the
    # carry never above half the 100 plan (a hold planned just before the grant
    # may land on this month's credits instead of the carried ones).
    check("a renewal and eight holds: every credit accounted for, carry ≤ half the plan",
          not errors and spent == 8 and row.sub_carry_credits + row.sub_credits == 132
          and 0 <= row.sub_carry_credits <= 50 and row.sub_credits <= 100,
          f"carry={row.sub_carry_credits} this_month={row.sub_credits} spent={spent} {errors}")
    engine.dispose()


if __name__ == "__main__":
    target = uri()
    print("Postgres:", target.split("@")[-1])
    main_checks(target)
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)
