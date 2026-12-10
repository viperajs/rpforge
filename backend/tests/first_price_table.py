"""Runs a suite on the first price table alone.

Prices switch by themselves on a set date (pricing.PRICE_TABLES). A suite that
asserts today's prices by their numbers — €4.99 for the Starter pack, €32.00
for 100 credits a month — is about checkout, credits or emails, not about
which table is in force, and has to read the same on 31 December as on
1 January, whatever is written into a later table. Every suite that imports
`pricing` therefore carries, next to its imports:

    from first_price_table import setUpModule, tearDownModule  # noqa: F401

and unittest runs its tests with the first table as the only one
(tests/test_price_tables.py refuses a suite that reads pricing without it).

Only the suite's own run is pinned. unittest calls a module's setUpModule for
the tests that live in that module, so a suite that borrows another's helpers
— tests/test_price_tables.py takes ApiBase from two pinned suites — is left
on the real tables. That suite is where the switch itself is tested, with the
clock frozen either side of it; it never pins.

Not a suite: the test_*.py loop skips this file.
"""
import pricing

_real_tables = None


def setUpModule():
    global _real_tables
    if _real_tables is None:
        _real_tables = pricing.PRICE_TABLES
        pricing.PRICE_TABLES = (pricing.PRICE_TABLES[0],)


def tearDownModule():
    global _real_tables
    if _real_tables is not None:
        pricing.PRICE_TABLES, _real_tables = _real_tables, None
