"""
Reset the admin password.

Usage:
  python3 reset_admin_password.py                         # prompts for new password
  python3 reset_admin_password.py --email a@b.com         # pick which user
  python3 reset_admin_password.py --password newpass123   # non-interactive
"""

import argparse
import getpass
import sys

from auth import hash_password
from models import SessionLocal, User

parser = argparse.ArgumentParser()
parser.add_argument("--email",    default="admin@rpforge.com")
parser.add_argument("--password", default=None,
                    help="New password (prompted if not given)")
args = parser.parse_args()

db = SessionLocal()
user = db.query(User).filter(User.email == args.email).first()
if user is None:
    print(f"ERROR: no user with email {args.email}")
    sys.exit(1)

pw = args.password or getpass.getpass(f"New password for {user.email}: ")
if len(pw) < 6:
    print("Password must be at least 6 characters.")
    sys.exit(1)

user.password_hash = hash_password(pw)
db.commit()
print(f"Password updated for {user.email} (admin={bool(user.is_admin)}, plan={user.plan}).")
