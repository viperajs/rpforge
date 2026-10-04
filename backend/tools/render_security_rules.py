"""Regenerate docs/security_rules.md from security_scan.RULES.

    python3 backend/tools/render_security_rules.py

tests/test_security_scan.py fails when the committed file differs from what
this would write, so the rule catalog and its documentation cannot drift.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import security_scan  # noqa: E402

DOC = os.path.join(HERE, "..", "..", "docs", "security_rules.md")


def main() -> int:
    with open(DOC, "w", encoding="utf-8") as fh:
        fh.write(security_scan.render_rules_markdown())
    print(f"wrote {os.path.normpath(DOC)} ({len(security_scan.RULES)} rules)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
