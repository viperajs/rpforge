"""Set a new password for an account from the server's shell — for an admin
who is locked out and cannot use "Forgot password".

Run it where the backend runs (Render → the backend service → Shell):

    python3 reset_admin_password.py --email you@example.com

It asks for the new password twice. The password is never an argument: an
argument stays in the shell's history and shows in the process list.

Whoever had the old password is signed out everywhere, as after a reset from
the site: the account's token version goes up (every login token issued
before stops working), its admin sessions are deleted, and its failed
sign-ins are forgotten, so a lockout does not outlive the reset. The password
must pass the site's own rule (auth.password_problem). Writes
`password_reset_cli` to the admin audit log. Two-factor stays as it is — a
lost authenticator is tools/admin_2fa_reset.py.

Until 2026-11-18 this only replaced the hash: old login tokens kept working
for their seven days, six characters were enough, and `--password` took the
password on the command line.
"""
import argparse
import getpass
import sys

import lockout
from auth import hash_password, password_message, password_problem
from models import AdminAction, AdminSession, SessionLocal, User, create_tables
from security import canonical_email, normalize_email


def reset_password(db, email: str, password: str) -> "tuple[bool, str]":
    """Give `email`'s account `password` and sign its old sessions out.
    (done, what to tell the operator). Commits."""
    user = db.query(User).filter(User.email == normalize_email(email)).first()
    if user is None:
        return False, f"No account with the email {email}."
    problem = password_problem(password)
    if problem:
        return False, password_message(problem)
    user.password_hash = hash_password(password)
    user.token_version = (user.token_version or 0) + 1
    sessions = db.query(AdminSession).filter(AdminSession.user_id == user.id).delete(synchronize_session=False)
    lockout.clear_login_failures(db, canonical_email(user.email))
    lockout.clear_login_failures(db, normalize_email(user.email))
    lockout.clear_failures(db, "admin_password", str(user.id))
    db.add(AdminAction(actor_id=user.id, target_user_id=user.id, action="password_reset_cli",
                       reason="reset_admin_password.py", ip="server-shell"))
    said = (f"Password updated for {user.email} (admin={bool(user.is_admin)}). Every earlier sign-in is ended"
            f"; {sessions} admin session(s) closed.")
    db.commit()
    return True, said


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--email", required=True, help="the account's email")
    args = parser.parse_args()

    password = getpass.getpass(f"New password for {args.email}: ")
    if password != getpass.getpass("The same password again: "):
        print("The two passwords are not the same. Nothing was changed.", file=sys.stderr)
        return 1

    create_tables()
    db = SessionLocal()
    try:
        done, said = reset_password(db, args.email, password)
    finally:
        db.close()
    print(said, file=sys.stdout if done else sys.stderr)
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
