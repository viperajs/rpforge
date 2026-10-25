"""Print who is due which automatic account email right now, and each email,
without sending anything or writing to the database (lifecycle_emails.py).

EMAIL_DRY_RUN counts a send as done, so it can't be used to look at production
first. Run this where the app's environment is (the Render shell) before
setting LIFECYCLE_EMAILS_ENABLED=1:

    cd backend && python3 tools/preview_lifecycle_emails.py [--at 2026-11-01T09:00] [--limit 50]

Links are shown by their path only: no unsubscribe or survey token is printed.
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import lifecycle_emails  # noqa: E402
from models import User  # noqa: E402


def preview(db, now: datetime, facts, limit: int = lifecycle_emails.BATCH_LIMIT) -> "list[str]":
    """Each due email as text, in the order a pass would send them. Reads only."""
    links = {"unsubscribe": f"{facts.site}/email-updates?stop=…", "one_click": "…",
             "survey": f"{facts.site}/feedback?t=…"}
    out = []
    for d in lifecycle_emails.due(db, now, limit=limit):
        user = db.query(User).filter(User.id == d.user_id).one()
        subject, text = lifecycle_emails.compose(d.kind, facts, lifecycle_emails.account(db, user, now), links)
        out.append(f"=== user {d.user_id} <{user.email}> · {d.kind} · key {d.key}\nSubject: {subject}\n\n{text}")
    return out


def report(db, now: datetime, facts, limit: int = lifecycle_emails.BATCH_LIMIT) -> str:
    """What the tool prints: the first `limit` due emails and how many are due in
    all (a pass sends at most BATCH_LIMIT; the rest wait for later passes). Reads only."""
    emails = preview(db, now, facts, limit)
    if not emails:
        return f"Nobody is due an email at {now.isoformat()}. Nothing was sent or written."
    total = len(lifecycle_emails.due(db, now, limit=10 ** 9))
    count = f"{total} email{'' if total == 1 else 's'} due in all"
    shown = f", showing the first {len(emails)}" if total > len(emails) else ""
    return "\n\n".join(emails) + f"\n\n{count}{shown}. Nothing was sent or written."


def main() -> None:
    parser = argparse.ArgumentParser(description="Preview the automatic account emails; sends nothing.")
    parser.add_argument("--at", help="as of this UTC time (ISO 8601), default now")
    parser.add_argument("--limit", type=int, default=lifecycle_emails.BATCH_LIMIT)
    args = parser.parse_args()
    import main as app                    # the server's own config (JWT_SECRET, prices, site URL)
    from models import SessionLocal
    now = datetime.fromisoformat(args.at) if args.at else datetime.utcnow()
    db = SessionLocal()
    try:
        print(report(db, now, app._lead_facts(), args.limit))
    finally:
        db.rollback()
        db.close()


if __name__ == "__main__":
    main()
