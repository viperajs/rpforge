"""Compare two RPForge accounts for signs that one person owns both. Read-only.

Run from backend/ (or backend/tools/) with the production DATABASE_URL set for
this one command only — never put it in backend/.env:
    python tools/compare_users.py 27 33
"""
import os, sys, re
from difflib import SequenceMatcher

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import text
from models import engine

if len(sys.argv) != 3:
    sys.exit("usage: python tools/compare_users.py <user_id> <user_id>")
A, B = (int(x) for x in sys.argv[1:3])
print("database:", engine.url.render_as_string(hide_password=True), "\n")
c = engine.connect()
if engine.dialect.name == "postgresql":
    c = c.execution_options(postgresql_readonly=True)

def q(sql, **kw):
    try:
        return [dict(r._mapping) for r in c.execute(text(sql), kw)]
    except Exception as e:
        c.rollback()
        return [{"error": str(e).splitlines()[0]}]

def dt(v):
    from datetime import datetime
    return datetime.fromisoformat(str(v)) if v is not None else None

def one(uid):
    r = q("SELECT id, email, signup_ip, google_sub IS NOT NULL AS google, email_verified, "
          "stripe_customer_id, credits, trial_granted_at, created_at FROM users WHERE id=:u", u=uid)
    if r:
        r[0]["created_at"] = dt(r[0]["created_at"])
    return r[0] if r else None

def canon(email):
    local, _, dom = (email or "").lower().partition("@")
    local = local.split("+")[0]
    if dom in ("gmail.com", "googlemail.com"):
        local, dom = local.replace(".", ""), "gmail.com"
    return local, dom

ua, ub = one(A), one(B)
if not ua or not ub:
    sys.exit(f"missing user: {A if not ua else B}")
signals = []

print("== Accounts")
for u in (ua, ub):
    print({k: (str(v) if v is not None else None) for k, v in u.items()})

la, da = canon(ua["email"]); lb, db_ = canon(ub["email"])
sim = SequenceMatcher(None, la, lb).ratio()
print(f"\n== Email: local parts {repr(la)} vs {repr(lb)}, similarity {sim:.2f}")
if (la, da) == (lb, db_):
    signals.append("STRONG: same mailbox (gmail dots / +alias)")
elif sim >= 0.7:
    signals.append(f"medium: similar email names ({sim:.2f})")

print("\n== Signup IP")
for u in (ua, ub):
    others = q("SELECT id, email, created_at FROM users WHERE signup_ip=:ip AND id<>:u "
               "AND signup_ip IS NOT NULL AND signup_ip<>'unknown'", ip=u["signup_ip"], u=u["id"])
    print(f"user {u['id']} ip={u['signup_ip']} shared with: {[(o['id'], o['email']) for o in others]}")
if ua["signup_ip"] and ua["signup_ip"] == ub["signup_ip"] and ua["signup_ip"] != "unknown":
    n = len(q("SELECT id FROM users WHERE signup_ip=:ip", ip=ua["signup_ip"]))
    signals.append(f"{'STRONG' if n <= 3 else 'weak (IP shared by %d accounts — proxy?)' % n}: same signup IP")
elif ua["signup_ip"] and ub["signup_ip"] and ua["signup_ip"].rsplit(".", 1)[0] == ub["signup_ip"].rsplit(".", 1)[0]:
    signals.append("medium: signup IPs in the same /24")

print("\n== Signup bonus / launch bonus / trial")
for uid in (A, B):
    print(uid, q("SELECT reason, delta, created_at FROM credit_ledger WHERE user_id=:u", u=uid),
          q("SELECT slot, created_at FROM launch_bonuses WHERE user_id=:u", u=uid))

print("\n== Failed logins (kept 2 days) — IPs per account email")
for u in (ua, ub):
    print(u["id"], q("SELECT ip, created_at FROM auth_failures WHERE kind='login' AND subject=:s",
                     s=(u["email"] or "").strip().lower()))

print("\n== Purchases / Stripe customers")
cust = {}
for uid in (A, B):
    rows = q("SELECT pack, amount, currency, stripe_customer_id, purchased_at FROM purchases "
             "WHERE user_id=:u AND purchased_at IS NOT NULL ORDER BY purchased_at", u=uid)
    cust[uid] = {r.get("stripe_customer_id") for r in rows} - {None}
    print(uid, rows)
if cust[A] & cust[B]:
    signals.append("STRONG: same Stripe customer")

print("\n== Paired FiveM servers")
srv = {}
for uid in (A, B):
    rows = q("SELECT server_id, name, created_at FROM deploy_servers WHERE user_id=:u", u=uid)
    dep = q("SELECT DISTINCT server_id FROM deployments WHERE user_id=:u", u=uid)
    srv[uid] = {r.get("server_id") for r in rows + dep} - {None}
    print(uid, rows, "deployed to:", sorted(srv[uid]))
if srv[A] & srv[B]:
    signals.append("STRONG: same FiveM server (companion server_id)")

print("\n== Activity timeline")
act = {}
for uid in (A, B):
    g = q("SELECT created_at, type, credits_charged, output IS NULL AS failed FROM generations "
          "WHERE user_id=:u ORDER BY created_at", u=uid)
    act[uid] = [dt(r["created_at"]) for r in g if "created_at" in r]
    print(f"{uid}: {len(g)} generations, first {act[uid][0] if act[uid] else '-'}, "
          f"last {act[uid][-1] if act[uid] else '-'}, credits charged {sum(r.get('credits_charged') or 0 for r in g)}")
first, second = sorted((ua, ub), key=lambda u: u["created_at"])
before = [t for t in act[first["id"]] if t <= second["created_at"]]
after = [t for t in act[first["id"]] if t > second["created_at"]]
print(f"user {first['id']} signed up first; {len(before)} generations before user {second['id']} "
      f"signed up, {len(after)} after")
if before:
    gap = second["created_at"] - before[-1]
    print(f"user {second['id']} signed up {gap} after user {first['id']}'s last generation before it")
    if not after and gap.total_seconds() < 3 * 86400:
        signals.append(f"medium: user {first['id']} stopped and user {second['id']} signed up {gap} later")
close = sum(1 for t in act[A] if any(abs((t - s).total_seconds()) < 600 for s in act[B]))
print(f"generations within 10 min of the other account's: {close}")

print("\n== Chat titles (newest 10)")
words = {}
for uid in (A, B):
    t = [r.get("title") for r in q("SELECT title FROM conversations WHERE user_id=:u "
                                     "ORDER BY created_at DESC LIMIT 10", u=uid)]
    words[uid] = {w for x in t if x for w in re.findall(r"[a-zа-я0-9_]{4,}", x.lower())}
    print(uid, t)
print("shared title words:", sorted(words[A] & words[B]))

print("\n== Leads, feedback")
for u in (ua, ub):
    print(u["id"], q("SELECT status, source_page, created_at, signed_up_at, paid_at FROM leads "
                     "WHERE user_id=:u OR lower(email)=lower(:e)", u=u["id"], e=u["email"]),
          q("SELECT rating, ran_on_server, comment FROM generation_feedback WHERE user_id=:u", u=u["id"]))

print("\n== Signals")
print("\n".join(signals) or "none of the checked signals link these accounts")
EOFcat > tools/compare_users.py <<'EOF'
"""Compare two RPForge accounts for signs that one person owns both. Read-only.

Run from backend/ (or backend/tools/) with the production DATABASE_URL set for
this one command only — never put it in backend/.env:
    python tools/compare_users.py 27 33
"""
import os, sys, re
from difflib import SequenceMatcher

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import text
from models import engine

if len(sys.argv) != 3:
    sys.exit("usage: python tools/compare_users.py <user_id> <user_id>")
A, B = (int(x) for x in sys.argv[1:3])
print("database:", engine.url.render_as_string(hide_password=True), "\n")
c = engine.connect()
if engine.dialect.name == "postgresql":
    c = c.execution_options(postgresql_readonly=True)

def q(sql, **kw):
    try:
        return [dict(r._mapping) for r in c.execute(text(sql), kw)]
    except Exception as e:
        c.rollback()
        return [{"error": str(e).splitlines()[0]}]

def dt(v):
    from datetime import datetime
    return datetime.fromisoformat(str(v)) if v is not None else None

def one(uid):
    r = q("SELECT id, email, signup_ip, google_sub IS NOT NULL AS google, email_verified, "
          "stripe_customer_id, credits, trial_granted_at, created_at FROM users WHERE id=:u", u=uid)
    if r:
        r[0]["created_at"] = dt(r[0]["created_at"])
    return r[0] if r else None

def canon(email):
    local, _, dom = (email or "").lower().partition("@")
    local = local.split("+")[0]
    if dom in ("gmail.com", "googlemail.com"):
        local, dom = local.replace(".", ""), "gmail.com"
    return local, dom

ua, ub = one(A), one(B)
if not ua or not ub:
    sys.exit(f"missing user: {A if not ua else B}")
signals = []

print("== Accounts")
for u in (ua, ub):
    print({k: (str(v) if v is not None else None) for k, v in u.items()})

la, da = canon(ua["email"]); lb, db_ = canon(ub["email"])
sim = SequenceMatcher(None, la, lb).ratio()
print(f"\n== Email: local parts {repr(la)} vs {repr(lb)}, similarity {sim:.2f}")
if (la, da) == (lb, db_):
    signals.append("STRONG: same mailbox (gmail dots / +alias)")
elif sim >= 0.7:
    signals.append(f"medium: similar email names ({sim:.2f})")

print("\n== Signup IP")
for u in (ua, ub):
    others = q("SELECT id, email, created_at FROM users WHERE signup_ip=:ip AND id<>:u "
               "AND signup_ip IS NOT NULL AND signup_ip<>'unknown'", ip=u["signup_ip"], u=u["id"])
    print(f"user {u['id']} ip={u['signup_ip']} shared with: {[(o['id'], o['email']) for o in others]}")
if ua["signup_ip"] and ua["signup_ip"] == ub["signup_ip"] and ua["signup_ip"] != "unknown":
    n = len(q("SELECT id FROM users WHERE signup_ip=:ip", ip=ua["signup_ip"]))
    signals.append(f"{'STRONG' if n <= 3 else 'weak (IP shared by %d accounts — proxy?)' % n}: same signup IP")
elif ua["signup_ip"] and ub["signup_ip"] and ua["signup_ip"].rsplit(".", 1)[0] == ub["signup_ip"].rsplit(".", 1)[0]:
    signals.append("medium: signup IPs in the same /24")

print("\n== Signup bonus / launch bonus / trial")
for uid in (A, B):
    print(uid, q("SELECT reason, delta, created_at FROM credit_ledger WHERE user_id=:u", u=uid),
          q("SELECT slot, created_at FROM launch_bonuses WHERE user_id=:u", u=uid))

print("\n== Failed logins (kept 2 days) — IPs per account email")
for u in (ua, ub):
    print(u["id"], q("SELECT ip, created_at FROM auth_failures WHERE kind='login' AND subject=:s",
                     s=(u["email"] or "").strip().lower()))

print("\n== Purchases / Stripe customers")
cust = {}
for uid in (A, B):
    rows = q("SELECT pack, amount, currency, stripe_customer_id, purchased_at FROM purchases "
             "WHERE user_id=:u AND purchased_at IS NOT NULL ORDER BY purchased_at", u=uid)
    cust[uid] = {r.get("stripe_customer_id") for r in rows} - {None}
    print(uid, rows)
if cust[A] & cust[B]:
    signals.append("STRONG: same Stripe customer")

print("\n== Paired FiveM servers")
srv = {}
for uid in (A, B):
    rows = q("SELECT server_id, name, created_at FROM deploy_servers WHERE user_id=:u", u=uid)
    dep = q("SELECT DISTINCT server_id FROM deployments WHERE user_id=:u", u=uid)
    srv[uid] = {r.get("server_id") for r in rows + dep} - {None}
    print(uid, rows, "deployed to:", sorted(srv[uid]))
if srv[A] & srv[B]:
    signals.append("STRONG: same FiveM server (companion server_id)")

print("\n== Activity timeline")
act = {}
for uid in (A, B):
    g = q("SELECT created_at, type, credits_charged, output IS NULL AS failed FROM generations "
          "WHERE user_id=:u ORDER BY created_at", u=uid)
    act[uid] = [dt(r["created_at"]) for r in g if "created_at" in r]
    print(f"{uid}: {len(g)} generations, first {act[uid][0] if act[uid] else '-'}, "
          f"last {act[uid][-1] if act[uid] else '-'}, credits charged {sum(r.get('credits_charged') or 0 for r in g)}")
first, second = sorted((ua, ub), key=lambda u: u["created_at"])
before = [t for t in act[first["id"]] if t <= second["created_at"]]
after = [t for t in act[first["id"]] if t > second["created_at"]]
print(f"user {first['id']} signed up first; {len(before)} generations before user {second['id']} "
      f"signed up, {len(after)} after")
if before:
    gap = second["created_at"] - before[-1]
    print(f"user {second['id']} signed up {gap} after user {first['id']}'s last generation before it")
    if not after and gap.total_seconds() < 3 * 86400:
        signals.append(f"medium: user {first['id']} stopped and user {second['id']} signed up {gap} later")
close = sum(1 for t in act[A] if any(abs((t - s).total_seconds()) < 600 for s in act[B]))
print(f"generations within 10 min of the other account's: {close}")

print("\n== Chat titles (newest 10)")
words = {}
for uid in (A, B):
    t = [r.get("title") for r in q("SELECT title FROM conversations WHERE user_id=:u "
                                     "ORDER BY created_at DESC LIMIT 10", u=uid)]
    words[uid] = {w for x in t if x for w in re.findall(r"[a-zа-я0-9_]{4,}", x.lower())}
    print(uid, t)
print("shared title words:", sorted(words[A] & words[B]))

print("\n== Leads, feedback")
for u in (ua, ub):
    print(u["id"], q("SELECT status, source_page, created_at, signed_up_at, paid_at FROM leads "
                     "WHERE user_id=:u OR lower(email)=lower(:e)", u=u["id"], e=u["email"]),
          q("SELECT rating, ran_on_server, comment FROM generation_feedback WHERE user_id=:u", u=u["id"]))

print("\n== Signals")
print("\n".join(signals) or "none of the checked signals link these accounts")
