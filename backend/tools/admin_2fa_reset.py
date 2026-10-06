"""Emergency reset of an admin's two-factor authentication — a lost phone, or
a secret the server can no longer read (JWT_SECRET / ADMIN_MFA_KEY changed).

Run it where the backend runs (Render → the backend service → Shell):

    python3 tools/admin_2fa_reset.py --email you@example.com

It deletes that account's authenticator and every admin session it has, and
writes `2fa_reset_cli` to the admin audit log. The next visit to /admin sets
2FA up again: account password, then a code from the new phone. Needs shell
access to the server on purpose — nothing reachable over HTTP can do this
without a valid code.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from models import AdminAction, AdminMfa, AdminSession, SessionLocal, User, create_tables  # noqa: E402
from security import normalize_email  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--email", required=True, help="the admin account's email")
    args = parser.parse_args()

    create_tables()  # a fresh database still gets the 2FA tables
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == normalize_email(args.email)).first()
        if user is None:
            print(f"No account with the email {args.email}.", file=sys.stderr)
            return 1
        email, is_admin = user.email, bool(user.is_admin)
        had = db.query(AdminMfa).filter(AdminMfa.user_id == user.id).delete(synchronize_session=False)
        sessions = db.query(AdminSession).filter(AdminSession.user_id == user.id).delete(synchronize_session=False)
        db.add(AdminAction(actor_id=user.id, target_user_id=user.id, action="2fa_reset_cli",
                           reason="tools/admin_2fa_reset.py", ip="server-shell"))
        db.commit()
    finally:
        db.close()
    state = "removed" if had else "was not set up"
    print(f"Two-factor for {email}: {state}; {sessions} admin session(s) ended.")
    if not is_admin:
        print("Note: this account is not an admin.")
    print("Open /admin and set it up again with the new phone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
