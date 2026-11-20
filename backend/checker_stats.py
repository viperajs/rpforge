"""Aggregate counters for the free Script Checker — the only thing it writes.

`checks` (every check run), `checks:paste` / `checks:zip` / `checks:api` (the
public API, checker_api), `api:<client>` (an API check by client: mcp,
vscode, web or other), `rule:<id>` (the checks in which a rule fired, once
per check) and `cta:<target>` (clicks on the "Fix or convert it" links, and
`cta:editor` on "Run this check from your editor"). No code, no file name, no IP, no timestamp
per check — a counter is all the admin panel needs and all the Privacy
Policy has to explain.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import CheckerStat

_MODES = ("paste", "zip", "api")
_API_CLIENTS = ("mcp", "vscode", "web", "other")
_CTA_TARGETS = ("fix", "convert", "generate", "editor")


def _insert(db: Session, key: str, n: int) -> None:
    """A new counter row, in a savepoint so a racing insert's IntegrityError
    leaves the session usable."""
    with db.begin_nested():
        db.add(CheckerStat(key=key, count=n))
        db.flush()


def bump(db: Session, keys: "dict[str, int]") -> None:
    """Add `n` to each counter, creating it when it is new. Two processes that
    both create the same key: the loser's INSERT fails and it UPDATEs instead,
    so no bump is lost. Commits."""
    for key, n in keys.items():
        updated = db.execute(
            text("UPDATE checker_stats SET count = count + :n WHERE key = :key"), {"n": n, "key": key}
        ).rowcount
        if updated:
            continue
        try:
            _insert(db, key, n)
        except IntegrityError:
            db.execute(text("UPDATE checker_stats SET count = count + :n WHERE key = :key"), {"n": n, "key": key})
    db.commit()


def snapshot(db: Session) -> "dict[str, int]":
    return {row.key: row.count for row in db.query(CheckerStat).all()}


def admin_view(db: Session, rules: "dict[str, dict]") -> dict:
    """What Admin → Checker shows: checks by mode, the API's checks by
    client, every rule (zero included) with how many checks it fired in, and
    the CTA clicks."""
    counts = snapshot(db)
    return {
        "checks": counts.get("checks", 0),
        "by_mode": {mode: counts.get(f"checks:{mode}", 0) for mode in _MODES},
        "by_client": {client: counts.get(f"api:{client}", 0) for client in _API_CLIENTS},
        "rules": [{"id": rid, "title": rule["title"], "severity": rule["severity"],
                   "count": counts.get(f"rule:{rid}", 0)} for rid, rule in rules.items()],
        "cta": {target: counts.get(f"cta:{target}", 0) for target in _CTA_TARGETS},
    }
