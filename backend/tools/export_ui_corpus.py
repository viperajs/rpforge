"""Export the owner's own generations that have a NUI page. READ-ONLY.

Design mode (2026-11-23) is checked against real generated UIs. The repo has
eight; the owner's own builds on the live site cover the kinds it lacks
(inventory, bank/ATM, garage, job and boss menus, crafting, phone,
notifications, progress bar, radial menu, character creator, scoreboard).
This writes those builds' code files — each as Design mode shows it now, its
latest version — to a folder OUTSIDE the repo, one sub-folder per
generation, with an INDEX.md. Nothing is written to the database.

Only the generations of the account given with --email, and only when that
account is an admin: never another user's code. The folder must not be inside
the repository (the files are never committed).

Run from backend/ with the production DATABASE_URL for this one command only —
never put it in backend/.env:
    DATABASE_URL='<External Database URL>' .venv/bin/python tools/export_ui_corpus.py \\
        --email <your admin email> --out ~/Desktop/rpforge-ui-corpus
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from sqlalchemy import text  # noqa: E402

import nui_preview  # noqa: E402

REPO = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
_KINDS = (("inventory", r"inventory|stash|hotbar"), ("bank / ATM", r"\bbank|atm\b|banking"),
          ("garage", r"garage|impound"), ("boss / job menu", r"boss|job ?menu|duty|society"),
          ("crafting", r"craft"), ("phone", r"phone|tablet|app\b"), ("notifications", r"notif|toast"),
          ("progress bar", r"progress"), ("radial menu", r"radial|wheel"),
          ("character", r"character|multichar|appearance|creator"), ("scoreboard", r"scoreboard"),
          ("HUD", r"\bhud\b|speedometer|status"), ("shop", r"shop|store"), ("MDT", r"\bmdt\b|dispatch"),
          ("minigame", r"minigame|hack|lockpick"))


def kind_of(title: str, files: "list[dict]") -> str:
    hay = (title or "").lower() + " " + " ".join(f["name"].lower() for f in files)
    found = [label for label, pattern in _KINDS if re.search(pattern, hay)]
    return ", ".join(found[:3]) or "other"


def as_dict(raw):
    try:
        value = json.loads(raw) if raw else None
    except ValueError:
        return None
    return value if isinstance(value, (dict, list)) else None


def safe_path(name: str) -> "str | None":
    parts = [p for p in (name or "").replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." or ":" in p for p in parts):
        return None
    return os.path.join(*parts)


def inside_a_repository(path: str) -> bool:
    """Whether `path` (made or not yet) is in this repository or any other
    git checkout or worktree: an ancestor holds a .git."""
    if path == REPO or path.startswith(REPO + os.sep):
        return True
    current = path
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return True
        parent = os.path.dirname(current)
        if parent == current:
            return False
        current = parent


def slug(text_: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text_ or "").lower()).strip("-")[:40] or "resource"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--email", required=True, help="your own admin account's email")
    ap.add_argument("--out", default=os.path.expanduser("~/Desktop/rpforge-ui-corpus"),
                    help="a folder outside the repo (default ~/Desktop/rpforge-ui-corpus)")
    ap.add_argument("--limit", type=int, default=300, help="newest generations to look at (default 300)")
    args = ap.parse_args()

    out = os.path.realpath(os.path.expanduser(args.out))
    if inside_a_repository(out):
        sys.exit(f"Refusing: {out} is inside a git repository. Pick a folder outside it.")

    from models import engine  # reads DATABASE_URL
    conn = engine.connect()
    if engine.dialect.name == "postgresql":
        conn = conn.execution_options(postgresql_readonly=True)
    try:
        user = conn.execute(text("SELECT id, is_admin FROM users WHERE lower(email) = :email"),
                            {"email": args.email.strip().lower()}).first()
        if user is None or not user.is_admin:
            sys.exit("Refusing: that email is not an admin account here. Only your own generations are exported.")
        rows = conn.execute(text(
            "SELECT id, type, output, ui_version, created_at FROM generations "
            "WHERE user_id = :uid AND output IS NOT NULL ORDER BY id DESC LIMIT :limit"),
            {"uid": user.id, "limit": args.limit}).fetchall()
        exported = []
        for row in rows:
            output = as_dict(row.output)
            if not isinstance(output, dict) or not isinstance(output.get("files"), list):
                continue
            files = [f for f in output["files"] if isinstance(f, dict) and isinstance(f.get("name"), str)]
            if row.ui_version and row.ui_version > 1:
                version = conn.execute(text(
                    "SELECT files FROM generation_versions WHERE generation_id = :gid AND version = :v"),
                    {"gid": row.id, "v": row.ui_version}).first()
                later = as_dict(version.files) if version is not None else None
                if isinstance(later, list):
                    files = [f for f in later if isinstance(f, dict) and isinstance(f.get("name"), str)]
            if not nui_preview.has_ui(files):
                continue
            title = output.get("title") or ""
            folder = os.path.join(out, f"{row.id}-{slug(title)}")
            written = 0
            for f in files:
                rel = safe_path(f["name"])
                if rel is None:
                    continue
                target = os.path.join(folder, rel)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "w", encoding="utf-8") as fh:
                    fh.write(f.get("content") or "")
                written += 1
            created = row.created_at.strftime("%Y-%m-%d") if isinstance(row.created_at, datetime) \
                else str(row.created_at or "")[:10]
            exported.append((row.id, created, row.type,
                             title[:80], kind_of(title, files), written, row.ui_version or 1))
    finally:
        conn.close()

    os.makedirs(out, exist_ok=True)
    lines = ["# Design mode corpus — the owner's own NUI generations", "",
             f"Exported {datetime.utcnow():%Y-%m-%d %H:%M} UTC by backend/tools/export_ui_corpus.py. Never commit.", "",
             "| # | date | type | title | kind | files | version |", "|---|---|---|---|---|---|---|"]
    for gid, date, gtype, title, kind, count, version in exported:
        lines.append(f"| {gid} | {date} | {gtype} | {title.replace('|', '/')} | {kind} | {count} | {version} |")
    with open(os.path.join(out, "INDEX.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"wrote {len(exported)} resources with a NUI page to {out}")


if __name__ == "__main__":
    main()
