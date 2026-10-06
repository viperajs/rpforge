"""Test helper: let a test's stand-in admin through the 2FA session gate.

Every /admin route needs a live two-factor admin session that belongs to the
signed-in admin (main._require_admin), and money/access actions need a fresh
code on top (main._require_admin_reauth). Suites that stand in a user through
dependency_overrides[get_current_user] call trust_admin_session(main) so that
user also has a live, just-re-authenticated session. Non-admins are still
refused by the is_admin check. The 2FA rules themselves are tested in
test_admin_2fa.py.
"""
from types import SimpleNamespace

from fastapi import Depends


def trust_admin_session(main_mod) -> None:
    def _session(user=Depends(main_mod.get_current_user)):
        now = main_mod.admin_security.utcnow()
        return SimpleNamespace(id=None, user_id=user.id, created_at=now, last_seen_at=now, reauth_at=now)
    main_mod.app.dependency_overrides[main_mod.admin_session] = _session
