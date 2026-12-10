"""Crypto payments — USDC on Base (crypto_pay.py and the /crypto and
/admin/crypto routes).

The order is the pack at checkout's own price, credits and promo bonus (a
changed price or a live promo is the crypto price too); the amount is the EUR
price at the ECB's rate plus the buffer, rounded up to 0.10, with an ending no
other open order has; the rate is cached 12 hours, serves 72 when the ECB is
down, and after that there are no new orders; a hash belongs to one order; an
order that expired without one cannot be used; at most three are open per
account; the chain's answer is stored as match / mismatch / not_found /
too_early and never grants anything; an admin's approval grants through
main._apply_credit_purchase, once however often it is sent; a rejection's
reason reaches the user; approval sends the account email once; the receiving
address leaves the server only inside its owner's open order; and nothing here
can write to the chain."""
import asyncio
import concurrent.futures
import hashlib
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

import crypto_pay
import lifecycle_emails
import main
import pricing
import rate_limit
from legal import CONSENT_TEXT, REFUND_POLICY_VERSION, TERMS_VERSION
from models import AdminAction, Base, CryptoOrder, FxRate, LaunchBonus, Purchase, StripeEvent, User, UserEmail, get_db
from admin_session import trust_admin_session
from test_credits import make_session
from test_credits import make_user as _make_user
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

ROOT = Path(__file__).resolve().parents[2]
# EIP-55's own test vectors: nobody's wallet.
ADDRESS = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"
PAYER = "0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359"
STRANGER = "0xdbF03B407c01E7cD3CBea99509d93f8DDDC8C6FB"
OTHER_TOKEN = "0xd9aAEc86B65D86f6A7B5B1b0c42FFA531710b6CA"       # bridged USDbC on Base
RATE = Decimal("1.0850")
ENV = {"CRYPTO_USDC_ADDRESS": ADDRESS, "BASE_RPC_URL": "https://base.example/rpc?key=SECRET",
       "CRYPTO_FX_BUFFER": "", "BLACK_FRIDAY_ENABLED": "", "CHRISTMAS_ENABLED": "", "CREDITS_V2_ENABLED": "",
       "EMAIL_PROVIDER": "none", "EMAIL_DRY_RUN": ""}
NOW = datetime(2026, 12, 9, 12, 0, 0)

ECB_FILE = """<?xml version="1.0" encoding="UTF-8"?>
<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
\t<gesmes:subject>Reference rates</gesmes:subject>
\t<gesmes:Sender><gesmes:name>European Central Bank</gesmes:name></gesmes:Sender>
\t<Cube>
\t\t<Cube time='2026-12-08'>
\t\t\t<Cube currency='USD' rate='1.0850'/>
\t\t\t<Cube currency='JPY' rate='163.05'/>
\t\t\t<Cube currency='BGN' rate='1.9558'/></Cube>
\t</Cube>
</gesmes:Envelope>"""


def run(coro):
    return asyncio.run(coro)


def make_user(db, **kw):
    """An account a day old: the tests move orders into the past, and an order
    older than its account is not that account's (a reused id)."""
    kw.setdefault("created_at", datetime.utcnow() - timedelta(days=1))
    return _make_user(db, **kw)


def tx(n: int) -> str:
    return "0x" + format(n, "064x")


def topic(address: str) -> str:
    return "0x" + "0" * 24 + address[2:].lower()


def transfer_log(to=ADDRESS, units=0, sender=PAYER, token=crypto_pay.USDC_CONTRACT, **over):
    log = {"address": token.lower(), "topics": [crypto_pay.TRANSFER_TOPIC, topic(sender), topic(to)],
           "data": "0x" + format(units, "064x")}
    log.update(over)
    return log


def stamp(when: datetime) -> str:
    return hex(int(when.replace(tzinfo=timezone.utc).timestamp()))


class Chain:
    """A Base node holding the transactions a test put on it."""

    def __init__(self):
        self.receipts, self.blocks, self.calls = {}, {}, []
        self.chain_id, self.error = hex(crypto_pay.BASE_CHAIN_ID), None

    def add(self, tx_hash, when, logs, status="0x1"):
        number = hex(20_000_000 + len(self.blocks))
        self.blocks[number] = {"number": number, "timestamp": stamp(when)}
        self.receipts[tx_hash] = {"transactionHash": tx_hash, "status": status, "blockNumber": number, "logs": logs}

    def pay(self, tx_hash, order, *, units=None, when=None, **log):
        """A payment for `order`: its exact amount to its address a minute
        after it was made, unless the test says otherwise."""
        units = crypto_pay.usdc_units(order.usdc_cents) if units is None else units
        self.add(tx_hash, when or order.created_at + timedelta(minutes=1),
                 [transfer_log(to=order.address, units=units, **log)])

    async def __call__(self, method, params):
        self.calls.append(method)
        if self.error:
            raise crypto_pay.RpcError(self.error)
        if method == "eth_chainId":
            return self.chain_id
        if method == "eth_getTransactionReceipt":
            return self.receipts.get(params[0])
        if method == "eth_getBlockByNumber":
            return self.blocks.get(params[0])
        raise AssertionError(f"not a read: {method}")


async def ecb():
    return RATE, "2026-12-08"


# ─── Keccak, addresses, config ───────────────────────────────────────────────

class KeccakTest(unittest.TestCase):
    def test_published_vectors(self):
        self.assertEqual(crypto_pay.keccak256(b"").hex(),
                         "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")
        self.assertEqual(crypto_pay.keccak256(b"abc").hex(),
                         "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45")
        self.assertEqual(crypto_pay.keccak256(b"The quick brown fox jumps over the lazy dog").hex(),
                         "4d741b6f1eb29cb2a9b9911c82f56fa8d73b04959d3d9d222895df6c0b28aa15")

    def test_the_sponge_is_hashlibs_with_sha3_padding(self):
        # Same permutation, same absorbing, another padding byte: every length
        # across two block boundaries (the rate is 136 bytes).
        for n in range(0, 301):
            data = bytes((i * 7 + n) % 256 for i in range(n))
            self.assertEqual(crypto_pay._sponge(data, 0x06), hashlib.sha3_256(data).digest(), n)

    def test_transfer_topic_is_the_erc20_event(self):
        self.assertEqual(crypto_pay.TRANSFER_TOPIC,
                         "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef")

    def test_eip55_vectors(self):
        for address in (ADDRESS, PAYER, STRANGER, "0xD1220A0cf47c7B9Be7A2E6BA89F429762e7b9aDb"):
            self.assertEqual(crypto_pay.checksum_address(address.lower()), address)
            self.assertEqual(crypto_pay.checksum_address(address.upper().replace("0X", "0x")), address)

    def test_the_usdc_contract_is_circles_base_address(self):
        # Circle's "USDC Contract Addresses" page, row Base — and its capitals
        # are the address's own checksum, so a mistyped copy fails here.
        self.assertEqual(crypto_pay.USDC_CONTRACT, "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")
        self.assertEqual(crypto_pay.checksum_address(crypto_pay.USDC_CONTRACT), crypto_pay.USDC_CONTRACT)
        self.assertEqual((crypto_pay.USDC_DECIMALS, crypto_pay.BASE_CHAIN_ID), (6, 8453))


class ConfigTest(unittest.TestCase):
    def env(self, **values):
        return patch.dict(os.environ, {**ENV, **values})

    def test_address_comes_back_in_checksum_form(self):
        for raw in (ADDRESS, ADDRESS.lower(), f"  {ADDRESS}\n", "0x" + ADDRESS[2:].upper()):
            with self.env(CRYPTO_USDC_ADDRESS=raw):
                self.assertEqual(crypto_pay.receiving_address(), ADDRESS, raw)
                self.assertTrue(crypto_pay.configured())

    def test_a_mistyped_address_is_refused(self):
        typo = ADDRESS[:-1] + ("d" if ADDRESS[-1] != "d" else "e")       # mixed case, checksum broken
        bad = {"": "not set", "0x1234": "not an address", ADDRESS[2:]: "not an address",
               typo: "fails its checksum", "0x" + "0" * 40: "not a wallet",
               crypto_pay.USDC_CONTRACT: "not a wallet", ADDRESS + "00": "not an address"}
        for raw, why in bad.items():
            with self.env(CRYPTO_USDC_ADDRESS=raw):
                self.assertIsNone(crypto_pay.receiving_address(), raw)
                self.assertFalse(crypto_pay.configured(), raw)
                self.assertIn(why, " ".join(crypto_pay.config_problems()), raw)

    def test_needs_a_node_too(self):
        for raw in ("", "base.example/rpc", "ws://base.example"):
            with self.env(BASE_RPC_URL=raw):
                self.assertIsNone(crypto_pay.rpc_url(), raw)
                self.assertFalse(crypto_pay.configured())
                self.assertIn("BASE_RPC_URL is not set", crypto_pay.config_problems())
        with self.env():
            self.assertEqual(crypto_pay.config_problems(), [])

    def test_buffer_default_and_override(self):
        with self.env():
            self.assertEqual(crypto_pay.fx_buffer(), Decimal("0.02"))
        for raw, want in (("0.05", "0.05"), ("0", "0"), (" 0.015 ", "0.015"), ("abc", "0.02"), ("-0.1", "0.02"),
                          ("0.5", "0.02"), ("2", "0.02"), ("nan", "0.02"), ("inf", "0.02")):
            with self.env(CRYPTO_FX_BUFFER=raw):
                self.assertEqual(crypto_pay.fx_buffer(), Decimal(want), raw)

    def test_env_example_names_the_three_variables_without_values(self):
        text = (ROOT / "backend" / ".env.example").read_text()
        for name in ("CRYPTO_USDC_ADDRESS", "BASE_RPC_URL", "CRYPTO_FX_BUFFER"):
            lines = [line for line in text.splitlines() if re.match(rf"#?\s*{name}=", line)]
            self.assertEqual(len(lines), 1, name)
            self.assertEqual(lines[0].split("=", 1)[1].strip(), "", f"{name} has a value in .env.example")
        self.assertNotRegex(text, r"0x[0-9a-fA-F]{40}")       # no address of anyone's


# ─── The amount ──────────────────────────────────────────────────────────────

class AmountTest(unittest.TestCase):
    def test_rounds_up_to_the_next_ten_cents(self):
        base = crypto_pay.usdc_base_cents
        # 4.99 × 1.0850 × 1.02 = 5.5224…
        self.assertEqual(base(499, RATE, Decimal("0.02")), 560)
        # Already on a step: stays there. One cent over: the next step.
        self.assertEqual(base(500, Decimal("1"), Decimal("0")), 500)
        self.assertEqual(base(501, Decimal("1"), Decimal("0")), 510)
        self.assertEqual(base(1999, RATE, Decimal("0.02")), 2220)      # 22.1229…
        self.assertEqual(base(1999, RATE, Decimal("0")), 2170)         # 21.68915
        # Decimal, not float: 0.1 + 0.2 style drift never pushes a step.
        self.assertEqual(base(1000, Decimal("1.1"), Decimal("0")), 1100)
        self.assertEqual(base(300, Decimal("1.1"), Decimal("0")), 330)

    def test_never_below_the_converted_price(self):
        for cents in (1, 99, 349, 499, 1599, 1999, 123456):
            for rate in (Decimal("0.9512"), RATE, Decimal("1.2345")):
                got = crypto_pay.usdc_base_cents(cents, rate, Decimal("0.02"))
                exact = Decimal(cents) * rate * Decimal("1.02")
                self.assertGreaterEqual(got, exact)
                self.assertLess(got - exact, 10)
                self.assertEqual(got % 10, 0)

    def test_units_and_text(self):
        self.assertEqual(crypto_pay.usdc_units(543), 5_430_000)
        self.assertEqual(crypto_pay.usdc_text(543), "5.43")
        self.assertEqual(crypto_pay.usdc_text(2207), "22.07")
        self.assertEqual(crypto_pay._units_text(5_430_000), "5.43")
        self.assertEqual(crypto_pay._units_text(5_430_001), "5.430001")
        self.assertEqual(crypto_pay._units_text(5_000_000), "5.00")


# ─── The rate ────────────────────────────────────────────────────────────────

class EcbFileTest(unittest.TestCase):
    def test_reads_the_dollar_rate_and_its_day(self):
        self.assertEqual(crypto_pay.parse_ecb(ECB_FILE), (RATE, "2026-12-08"))
        self.assertEqual(crypto_pay.parse_ecb(ECB_FILE.replace("'", '"')), (RATE, "2026-12-08"))

    def test_refuses_a_file_without_a_sane_dollar_rate(self):
        for broken in ("", "<html>503</html>", ECB_FILE.replace("USD", "USX"),
                       ECB_FILE.replace("1.0850", "0.0001"), ECB_FILE.replace("1.0850", "108.50"),
                       ECB_FILE.replace("1.0850", "-1.08"), ECB_FILE.replace("1.0850", "1e3")):
            with self.assertRaises(ValueError):
                crypto_pay.parse_ecb(broken)

    def test_the_source_is_the_ecbs_daily_file(self):
        self.assertEqual(crypto_pay.ECB_URL, "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml")
        self.assertEqual((crypto_pay.RATE_TTL, crypto_pay.RATE_MAX_AGE), (timedelta(hours=12), timedelta(hours=72)))


class RateCacheTest(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()
        crypto_pay.reset()
        self.fetches = 0
        self.fail = False

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    async def fetch(self):
        self.fetches += 1
        if self.fail:
            raise OSError("ECB down")
        return RATE, "2026-12-08"

    def rate(self, when):
        return run(crypto_pay.current_rate(self.db, when, self.fetch))

    def test_fetched_once_and_kept_twelve_hours(self):
        first = self.rate(NOW)
        self.assertEqual((first.rate, first.date, first.stale, self.fetches), (RATE, "2026-12-08", False, 1))
        self.assertEqual(self.rate(NOW + timedelta(hours=11, minutes=59)).rate, RATE)
        self.assertEqual(self.fetches, 1)                       # the stored one served
        self.rate(NOW + timedelta(hours=12))
        self.assertEqual(self.fetches, 2)                       # 12 hours old: read again
        row = self.db.query(FxRate).one()
        self.assertEqual((row.pair, row.rate, row.fetched_at), ("EURUSD", "1.0850", NOW + timedelta(hours=12)))

    def test_survives_a_restart(self):
        self.rate(NOW)
        crypto_pay.reset()                                      # a new process: nothing in memory
        self.fail = True
        self.assertEqual(self.rate(NOW + timedelta(hours=1)).rate, RATE)
        self.assertEqual(self.fetches, 1)

    def test_the_last_rate_serves_until_it_is_72_hours_old(self):
        self.rate(NOW)
        self.fail = True
        late = self.rate(NOW + timedelta(hours=13))
        self.assertEqual((late.rate, late.stale, late.fetched_at), (RATE, True, NOW))
        crypto_pay.reset()
        self.assertEqual(self.rate(NOW + timedelta(hours=71, minutes=59)).rate, RATE)
        crypto_pay.reset()
        self.assertIsNone(self.rate(NOW + timedelta(hours=72)))
        crypto_pay.reset()
        self.assertIsNone(self.rate(NOW + timedelta(days=9)))
        # The ECB is back: so is the rate.
        crypto_pay.reset()
        self.fail = False
        self.assertEqual(self.rate(NOW + timedelta(days=9)).stale, False)

    def test_no_rate_ever_and_the_ecb_down(self):
        self.fail = True
        self.assertIsNone(self.rate(NOW))

    def test_a_failed_read_is_not_repeated_for_ten_minutes(self):
        self.rate(NOW)
        self.fail = True
        at = NOW + timedelta(hours=13)
        for minutes in (0, 1, 9):
            self.assertEqual(self.rate(at + timedelta(minutes=minutes)).rate, RATE)
        self.assertEqual(self.fetches, 2)                       # one failed read, then the wait
        self.rate(at + timedelta(minutes=10))
        self.assertEqual(self.fetches, 3)

    def test_requests_at_once_read_the_ecb_once(self):
        # The pricing page's quote is public: when the stored rate turns 12 hours
        # old, every request of that moment finds it too old together.
        self.rate(NOW)
        release = None

        async def slow():
            self.fetches += 1
            await release.wait()
            return Decimal("1.1000"), "2026-12-09"

        async def burst():
            nonlocal release
            release = asyncio.Event()
            at = NOW + timedelta(hours=13)
            calls = [asyncio.ensure_future(crypto_pay.current_rate(self.db, at, slow)) for _ in range(25)]
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            waiting = [c for c in calls if not c.done()]
            release.set()
            return waiting, await asyncio.gather(*calls)

        waiting, rates = run(burst())
        self.assertEqual(self.fetches, 2)                       # the first read, then ONE for the burst
        self.assertEqual(len(waiting), 1)
        # The one that read gets the new rate; the others the stored one, marked old.
        self.assertEqual(sorted((str(r.rate), r.stale) for r in rates),
                         [("1.0850", True)] * 24 + [("1.1000", False)])
        self.assertEqual(self.rate(NOW + timedelta(hours=13, minutes=1)).rate, Decimal("1.1000"))
        self.assertEqual(self.fetches, 2)

    def test_a_read_in_flight_never_blocks_the_next_one(self):
        async def boom():
            raise OSError("ECB down")
        self.assertIsNone(run(crypto_pay.current_rate(self.db, NOW, boom)))
        self.assertFalse(crypto_pay._fetching)
        self.assertEqual(self.rate(NOW + timedelta(minutes=10)).rate, RATE)

    def test_a_broken_file_is_a_failed_read(self):
        self.rate(NOW)

        async def garbage():
            return crypto_pay.parse_ecb("<html>maintenance</html>")
        got = run(crypto_pay.current_rate(self.db, NOW + timedelta(hours=20), garbage))
        self.assertEqual((got.rate, got.stale), (RATE, True))


# ─── Reading the chain ───────────────────────────────────────────────────────

class TransferLogTest(unittest.TestCase):
    def test_reads_the_usdc_transfer_to_our_address(self):
        got = crypto_pay.usdc_transfers({"logs": [transfer_log(units=5_430_000)]}, ADDRESS)
        self.assertEqual(got, [crypto_pay.Transfer(PAYER, 5_430_000)])

    def test_case_of_the_hex_does_not_matter(self):
        log = transfer_log(units=5_430_000)
        log["address"] = crypto_pay.USDC_CONTRACT                  # checksum case, as some nodes answer
        log["topics"] = [t.upper().replace("0X", "0x") for t in log["topics"]]
        log["data"] = log["data"].upper().replace("0X", "0x")
        self.assertEqual(crypto_pay.usdc_transfers({"logs": [log]}, ADDRESS.lower()),
                         [crypto_pay.Transfer(PAYER, 5_430_000)])

    def test_everything_else_is_not_a_payment(self):
        approval = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"
        not_ours = [
            transfer_log(units=5_430_000, token=OTHER_TOKEN),                       # another token (bridged USDbC)
            transfer_log(units=5_430_000, to=STRANGER),                             # USDC to someone else
            transfer_log(units=5_430_000, sender=ADDRESS, to=PAYER),                # USDC we sent
            {**transfer_log(units=5_430_000), "topics": [approval, topic(PAYER), topic(ADDRESS)]},
            transfer_log(units=5_430_000, removed=True),                            # dropped in a reorg
            {**transfer_log(units=5_430_000), "topics": [crypto_pay.TRANSFER_TOPIC, topic(PAYER)]},
            {**transfer_log(units=5_430_000),                                       # an ERC-721 Transfer: 4 topics
             "topics": [crypto_pay.TRANSFER_TOPIC, topic(PAYER), topic(ADDRESS), "0x" + "0" * 63 + "1"]},
            {**transfer_log(units=5_430_000), "data": "0x"},
            {**transfer_log(units=5_430_000), "data": "0x" + "0" * 128},
            {**transfer_log(units=5_430_000), "data": None},
            {**transfer_log(units=5_430_000), "topics": "nope"},
            {**transfer_log(units=5_430_000), "address": None},
            "not a log", None,
        ]
        for log in not_ours:
            self.assertEqual(crypto_pay.usdc_transfers({"logs": [log]}, ADDRESS), [], log)
        self.assertEqual(crypto_pay.usdc_transfers({"logs": not_ours + [transfer_log(units=7)]}, ADDRESS),
                         [crypto_pay.Transfer(PAYER, 7)])
        for receipt in (None, {}, {"logs": None}, {"logs": "x"}, []):
            self.assertEqual(crypto_pay.usdc_transfers(receipt, ADDRESS), [])

    def test_a_recipient_that_only_ends_like_ours_is_not_ours(self):
        # The topic is the address left-padded with zeros: 12 other bytes in
        # front make it another value entirely.
        log = transfer_log(units=5_430_000)
        log["topics"][2] = "0x" + "1" * 24 + ADDRESS[2:].lower()
        self.assertEqual(crypto_pay.usdc_transfers({"logs": [log]}, ADDRESS), [])

    def test_several_transfers_in_one_transaction(self):
        logs = [transfer_log(units=1_000_000), transfer_log(units=5_430_000, sender=STRANGER)]
        self.assertEqual(crypto_pay.usdc_transfers({"logs": logs}, ADDRESS),
                         [crypto_pay.Transfer(PAYER, 1_000_000), crypto_pay.Transfer(STRANGER, 5_430_000)])


class JudgeTest(unittest.TestCase):
    CREATED = NOW
    EXPIRES = NOW + timedelta(minutes=30)

    def judge(self, logs, when=NOW + timedelta(minutes=5), status="0x1", cents=543):
        receipt = None if logs is None else {"status": status, "logs": logs}
        return crypto_pay.judge(receipt, when, usdc_cents=cents, address=ADDRESS,
                                created_at=self.CREATED, expires_at=self.EXPIRES)

    def test_match_is_the_exact_amount_in_the_window(self):
        v = self.judge([transfer_log(units=5_430_000)])
        self.assertEqual((v.result, v.sender, v.block_time), ("match", PAYER, NOW + timedelta(minutes=5)))
        self.assertIn("5.43 USDC arrived", v.detail)

    def test_one_unit_off_is_a_mismatch_either_way(self):
        for units, sent in ((5_429_999, "5.429999"), (5_430_001, "5.430001"), (5_440_000, "5.44"),
                            (543, "0.000543"), (5_430_000_000_000_000_000, "5430000000000.00")):
            v = self.judge([transfer_log(units=units)])
            self.assertEqual(v.result, "mismatch", units)
            self.assertIn(f"sent {sent} USDC", v.detail)
            self.assertIn("exactly 5.43 USDC", v.detail)

    def test_the_exact_transfer_among_several_matches(self):
        v = self.judge([transfer_log(units=1), transfer_log(units=5_430_000, sender=STRANGER)])
        self.assertEqual((v.result, v.sender), ("match", STRANGER))

    def test_two_small_transfers_do_not_add_up(self):
        v = self.judge([transfer_log(units=2_715_000), transfer_log(units=2_715_000)])
        self.assertEqual(v.result, "mismatch")

    def test_other_coins_networks_and_failures(self):
        self.assertEqual(self.judge([transfer_log(units=5_430_000, token=OTHER_TOKEN)]).result, "mismatch")
        self.assertEqual(self.judge([]).result, "mismatch")
        self.assertIn("sends no USDC on Base to our address", self.judge([]).detail)
        for status in ("0x0", None, "1", "0x"):
            v = self.judge([transfer_log(units=5_430_000)], status=status)
            self.assertEqual(v.result, "mismatch", status)
            self.assertIn("failed", v.detail)

    def test_not_found(self):
        v = self.judge(None)
        self.assertEqual((v.result, v.block_time), ("not_found", None))

    def test_too_early_is_a_block_before_the_order(self):
        pay = [transfer_log(units=5_430_000)]
        self.assertEqual(self.judge(pay, when=NOW - timedelta(seconds=1)).result, "too_early")
        self.assertEqual(self.judge(pay, when=NOW - timedelta(days=30)).result, "too_early")
        self.assertEqual(self.judge(pay, when=NOW).result, "match")
        # Too early says so even when the amount differs too (an old payment
        # entered on a new order): the admin reads both.
        v = self.judge([transfer_log(units=5_470_000)], when=NOW - timedelta(hours=1))
        self.assertEqual(v.result, "too_early")
        self.assertIn("It sent 5.47 USDC", v.detail)
        self.assertIn("exactly 5.43 USDC", v.detail)

    def test_the_orders_own_second_is_not_too_early(self):
        created = NOW.replace(microsecond=900_000)
        v = crypto_pay.judge({"status": "0x1", "logs": [transfer_log(units=5_430_000)]}, NOW,
                             usdc_cents=543, address=ADDRESS, created_at=created,
                             expires_at=created + timedelta(minutes=30))
        self.assertEqual(v.result, "match")

    def test_up_to_two_hours_after_the_expiry(self):
        pay = [transfer_log(units=5_430_000)]
        self.assertEqual(crypto_pay.BLOCK_GRACE, timedelta(hours=2))
        self.assertEqual(self.judge(pay, when=self.EXPIRES + timedelta(hours=2)).result, "match")
        late = self.judge(pay, when=self.EXPIRES + timedelta(hours=2, seconds=1))
        self.assertEqual(late.result, "mismatch")
        self.assertIn("after the order's payment window had closed", late.detail)

    def test_every_result_is_one_of_the_four(self):
        self.assertEqual(crypto_pay.AUTO_CHECKS, ("match", "mismatch", "not_found", "too_early"))


class VerifyTest(unittest.TestCase):
    def setUp(self):
        crypto_pay.reset()
        self.chain = Chain()
        self._env = patch.dict(os.environ, ENV)
        self._env.start()

    def tearDown(self):
        self._env.stop()

    def verify(self, tx_hash, cents=543, call=None):
        return run(crypto_pay.verify(tx_hash, usdc_cents=cents, address=ADDRESS, created_at=NOW,
                                     expires_at=NOW + timedelta(minutes=30), call=call or self.chain))

    def test_reads_the_receipt_and_its_block(self):
        self.chain.add(tx(1), NOW + timedelta(minutes=3), [transfer_log(units=5_430_000)])
        v = self.verify(tx(1))
        self.assertEqual((v.result, v.block_time, v.sender), ("match", NOW + timedelta(minutes=3), PAYER))
        self.assertEqual(self.chain.calls, ["eth_chainId", "eth_getTransactionReceipt", "eth_getBlockByNumber"])
        self.verify(tx(1))
        self.assertEqual(self.chain.calls.count("eth_chainId"), 1)       # the node is asked who it is once

    def test_unknown_hash_is_not_found(self):
        self.assertEqual(self.verify(tx(404)).result, "not_found")

    def test_another_chain_is_never_judged(self):
        self.chain.chain_id = "0x1"                                       # Ethereum mainnet
        self.chain.add(tx(1), NOW + timedelta(minutes=3), [transfer_log(units=5_430_000)])
        v = self.verify(tx(1))
        self.assertIsNone(v.result)
        self.assertIn("not a Base mainnet node", v.detail)

    def test_a_node_that_cannot_be_read_gives_no_verdict(self):
        self.chain.error = "the Base node answered HTTP 503"
        v = self.verify(tx(1))
        self.assertEqual((v.result, v.block_time), (None, None))
        self.assertIn("could not be read just now", v.detail)

    def test_garbage_from_the_node_gives_no_verdict(self):
        self.chain.add(tx(1), NOW, [transfer_log(units=5_430_000)])
        number = self.chain.receipts[tx(1)]["blockNumber"]
        for breakage in ({"timestamp": "soon"}, {"timestamp": None}, None, "block"):
            self.chain.blocks[number] = breakage
            self.assertIsNone(self.verify(tx(1)).result, breakage)
        self.chain.receipts[tx(2)] = {"transactionHash": tx(1), "status": "0x1", "blockNumber": number, "logs": []}
        self.assertIsNone(self.verify(tx(2)).result)                      # a receipt for another transaction
        self.chain.receipts[tx(3)] = "receipt"
        self.assertIsNone(self.verify(tx(3)).result)

    def test_only_reads_are_ever_sent(self):
        self.assertEqual(crypto_pay.READ_METHODS,
                         {"eth_chainId", "eth_getTransactionReceipt", "eth_getBlockByNumber"})
        with patch.object(crypto_pay.httpx, "AsyncClient") as client:
            for method in ("eth_sendRawTransaction", "eth_sendTransaction", "eth_sign", "personal_sign",
                           "eth_accounts", "eth_call"):
                with self.assertRaises(crypto_pay.RpcError):
                    run(crypto_pay.rpc_call(method, []))
            client.assert_not_called()

    def test_no_key_and_no_signing_in_the_codebase(self):
        source = (ROOT / "backend" / "crypto_pay.py").read_text()
        code = "\n".join(line.split("#", 1)[0] for line in source.split('"""')[2].splitlines())
        for word in ("sendRawTransaction", "sendTransaction", "eth_sign", "personal_", "mnemonic", "secp256k1",
                     "PRIVATE_KEY", "private_key", "eth_account", "web3"):
            self.assertNotIn(word, code)
        requirements = (ROOT / "backend" / "requirements.txt").read_text().lower()
        for package in ("web3", "eth-account", "eth_account", "coincurve", "ecdsa"):
            self.assertNotRegex(requirements, rf"(?m)^{package}\b")

    def test_an_rpc_error_never_carries_the_nodes_address(self):
        async def boom(*a, **k):
            raise OSError("cannot connect to https://base.example/rpc?key=SECRET")
        client = SimpleNamespace(post=boom)

        class Ctx:
            async def __aenter__(self_):
                return client

            async def __aexit__(self_, *a):
                return False
        with patch.object(crypto_pay.httpx, "AsyncClient", return_value=Ctx()):
            with self.assertRaises(crypto_pay.RpcError) as caught:
                run(crypto_pay.rpc_call("eth_chainId", []))
            v = self.verify(tx(1), call=crypto_pay.rpc_call)
        for text in (str(caught.exception), v.detail):
            self.assertNotIn("SECRET", text)
            self.assertNotIn("base.example", text)
        self.assertIsNone(v.result)


# ─── The routes ──────────────────────────────────────────────────────────────

class ApiBase(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db, email="buyer@test.io", email_verified=True)
        self.actor = self.user
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.actor
        trust_admin_session(main)
        self.chain = Chain()
        self.send = AsyncMock(return_value=True)
        self._patches = [
            patch.dict(os.environ, ENV),
            patch.object(crypto_pay, "fetch_ecb", ecb),
            patch.object(crypto_pay, "rpc_call", self.chain),
            patch.object(main.email_sender, "send_lead_email", self.send),
            patch.object(pricing, "LAUNCH_PROMO_ENDS_AT", pricing._parse_iso("2000-01-01T00:00:00Z")),
            patch.object(main, "LAUNCH_BONUS_LIMIT", 0),
        ]
        for p in self._patches:
            p.start()
        crypto_pay.reset()
        for limiter in (rate_limit.api_limiter, rate_limit.crypto_order_limiter, rate_limit.crypto_check_limiter):
            limiter.reset()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        main.app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    # — helpers —
    def as_user(self, user):
        self.actor = user

    def admin(self):
        admin = self.db.query(User).filter(User.email == "owner@test.io").first()
        self.actor = admin or make_user(self.db, email="owner@test.io", is_admin=True, email_verified=True)
        return self.actor

    def body(self, pack="starter", **over):
        body = dict(pack=pack, amount=pricing.current_price_cents(pack), credits=pricing.packs_on_sale()[pack]["credits"],
                    bonus_credits=pricing.pack_bonus_credits(pack), currency="eur", terms_accepted=True,
                    terms_version=TERMS_VERSION, refund_policy_version=REFUND_POLICY_VERSION)
        body.update(over)
        return body

    def create(self, pack="starter", **over):
        r = self.client.post("/crypto/orders", json=self.body(pack, **over))
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["order"]

    def row(self, order_id) -> CryptoOrder:
        self.db.expire_all()
        return self.db.query(CryptoOrder).filter(CryptoOrder.id == order_id).one()

    def submit(self, order_id, tx_hash):
        return self.client.post(f"/crypto/orders/{order_id}/tx", json={"tx_hash": tx_hash})

    def paid_order(self, n=1, pack="starter", user=None):
        """An order of `user` with a matching payment entered: waiting for review."""
        self.as_user(user or self.user)
        order = self.create(pack)
        self.chain.pay(tx(n), self.row(order["id"]))
        r = self.submit(order["id"], tx(n))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["order"]["auto_check"], "match")
        return r.json()["order"]

    def expire(self, order_id):
        """Move an order 31 minutes into the past."""
        row = self.row(order_id)
        row.created_at -= timedelta(minutes=31)
        row.expires_at -= timedelta(minutes=31)
        self.db.commit()

    def credits(self, user=None):
        self.db.expire_all()
        return self.db.query(User.credits).filter(User.id == (user or self.user).id).scalar()

    def approve(self, order, **over):
        """Approve `order` for the hash it carries now (what the admin's list shows)."""
        row = self.db.query(CryptoOrder).filter(CryptoOrder.id == order["id"]).first()
        self.db.expire_all()
        body = {"tx_hash": (row.tx_hash if row else None) or tx(0), **over}
        return self.client.post(f"/admin/crypto/orders/{order['id']}/approve", json=body)


class OrderTest(ApiBase):
    def test_the_page_lists_checkouts_packs_in_usdc(self):
        page = self.client.get("/crypto/orders").json()
        self.assertTrue(page["available"])
        self.assertIsNone(page["unavailable_text"])
        self.assertEqual((page["network"], page["token"], page["order_minutes"], page["max_open"], page["open"]),
                         ("Base", "USDC", 30, 3, 0))
        self.assertEqual(page["rate"], {"usd_per_eur": "1.0850", "date": "2026-12-08", "stale": False})
        self.assertEqual((page["terms_version"], page["refund_policy_version"]), (TERMS_VERSION, REFUND_POLICY_VERSION))
        self.assertEqual([p["key"] for p in page["packs"]], list(pricing.packs_on_sale()))
        for p in page["packs"]:
            pack = pricing.CREDIT_PACKS[p["key"]]
            self.assertEqual((p["amount"], p["credits"], p["bonus_credits"], p["total_credits"], p["currency"]),
                             (pack["regular_cents"], pack["credits"], 0, pack["credits"], "eur"))
            base = crypto_pay.usdc_base_cents(pack["regular_cents"], RATE, Decimal("0.02"))
            self.assertEqual((p["usdc_from"], p["usdc_to"]),
                             (crypto_pay.usdc_text(base + 1), crypto_pay.usdc_text(base + 9)))
        self.assertEqual(page["orders"], [])
        self.assertRegex(page["now"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_an_order_locks_what_checkout_would_charge(self):
        before = datetime.utcnow()
        order = self.create("starter")
        row = self.row(order["id"])
        self.assertEqual((row.user_id, row.pack, row.credits, row.bonus_credits, row.promo, row.credit_unit),
                         (self.user.id, "starter", 10, 0, None, 1))
        self.assertEqual((row.eur_cents, row.fx_rate, row.fx_date, row.fx_buffer), (499, "1.0850", "2026-12-08", "0.02"))
        self.assertIn(row.usdc_cents, range(561, 570))          # 5.60 + 0.01…0.09
        self.assertEqual(row.expires_at - row.created_at, timedelta(minutes=30))
        self.assertLessEqual(abs(row.created_at - before), timedelta(seconds=5))
        self.assertEqual((row.status, row.tx_hash, row.auto_check, row.address), ("pending", None, None, ADDRESS))
        # The same evidence a card checkout keeps.
        self.assertEqual((row.terms_version, row.refund_policy_version, row.consent_text, row.accepted_at),
                         (TERMS_VERSION, REFUND_POLICY_VERSION, CONSENT_TEXT, row.created_at))
        self.assertEqual((order["status"], order["usdc_amount"], order["address"], order["amount"],
                          order["total_credits"], order["can_submit"]),
                         ("pending", crypto_pay.usdc_text(row.usdc_cents), ADDRESS, 499, 10, True))
        self.assertTrue(order["qr_svg"].startswith("data:image/svg+xml;base64,"))
        self.assertTrue(order["expires_at"].endswith("Z"))
        # Nothing was bought.
        self.assertEqual((self.db.query(Purchase).count(), self.credits()), (0, 0))

    def test_price_follows_a_changed_pack_price(self):
        # pricing.py is the only place a price lives: change it there and the
        # page, the order and its USDC amount change with it.
        with patch.dict(pricing.CREDIT_PACKS["starter"], {"regular_cents": 1234}):
            self.assertEqual(pricing.current_price_cents("starter"), 1234)
            page = self.client.get("/crypto/orders").json()
            starter = next(p for p in page["packs"] if p["key"] == "starter")
            base = crypto_pay.usdc_base_cents(1234, RATE, Decimal("0.02"))        # 13.66 → 13.70
            self.assertEqual((starter["amount"], starter["usdc_from"], base), (1234, "13.71", 1370))
            # A page still showing the old price is told to reload, as at checkout.
            stale = self.client.post("/crypto/orders", json=self.body(amount=499))
            self.assertEqual(stale.status_code, 409)
            self.assertEqual(stale.json()["detail"], "The package has changed. Reload this page and review your purchase.")
            row = self.row(self.create()["id"])
            self.assertEqual(row.eur_cents, 1234)
            self.assertIn(row.usdc_cents, range(1371, 1380))
        # And the order keeps its price when the pack's changes back.
        self.assertEqual(self.row(row.id).eur_cents, 1234)
        self.assertEqual(self.row(self.create()["id"]).eur_cents, 499)

    def test_price_follows_the_launch_prices(self):
        with patch.object(pricing, "LAUNCH_PROMO_ENDS_AT", datetime.now(timezone.utc) + timedelta(days=1)):
            launch = pricing.CREDIT_PACKS["builder"]["launch_cents"]
            self.assertEqual(pricing.current_price_cents("builder"), launch)
            row = self.row(self.create("builder")["id"])
            self.assertEqual(row.eur_cents, launch)
            base = crypto_pay.usdc_base_cents(launch, RATE, Decimal("0.02"))
            self.assertIn(row.usdc_cents, range(base + 1, base + 10))
        self.assertEqual(self.client.post("/crypto/orders", json=self.body("builder", amount=launch)).status_code, 409)

    def test_price_follows_the_rate_and_the_buffer(self):
        async def other():
            return Decimal("1.2000"), "2026-12-09"
        with patch.object(crypto_pay, "fetch_ecb", other), patch.dict(os.environ, {"CRYPTO_FX_BUFFER": "0.05"}):
            row = self.row(self.create()["id"])
        # 4.99 × 1.2 × 1.05 = 6.2874 → 6.30
        self.assertEqual((row.fx_rate, row.fx_buffer), ("1.2000", "0.05"))
        self.assertIn(row.usdc_cents, range(631, 640))

    def test_promo_bonus_applied(self):
        now = datetime.now(timezone.utc)
        with patch.dict(os.environ, {"BLACK_FRIDAY_ENABLED": "1"}), \
                patch.multiple(pricing, BLACK_FRIDAY_STARTS_AT=now - timedelta(hours=1),
                               BLACK_FRIDAY_ENDS_AT=now + timedelta(hours=1)):
            bonus = pricing.pack_bonus_credits("builder")
            self.assertEqual((bonus, pricing.pack_promo_id("builder")), (10, "black_friday_2026"))
            page = self.client.get("/crypto/orders").json()
            builder = next(p for p in page["packs"] if p["key"] == "builder")
            self.assertEqual((builder["credits"], builder["bonus_credits"], builder["total_credits"], builder["promo"],
                              builder["amount"]), (50, 10, 60, "black_friday_2026", 1999))
            # A page from before the promo sends no bonus: reload, as at checkout.
            self.assertEqual(self.client.post("/crypto/orders", json=self.body("builder", bonus_credits=0)).status_code, 409)
            order = self.create("builder")
        row = self.row(order["id"])
        self.assertEqual((row.credits, row.bonus_credits, row.promo, row.eur_cents), (50, 10, "black_friday_2026", 1999))
        self.assertEqual((order["credits"], order["bonus_credits"], order["total_credits"]), (50, 10, 60))
        # Paid and approved after the promo ended: the bonus the order showed is granted.
        self.chain.pay(tx(1), row)
        self.assertEqual(self.submit(row.id, tx(1)).json()["order"]["auto_check"], "match")
        self.assertEqual(pricing.pack_bonus_credits("builder"), 0)
        self.admin()
        answer = self.approve(order)
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual((answer.json()["credits_granted"], answer.json()["bonus_credits"]), (60, 10))
        self.assertEqual(self.credits(), 60)
        purchase = self.db.query(Purchase).one()
        self.assertEqual((purchase.promo, purchase.promo_bonus_credits, purchase.bonus_credits, purchase.credits_granted),
                         ("black_friday_2026", 10, 10, 60))

    def test_terms_and_pack_checks_are_checkouts(self):
        cases = [(dict(terms_accepted=False), 400), (dict(terms_accepted="true"), 422),
                 (dict(terms_version="2020-01-01"), 409), (dict(refund_policy_version="2020-01-01"), 409),
                 (dict(pack="studio"), 400), (dict(amount=1), 409), (dict(credits=11), 409),
                 (dict(currency="usd"), 409), (dict(bonus_credits=5), 409)]
        for over, status in cases:
            r = self.client.post("/crypto/orders", json={**self.body(), **over})
            self.assertEqual(r.status_code, status, over)
        self.assertEqual(self.db.query(CryptoOrder).count(), 0)

    def test_signed_in_only(self):
        main.app.dependency_overrides.pop(main.get_current_user)
        for method, path in (("get", "/crypto/orders"), ("post", "/crypto/orders"), ("post", "/crypto/orders/x/tx")):
            r = getattr(self.client, method)(path, **({} if method == "get" else {"json": {}}))
            self.assertEqual(r.status_code, 401, path)
        # The pricing page's quote is for everyone: the total is shown before the sign-in.
        self.assertEqual(self.client.get("/crypto/quote").status_code, 200)


class QuoteTest(ApiBase):
    """GET /crypto/quote: what the pricing page's "Pay with: Crypto (USDC)"
    shows — public, the page's own packs, never the address."""

    def quote(self):
        r = self.client.get("/crypto/quote")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def pack(self, key, quote=None):
        return next(p for p in (quote or self.quote())["packs"] if p["key"] == key)

    def test_the_packs_pay_crypto_lists_without_a_login(self):
        page = self.client.get("/crypto/orders").json()
        main.app.dependency_overrides.pop(main.get_current_user)
        quote = self.quote()
        self.assertEqual(quote, {"enabled": True, "available": True, "unavailable_text": None, "network": "Base",
                                 "token": "USDC", "order_minutes": 30, "packs": page["packs"]})
        self.assertEqual([p["key"] for p in quote["packs"]], list(pricing.packs_on_sale()))
        # 4.99 × 1.0850 × 1.02 = 5.52 → 5.60, then one of nine cents.
        self.assertEqual((self.pack("starter")["usdc_from"], self.pack("starter")["usdc_to"]), ("5.61", "5.69"))
        self.assertEqual(self.client.get("/crypto/quote").headers["cache-control"], "no-store")

    def test_total_follows_a_changed_pack_price(self):
        before = self.pack("starter")
        with patch.dict(pricing.CREDIT_PACKS["starter"], {"regular_cents": 1234}):
            after = self.pack("starter")
            self.assertEqual((after["amount"], after["usdc_from"], after["usdc_to"]), (1234, "13.71", "13.79"))
        self.assertEqual((before["amount"], before["usdc_from"]), (499, "5.61"))
        self.assertEqual(self.pack("starter"), before)

    def test_total_follows_the_rate_and_the_buffer(self):
        async def other():
            return Decimal("1.2000"), "2026-12-09"
        with patch.object(crypto_pay, "fetch_ecb", other), patch.dict(os.environ, {"CRYPTO_FX_BUFFER": "0.05"}):
            self.assertEqual(self.pack("starter")["usdc_from"], "6.31")        # 4.99 × 1.2 × 1.05 = 6.29 → 6.30

    def test_promo_bonus_in_the_quote(self):
        now = datetime.now(timezone.utc)
        with patch.dict(os.environ, {"BLACK_FRIDAY_ENABLED": "1"}), \
                patch.multiple(pricing, BLACK_FRIDAY_STARTS_AT=now - timedelta(hours=1),
                               BLACK_FRIDAY_ENDS_AT=now + timedelta(hours=1)):
            builder = self.pack("builder")
        self.assertEqual((builder["credits"], builder["bonus_credits"], builder["total_credits"], builder["promo"],
                          builder["amount"]), (50, 10, 60, "black_friday_2026", 1999))
        self.assertEqual(self.pack("builder")["bonus_credits"], 0)

    def test_an_order_made_from_the_quote_lands_in_its_range(self):
        pack = self.pack("builder")
        order = self.create("builder", amount=pack["amount"], credits=pack["credits"],
                            bonus_credits=pack["bonus_credits"], currency=pack["currency"])
        self.assertLessEqual(Decimal(pack["usdc_from"]), Decimal(order["usdc_amount"]))
        self.assertLessEqual(Decimal(order["usdc_amount"]), Decimal(pack["usdc_to"]))

    def test_no_rate_is_unavailable_in_the_owners_words(self):
        async def down():
            raise OSError("no route")
        with patch.object(crypto_pay, "fetch_ecb", down):
            self.assertEqual(self.quote(), {"enabled": True, "available": False,
                                            "unavailable_text": "Crypto payments temporarily unavailable",
                                            "network": "Base", "token": "USDC", "order_minutes": 30, "packs": []})

    def test_off_reads_nothing(self):
        read = AsyncMock(return_value=(Decimal("1.0850"), "2026-12-08"))
        with patch.dict(os.environ, {"CRYPTO_USDC_ADDRESS": ""}), patch.object(crypto_pay, "fetch_ecb", read):
            quote = self.quote()
        self.assertEqual((quote["enabled"], quote["available"], quote["packs"]), (False, False, []))
        read.assert_not_awaited()
        self.assertEqual(self.db.query(FxRate).count(), 0)

    def test_never_the_address_and_nothing_about_an_order(self):
        self.paid_order(1)
        self.create("builder")
        main.app.dependency_overrides.pop(main.get_current_user)
        text = self.client.get("/crypto/quote").text.lower()
        for secret in (ADDRESS.lower(), tx(1).lower(), "buyer@test.io", "base.example"):
            self.assertNotIn(secret, text)
        self.assertEqual(set(self.quote()), {"enabled", "available", "unavailable_text", "network", "token",
                                             "order_minutes", "packs"})


class SummaryTest(ApiBase):
    """GET /crypto/orders/summary: the Account page's way back to /pay-crypto."""

    def summary(self):
        r = self.client.get("/crypto/orders/summary")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_counts_by_what_an_order_waits_for(self):
        self.assertEqual(self.summary(), {"total": 0, "pending": 0, "submitted": 0})
        first = self.create()
        self.create("builder")
        self.assertEqual(self.summary(), {"total": 2, "pending": 2, "submitted": 0})
        self.paid_order(1)
        self.assertEqual(self.summary(), {"total": 3, "pending": 2, "submitted": 1})
        # Past its 30 minutes an order waits for nothing, swept or not.
        self.expire(first["id"])
        self.assertEqual(self.summary(), {"total": 3, "pending": 1, "submitted": 1})

    def test_a_decided_order_still_counts_as_one(self):
        order = self.paid_order(1)
        self.admin()
        self.assertEqual(self.approve(order).status_code, 200)
        self.as_user(self.user)
        self.assertEqual(self.summary(), {"total": 1, "pending": 0, "submitted": 0})

    def test_only_the_callers_own_and_only_numbers(self):
        self.paid_order(1)
        self.create("builder")
        text = self.client.get("/crypto/orders/summary").text.lower()
        for secret in (ADDRESS.lower(), tx(1).lower()):
            self.assertNotIn(secret, text)
        self.as_user(make_user(self.db, email="other@test.io"))
        self.assertEqual(self.summary(), {"total": 0, "pending": 0, "submitted": 0})

    def test_signed_in_only(self):
        main.app.dependency_overrides.pop(main.get_current_user)
        self.assertEqual(self.client.get("/crypto/orders/summary").status_code, 401)


class UniqueAmountTest(ApiBase):
    def buyers(self, count):
        return [make_user(self.db, email=f"b{i}@test.io") for i in range(count)]

    def test_no_two_open_orders_share_an_amount(self):
        amounts = []
        for buyer in self.buyers(9):
            self.as_user(buyer)
            amounts.append(self.row(self.create()["id"]).usdc_cents)
        # Nine orders of one pack take the nine endings of its step, each once.
        self.assertEqual(sorted(amounts), list(range(561, 570)))
        # The tenth has no ending left there: the next step up.
        self.as_user(make_user(self.db, email="tenth@test.io"))
        self.assertIn(self.row(self.create()["id"]).usdc_cents, range(571, 580))

    def test_the_ending_is_random(self):
        seen = set()
        for buyer in self.buyers(6):
            self.as_user(buyer)
            order = self.create()
            seen.add(self.row(order["id"]).usdc_cents)
            self.expire(order["id"])                       # frees its ending for the next
        self.assertGreater(len(seen), 1)
        self.assertTrue(seen <= set(range(561, 570)))
        self.assertIs(crypto_pay.create_order.__kwdefaults__["choose"], crypto_pay.secrets.choice)

    def test_two_packs_whose_steps_meet_still_differ(self):
        with patch.dict(pricing.CREDIT_PACKS["builder"], {"regular_cents": 499}):
            amounts = set()
            for i, buyer in enumerate(self.buyers(9)):
                self.as_user(buyer)
                amounts.add(self.row(self.create("builder" if i % 2 else "starter")["id"]).usdc_cents)
        self.assertEqual(len(amounts), 9)

    def test_an_amount_is_free_again_once_its_order_is_closed(self):
        def pick_first(free):
            return free[0]
        kwargs = dict(pack="starter", credits=10, bonus_credits=0, promo=None, credit_unit=1, eur_cents=499,
                      rate=crypto_pay.Rate(RATE, "2026-12-08", NOW), address=ADDRESS, consent={}, choose=pick_first)
        a, b, c = self.buyers(3)
        first = crypto_pay.create_order(self.db, a, now=NOW, **kwargs)
        second = crypto_pay.create_order(self.db, b, now=NOW, **kwargs)
        self.assertEqual((first.usdc_cents, second.usdc_cents), (561, 562))
        # 30 minutes later the first has expired: its amount goes to the next order.
        third = crypto_pay.create_order(self.db, c, now=NOW + timedelta(minutes=30), **kwargs)
        self.assertEqual(third.usdc_cents, 561)
        self.assertEqual(self.row(first.id).status, "expired")

    def test_the_database_refuses_a_second_open_order_of_an_amount(self):
        order = self.row(self.create()["id"])
        clone = dict(user_id=order.user_id, pack="starter", credits=10, eur_cents=499, fx_rate="1", fx_buffer="0",
                     usdc_cents=order.usdc_cents, address=ADDRESS, created_at=NOW, expires_at=NOW, purchase_id="p")
        for state in ("pending", "submitted"):
            self.db.add(CryptoOrder(id=f"dup-{state}", status=state, **clone))
            with self.assertRaises(IntegrityError):
                self.db.commit()
            self.db.rollback()
        # Closed orders may repeat it: only open ones have to be told apart.
        for state in ("expired", "rejected", "approved"):
            self.db.add(CryptoOrder(id=f"dup-{state}", status=state, **clone))
            self.db.commit()

    def test_a_lost_race_for_an_amount_picks_again(self):
        # Another request takes the amount between this one's read and its
        # insert: the unique index refuses the insert and it chooses again.
        other = make_user(self.db, email="racer@test.io")
        picks = []

        def choose(free):
            if not picks:                                   # first pick: someone else inserts it first
                self.db.add(CryptoOrder(id="racer", user_id=other.id, pack="starter", credits=10, eur_cents=499,
                                        fx_rate="1.0850", fx_buffer="0.02", usdc_cents=free[0], address=ADDRESS,
                                        status="pending", created_at=NOW, expires_at=NOW + timedelta(minutes=30),
                                        purchase_id="racer"))
                self.db.flush()
            picks.append(free[0])
            return free[0]
        order = crypto_pay.create_order(
            self.db, self.user, pack="starter", credits=10, bonus_credits=0, promo=None, credit_unit=1,
            eur_cents=499, rate=crypto_pay.Rate(RATE, None, NOW), address=ADDRESS, consent={}, now=NOW, choose=choose)
        self.assertEqual(picks, [561, 561])                 # the racer's insert was rolled back with ours…
        self.assertEqual(order.usdc_cents, 561)             # …so the retry could take it
        self.assertEqual(self.db.query(CryptoOrder).count(), 1)

    def test_refused_when_every_step_is_full(self):
        buyers = self.buyers(crypto_pay.AMOUNT_STEPS * 9 + 1)
        for buyer in buyers[:-1]:
            self.as_user(buyer)
            self.create()
        self.as_user(buyers[-1])
        r = self.client.post("/crypto/orders", json=self.body())
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (503, "busy"))
        amounts = [c for (c,) in self.db.query(CryptoOrder.usdc_cents)]
        self.assertEqual(len(set(amounts)), len(amounts))


class OpenOrdersTest(ApiBase):
    def test_at_most_three_open_orders(self):
        self.assertEqual(crypto_pay.MAX_OPEN_ORDERS, 3)
        orders = [self.create() for _ in range(3)]
        r = self.client.post("/crypto/orders", json=self.body())
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "too_many_open"))
        self.assertIn("3 open crypto orders", r.json()["detail"]["message"])
        self.assertEqual(self.client.get("/crypto/orders").json()["open"], 3)
        # Another account is not held by this one's orders.
        self.as_user(make_user(self.db, email="other@test.io"))
        self.create()
        self.as_user(self.user)
        # One expires: room for one more, and only one.
        self.expire(orders[0]["id"])
        self.create()
        self.assertEqual(self.client.post("/crypto/orders", json=self.body()).status_code, 409)

    def test_an_order_waiting_for_review_counts_until_it_is_decided(self):
        waiting = self.paid_order(1)
        self.expire(waiting["id"])                          # long past its 30 minutes: still open, it has a hash
        self.create()
        self.create()
        self.assertEqual(self.client.post("/crypto/orders", json=self.body()).status_code, 409)
        self.admin()
        self.assertEqual(self.approve(waiting).status_code, 200)
        self.as_user(self.user)
        self.create()

    def test_orders_are_listed_newest_first_with_their_status(self):
        first, second = self.create(), self.create("builder")
        self.expire(first["id"])
        listed = self.client.get("/crypto/orders").json()["orders"]
        self.assertEqual([(o["id"], o["status"]) for o in listed], [(second["id"], "pending"), (first["id"], "expired")])


class UnavailableTest(ApiBase):
    TEXT = "Crypto payments temporarily unavailable"

    def assert_off(self):
        page = self.client.get("/crypto/orders")
        self.assertEqual(page.status_code, 200, page.text)
        self.assertEqual((page.json()["available"], page.json()["unavailable_text"], page.json()["packs"],
                          page.json()["rate"]), (False, self.TEXT, [], None))
        r = self.client.post("/crypto/orders", json=self.body())
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["detail"], {"error": "crypto_unavailable", "message": self.TEXT})
        self.assertEqual(self.db.query(CryptoOrder).filter(CryptoOrder.status == "pending",
                                                          CryptoOrder.expires_at > datetime.utcnow()).count(), 0)

    def test_the_words(self):
        self.assertEqual(crypto_pay.UNAVAILABLE_TEXT, self.TEXT)

    def test_no_rate_and_the_ecb_down(self):
        async def down():
            raise OSError("no route")
        with patch.object(crypto_pay, "fetch_ecb", down):
            self.assert_off()

    def test_a_rate_older_than_72_hours(self):
        async def down():
            raise OSError("no route")
        self.db.add(FxRate(pair="EURUSD", rate="1.0850", rate_date="2026-12-01",
                           fetched_at=datetime.utcnow() - timedelta(hours=72, minutes=1)))
        self.db.commit()
        with patch.object(crypto_pay, "fetch_ecb", down):
            self.assert_off()
            # One of 71 hours still serves.
            crypto_pay.reset()
            self.db.query(FxRate).update({FxRate.fetched_at: datetime.utcnow() - timedelta(hours=71)})
            self.db.commit()
            page = self.client.get("/crypto/orders").json()
            self.assertEqual((page["available"], page["rate"]["stale"]), (True, True))
            self.create()

    def test_not_configured(self):
        for missing in ({"CRYPTO_USDC_ADDRESS": ""}, {"BASE_RPC_URL": ""},
                        {"CRYPTO_USDC_ADDRESS": ADDRESS[:-1] + "0"}):
            with patch.dict(os.environ, missing):
                self.assert_off()
                quote = self.client.get("/crypto/quote").json()
                self.assertEqual((quote["enabled"], quote["available"], quote["packs"]), (False, False, []))

    def test_an_order_made_before_stays_usable(self):
        order = self.create()
        self.chain.pay(tx(1), self.row(order["id"]))

        async def down():
            raise OSError("no route")
        crypto_pay.reset()
        self.db.query(FxRate).delete()
        self.db.commit()
        with patch.object(crypto_pay, "fetch_ecb", down):
            page = self.client.get("/crypto/orders").json()
            self.assertEqual((page["available"], [o["id"] for o in page["orders"]]), (False, [order["id"]]))
            self.assertEqual(page["orders"][0]["address"], ADDRESS)
            self.assertEqual(self.submit(order["id"], tx(1)).json()["order"]["auto_check"], "match")


class AddressTest(ApiBase):
    def test_only_inside_its_owners_open_order(self):
        order = self.create()
        mine = self.client.get("/crypto/orders").json()
        self.assertEqual(mine["orders"][0]["address"], ADDRESS)
        self.assertEqual(str(mine).count(ADDRESS), 1)           # the order, nowhere else on the page
        # Not in the public answers.
        for path in ("/crypto/quote", "/credits/packs", "/credits/prices", "/health"):
            self.assertNotIn(ADDRESS.lower(), self.client.get(path).text.lower(), path)
        # Not for another account: their page has no order of mine, and mine is a 404 to them.
        self.as_user(make_user(self.db, email="other@test.io"))
        self.assertNotIn(ADDRESS, self.client.get("/crypto/orders").text)
        r = self.submit(order["id"], tx(1))
        self.assertEqual((r.status_code, r.json()["detail"]), (404, "Order not found"))
        # Not in the admin tab either.
        self.admin()
        self.assertNotIn(ADDRESS.lower(), self.client.get("/admin/crypto/orders").text.lower())
        self.assertNotIn("base.example", self.client.get("/admin/crypto/orders").text)

    def test_nothing_is_called_granted_before_an_approval(self):
        order = self.paid_order(1)
        self.assertIsNone(order["credits_granted"])
        self.assertIsNone(self.client.get("/crypto/orders").json()["orders"][0]["credits_granted"])

    def test_gone_once_the_payment_is_found(self):
        """Nothing is left to send after a match: the address and the QR code
        go, so the page cannot invite a second transfer. A hash that did not
        match keeps the address — the payment may still be on its way."""
        order = self.create()
        self.assertTrue(order["qr_svg"].startswith("data:image/svg+xml"))
        missed = self.submit(order["id"], tx(9)).json()["order"]
        self.assertEqual((missed["auto_check"], missed["address"], missed["qr_svg"], missed["can_submit"]),
                         ("not_found", ADDRESS, None, True))
        self.chain.pay(tx(1), self.row(order["id"]))
        found = self.submit(order["id"], tx(1)).json()["order"]
        self.assertEqual((found["auto_check"], found["address"], found["qr_svg"], found["can_submit"]),
                         ("match", None, None, False))
        self.assertNotIn(ADDRESS, self.client.get("/crypto/orders").text)

    def test_gone_from_an_order_once_it_closes(self):
        expired, rejected, approved = self.create(), self.paid_order(1), self.paid_order(2)
        self.expire(expired["id"])
        self.admin()
        self.assertEqual(self.client.post(f"/admin/crypto/orders/{rejected['id']}/reject",
                                          json={"reason": "Sent from a sanctioned address."}).status_code, 200)
        self.assertEqual(self.approve(approved).status_code, 200)
        self.as_user(self.user)
        self.assertNotIn(ADDRESS, self.client.get("/crypto/orders").text)

    def test_an_order_keeps_the_address_it_showed(self):
        order = self.create()
        with patch.dict(os.environ, {"CRYPTO_USDC_ADDRESS": STRANGER}):
            self.assertEqual(self.client.get("/crypto/orders").json()["orders"][0]["address"], ADDRESS)
            self.chain.pay(tx(1), self.row(order["id"]))        # paid to the address the order showed
            self.assertEqual(self.submit(order["id"], tx(1)).json()["order"]["auto_check"], "match")
            self.assertEqual(self.create()["address"], STRANGER)

    def test_responses_are_not_cached(self):
        self.assertEqual(self.client.get("/crypto/orders").headers["cache-control"], "no-store")


class TxHashTest(ApiBase):
    def test_format(self):
        order = self.create()
        for bad in ("", "0x", "abc", tx(1)[2:], tx(1) + "0", tx(1)[:-1], "0x" + "g" * 64, "0X" + "a" * 64,
                    f"https://basescan.org/tx/{tx(1)}"):
            r = self.submit(order["id"], bad)
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (400, "bad_tx_hash"), bad)
            self.assertEqual(r.json()["detail"]["message"], crypto_pay.TX_FORMAT_TEXT)
        self.assertEqual(self.row(order["id"]).status, "pending")
        self.assertEqual(self.chain.calls, [])
        self.assertEqual(crypto_pay.normalize_tx_hash("  0x" + "AB" * 32 + "\n"), "0x" + "ab" * 32)

    def test_a_matching_payment_is_stored_and_grants_nothing(self):
        order = self.create()
        self.chain.pay(tx(1), self.row(order["id"]))
        got = self.submit(order["id"], tx(1).upper().replace("0X", "0x")).json()["order"]
        self.assertEqual((got["status"], got["auto_check"], got["tx_hash"], got["can_submit"]),
                         ("submitted", "match", tx(1), False))
        self.assertEqual(got["explorer_url"], "https://basescan.org/tx/" + tx(1))
        self.assertIsNone(got["qr_svg"])
        row = self.row(order["id"])
        self.assertEqual((row.tx_from, row.tx_block_time), (PAYER, row.created_at.replace(microsecond=0) + timedelta(minutes=1)))
        # Never auto-granted: no purchase, no credits, no email — an admin decides.
        self.assertEqual((self.db.query(Purchase).count(), self.db.query(StripeEvent).count(), self.credits()), (0, 0, 0))
        self.send.assert_not_awaited()

    def test_each_verdict_is_stored(self):
        cases = {}
        for n, name in enumerate(("mismatch", "not_found", "too_early", "unreadable"), start=1):
            buyer = make_user(self.db, email=f"{name}@test.io")
            self.as_user(buyer)
            cases[name] = (n, self.create(), buyer)
        row = lambda name: self.row(cases[name][1]["id"])
        self.chain.pay(tx(1), row("mismatch"), units=crypto_pay.usdc_units(row("mismatch").usdc_cents) - 10_000)
        self.chain.pay(tx(3), row("too_early"), when=row("too_early").created_at - timedelta(minutes=5))
        for name, (n, order, buyer) in cases.items():
            self.as_user(buyer)
            self.chain.error = "the Base node answered HTTP 503" if name == "unreadable" else None
            got = self.submit(order["id"], tx(n)).json()["order"]
            self.assertEqual(got["status"], "submitted", name)
            self.assertEqual(got["auto_check"], None if name == "unreadable" else name)
            self.assertTrue(got["auto_check_detail"], name)
            self.assertTrue(got["can_submit"], name)
            self.assertEqual(self.row(order["id"]).auto_check, got["auto_check"])
        self.assertEqual(self.db.query(Purchase).count(), 0)

    def test_duplicate_hash_rejected(self):
        first = self.paid_order(1)
        other = make_user(self.db, email="other@test.io")
        self.as_user(other)
        second = self.create()
        for same in (tx(1), tx(1).upper().replace("0X", "0x")):
            r = self.submit(second["id"], same)
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "duplicate_tx"), same)
            self.assertEqual(r.json()["detail"]["message"], "This transaction hash is already attached to another order.")
        self.assertEqual((self.row(second["id"]).status, self.row(second["id"]).tx_hash), ("pending", None))
        # The same account's other order cannot take it either.
        self.as_user(self.user)
        mine = self.create()
        self.assertEqual(self.submit(mine["id"], tx(1)).status_code, 409)
        # Also once the first order is approved: a payment buys one pack.
        self.admin()
        self.assertEqual(self.approve(first).status_code, 200)
        self.as_user(other)
        self.assertEqual(self.submit(second["id"], tx(1)).status_code, 409)

    def test_the_database_refuses_a_second_order_with_a_hash(self):
        self.paid_order(1)
        other = self.row(self.create()["id"])
        other.tx_hash = tx(1)
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()

    def test_a_hash_can_be_corrected_until_one_matches(self):
        order = self.create()
        self.chain.pay(tx(2), self.row(order["id"]))
        self.assertEqual(self.submit(order["id"], tx(1)).json()["order"]["auto_check"], "not_found")   # a typo
        got = self.submit(order["id"], tx(2)).json()["order"]
        self.assertEqual((got["auto_check"], got["tx_hash"]), ("match", tx(2)))
        # The typo is free again; the matching one can no longer be replaced.
        r = self.submit(order["id"], tx(3))
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "already_matched"))
        self.assertEqual(self.row(order["id"]).tx_hash, tx(2))
        self.assertEqual(self.submit(self.create()["id"], tx(1)).status_code, 200)

    def test_the_same_hash_again_only_checks_again(self):
        order = self.create()
        first = self.submit(order["id"], tx(1)).json()["order"]            # not confirmed yet
        self.assertEqual(first["auto_check"], "not_found")
        submitted_at = self.row(order["id"]).submitted_at
        self.chain.pay(tx(1), self.row(order["id"]))
        # Also after the 30 minutes: the hash was entered in time.
        self.expire(order["id"])
        self.chain.pay(tx(1), self.row(order["id"]))
        again = self.submit(order["id"], tx(1)).json()["order"]
        self.assertEqual((again["auto_check"], again["status"]), ("match", "submitted"))
        self.assertEqual(self.row(order["id"]).submitted_at, submitted_at - timedelta(0))

    def test_expired_order(self):
        order = self.create()
        self.expire(order["id"])
        self.chain.pay(tx(1), self.row(order["id"]))           # paid in time, the hash never entered
        r = self.submit(order["id"], tx(1))
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "expired"))
        self.assertEqual(r.json()["detail"]["message"], crypto_pay.EXPIRED_TEXT)
        row = self.row(order["id"])
        self.assertEqual((row.status, row.tx_hash, row.auto_check), ("expired", None, None))
        self.assertEqual(self.chain.calls, [])                 # an expired order is not even looked up
        listed = self.client.get("/crypto/orders").json()["orders"][0]
        self.assertEqual((listed["status"], listed["can_submit"], listed["address"], listed["qr_svg"]),
                         ("expired", False, None, None))
        # An admin cannot approve it either.
        self.admin()
        r = self.approve(order, confirm_unmatched=True)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "not_reviewable"))
        # The user creates a new one; the old payment on it reads too_early.
        self.as_user(self.user)
        new = self.create()
        self.assertNotEqual(new["id"], order["id"])
        self.assertEqual(self.submit(new["id"], tx(1)).json()["order"]["auto_check"], "too_early")

    def test_expiry_is_the_exact_minute(self):
        order = self.row(self.create()["id"])
        at = order.expires_at
        self.assertTrue(crypto_pay.is_open(order, at - timedelta(seconds=1)))
        self.assertFalse(crypto_pay.is_open(order, at))
        self.assertEqual(crypto_pay.shown_status(order, at), "expired")
        with self.assertRaises(crypto_pay.OrderError) as refused:
            crypto_pay.attach_hash(self.db, order, tx(1), at)
        self.assertEqual(refused.exception.code, "expired")
        crypto_pay.attach_hash(self.db, self.row(self.create()["id"]), tx(1), datetime.utcnow())

    def test_checks_are_rate_limited_per_account(self):
        order = self.create()
        limit = rate_limit.crypto_check_limiter.limit
        codes = [self.submit(order["id"], tx(1)).status_code for _ in range(limit + 1)]
        self.assertEqual((codes[:limit], codes[limit]), ([200] * limit, 429))


# ─── Admin ───────────────────────────────────────────────────────────────────

class AdminListTest(ApiBase):
    def test_admin_only_behind_the_2fa_session(self):
        order = self.paid_order(1)
        paths = [("get", "/admin/crypto/orders"), ("post", f"/admin/crypto/orders/{order['id']}/recheck"),
                 ("post", f"/admin/crypto/orders/{order['id']}/approve"),
                 ("post", f"/admin/crypto/orders/{order['id']}/reject")]
        for method, path in paths:                              # a signed-in user who is not an admin
            r = getattr(self.client, method)(path, **({} if method == "get" else {"json": {"reason": "because"}}))
            self.assertEqual(r.status_code, 403, path)
        self.admin()
        main.app.dependency_overrides[main.admin_session] = lambda: None
        for method, path in paths:                              # an admin without a 2FA session
            r = getattr(self.client, method)(path, **({} if method == "get" else {"json": {"reason": "because"}}))
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (401, "admin_2fa_required"), path)
        self.assertEqual((self.row(order["id"]).status, self.credits()), ("submitted", 0))

    def test_approval_needs_a_fresh_code(self):
        order = self.paid_order(1)
        admin = self.admin()
        stale = main.admin_security.utcnow() - timedelta(minutes=main.admin_security.REAUTH_MINUTES + 1)
        now = main.admin_security.utcnow()
        main.app.dependency_overrides[main.admin_session] = lambda: SimpleNamespace(
            id=None, user_id=admin.id, created_at=now, last_seen_at=now, reauth_at=stale)
        self.assertEqual(self.client.get("/admin/crypto/orders").status_code, 200)
        r = self.approve(order)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (401, "reauth_required"))
        self.assertEqual((self.row(order["id"]).status, self.credits()), ("submitted", 0))

    def test_waiting_orders_first_with_what_the_admin_needs(self):
        closed = self.create()
        self.expire(closed["id"])
        waiting_for_hash = self.create("builder")
        late = self.paid_order(1, user=make_user(self.db, email="late@test.io"))
        early = self.paid_order(2, user=make_user(self.db, email="early@test.io"))
        row = self.row(early["id"])
        row.submitted_at -= timedelta(hours=3)                  # has waited longest
        self.db.commit()
        self.admin()
        page = self.client.get("/admin/crypto/orders").json()
        self.assertEqual([(o["id"], o["status"]) for o in page["items"]],
                         [(early["id"], "submitted"), (late["id"], "submitted"),
                          (waiting_for_hash["id"], "pending"), (closed["id"], "expired")])
        self.assertEqual((page["waiting"], page["has_more"]), (2, False))
        top = page["items"][0]
        self.assertEqual((top["user_email"], top["pack"], top["pack_label"], top["amount_eur"], top["auto_check"]),
                         ("early@test.io", "starter", pricing.CREDIT_PACKS["starter"]["label"], 4.99, "match"))
        self.assertEqual(top["usdc_amount"], crypto_pay.usdc_text(row.usdc_cents))
        self.assertEqual(top["explorer_url"], "https://basescan.org/tx/" + tx(2))
        self.assertEqual((top["tx_from"], top["credits"], top["bonus_credits"]), (PAYER, 10, 0))
        self.assertEqual(page["config"]["enabled"], True)
        self.assertEqual(page["config"]["problems"], [])
        self.assertEqual((page["config"]["rate"]["usd_per_eur"], page["config"]["buffer_pct"]), ("1.0850", 2.0))

    def test_filters_and_search(self):
        closed = self.create()
        self.expire(closed["id"])
        mine = self.paid_order(1)
        other_user = make_user(self.db, email="Someone@Else.io")
        theirs = self.paid_order(2, user=other_user)
        self.admin()
        ids = lambda query: [o["id"] for o in self.client.get(f"/admin/crypto/orders?{query}").json()["items"]]
        self.assertEqual(ids("status=expired"), [closed["id"]])
        self.assertEqual(set(ids("status=submitted")), {mine["id"], theirs["id"]})
        self.assertEqual(ids("q=someone@else"), [theirs["id"]])
        self.assertEqual(ids(f"q=user:{other_user.id}"), [theirs["id"]])
        self.assertEqual(ids(f"q={mine['id'][:12]}"), [mine["id"]])
        self.assertEqual(ids(f"q={tx(2).upper().replace('0X', '0x')}"), [theirs["id"]])
        self.assertEqual(ids("limit=1&offset=1"), [theirs["id"]] if ids("limit=1") == [mine["id"]] else [mine["id"]])
        self.assertEqual(self.client.get("/admin/crypto/orders?status=nope").status_code, 422)

    def test_says_what_is_missing_when_off(self):
        self.admin()
        with patch.dict(os.environ, {"CRYPTO_USDC_ADDRESS": "", "BASE_RPC_URL": ""}):
            config = self.client.get("/admin/crypto/orders").json()["config"]
        self.assertEqual(config["enabled"], False)
        self.assertEqual(config["problems"], ["CRYPTO_USDC_ADDRESS is not set", "BASE_RPC_URL is not set"])

    def test_recheck_reads_the_chain_again(self):
        self.as_user(self.user)
        order = self.create()
        self.assertEqual(self.submit(order["id"], tx(1)).json()["order"]["auto_check"], "not_found")
        self.chain.pay(tx(1), self.row(order["id"]))             # confirmed since
        admin = self.admin()
        r = self.client.post(f"/admin/crypto/orders/{order['id']}/recheck")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["order"]["auto_check"], r.json()["order"]["status"]), ("match", "submitted"))
        self.assertEqual(self.credits(), 0)                      # a re-check grants nothing either
        log = self.db.query(AdminAction).filter(AdminAction.action == "crypto_recheck").one()
        self.assertEqual((log.actor_id, log.target_user_id, log.reason), (admin.id, self.user.id, f"order {order['id']}: match"))
        # Not for an order that is not waiting for a decision.
        self.as_user(self.user)
        pending = self.create()
        self.actor = admin
        r = self.client.post(f"/admin/crypto/orders/{pending['id']}/recheck")
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "not_reviewable"))
        self.assertEqual(self.client.post("/admin/crypto/orders/nope/recheck").status_code, 404)


class ApproveTest(ApiBase):
    def test_grants_through_the_function_stripe_uses(self):
        order = self.paid_order(1)
        row = self.row(order["id"])
        admin = self.admin()
        with patch.object(main, "_apply_credit_purchase", wraps=main._apply_credit_purchase) as grant:
            r = self.approve(order)
        self.assertEqual(r.status_code, 200, r.text)
        grant.assert_called_once()
        event = grant.call_args.args[1]
        self.assertEqual((event["type"], event["id"], event["data"]["object"]["id"]),
                         ("checkout.session.completed", f"crypto_{row.id}", f"crypto_{row.id}"))
        self.assertEqual(r.json()["granted"], True)
        self.assertEqual((r.json()["credits_granted"], r.json()["bonus_credits"]), (10, 0))
        self.assertEqual((r.json()["order"]["status"], r.json()["order"]["purchase_id"]), ("approved", row.purchase_id))
        self.assertEqual(self.credits(), 10)
        # The Purchase row a card payment would have left, from what the order locked.
        p = self.db.query(Purchase).one()
        self.assertEqual((p.id, p.user_id, p.pack, p.credits_purchased, p.amount, p.currency, p.payment_status),
                         (row.purchase_id, self.user.id, "starter", 10, 499, "eur", "paid"))
        self.assertEqual((p.credits_granted, p.bonus_credits, p.amount_paid, p.paid_currency), (10, 0, 499, "eur"))
        self.assertEqual((p.presentment_amount, p.presentment_currency), (row.usdc_cents, "usdc"))
        self.assertEqual((p.stripe_session_id, p.stripe_event_id, p.stripe_payment_intent_id, p.stripe_customer_id),
                         (f"crypto_{row.id}", f"crypto_{row.id}", None, None))
        self.assertEqual((p.terms_accepted, p.terms_version, p.refund_policy_version, p.consent_text, p.accepted_at),
                         (True, TERMS_VERSION, REFUND_POLICY_VERSION, CONSENT_TEXT, row.accepted_at))
        self.assertEqual((p.purchased_at, p.created_at), (row.tx_block_time, row.created_at))
        self.assertIsNotNone(p.granted_at)
        self.assertEqual(self.db.query(StripeEvent).one().id, f"crypto_{row.id}")
        row = self.row(order["id"])
        self.assertEqual((row.status, row.decided_by), ("approved", admin.id))
        log = self.db.query(AdminAction).filter(AdminAction.action == "crypto_approve").one()
        self.assertEqual((log.actor_id, log.target_user_id, log.amount), (admin.id, self.user.id, 10))
        self.assertIn(tx(1), log.reason)
        self.assertIn("check match", log.reason)
        # It is a payment like any other in the admin's Payments list.
        paid = self.client.get("/admin/payments?status=paid").json()["items"]
        self.assertEqual([(x["id"], x["amount_eur"], x["presentment"]) for x in paid],
                         [(row.purchase_id, 4.99, {"amount": row.usdc_cents, "currency": "USDC"})])

    def test_idempotent_approve(self):
        order = self.paid_order(1)
        self.admin()
        first = self.approve(order)
        self.assertEqual((first.status_code, first.json()["granted"]), (200, True))
        for _ in range(3):
            again = self.approve(order)
            self.assertEqual(again.status_code, 200, again.text)
            self.assertEqual(again.json()["granted"], False)
            self.assertEqual((again.json()["credits_granted"], again.json()["order"]["status"]), (10, "approved"))
        self.assertEqual(self.credits(), 10)
        self.assertEqual((self.db.query(Purchase).count(), self.db.query(StripeEvent).count()), (1, 1))
        self.assertEqual(self.db.query(AdminAction).filter(AdminAction.action == "crypto_approve").count(), 1)
        self.assertEqual(self.send.await_count, 1)

    def test_the_grant_itself_is_once_only(self):
        # Whatever the route does: the same order's event applied again changes nothing.
        order = self.paid_order(1)
        self.admin()
        self.approve(order)
        row = self.row(order["id"])
        self.assertFalse(main._apply_credit_purchase(self.db, main._crypto_checkout_event(row, datetime.utcnow())))
        self.db.rollback()
        # Even with the order pushed back to "submitted" by hand, a second approval grants nothing:
        # its Purchase row and its event already exist.
        self.db.query(CryptoOrder).filter(CryptoOrder.id == row.id).update({CryptoOrder.status: "submitted"})
        self.db.commit()
        r = self.approve(order)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(self.credits(), 10)
        self.assertEqual(self.db.query(Purchase).count(), 1)

    def test_an_unmatched_payment_needs_the_admins_confirmation(self):
        self.as_user(self.user)
        order = self.create()
        row = self.row(order["id"])
        self.chain.pay(tx(1), row, units=crypto_pay.usdc_units(row.usdc_cents) + 500_000)     # 0.50 too much
        self.assertEqual(self.submit(order["id"], tx(1)).json()["order"]["auto_check"], "mismatch")
        self.admin()
        r = self.approve(order)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "not_matched"))
        self.assertEqual((self.credits(), self.db.query(Purchase).count()), (0, 0))
        for coerced in ("true", 1):
            self.assertEqual(self.approve(order, confirm_unmatched=coerced).status_code, 422)
        r = self.approve(order, confirm_unmatched=True)
        self.assertEqual((r.status_code, r.json()["granted"]), (200, True))
        self.assertEqual(self.credits(), 10)
        self.assertIn("check mismatch", self.db.query(AdminAction).filter(AdminAction.action == "crypto_approve").one().reason)

    def test_only_an_order_waiting_for_review(self):
        pending = self.create()
        rejected = self.paid_order(1)
        self.admin()
        self.client.post(f"/admin/crypto/orders/{rejected['id']}/reject", json={"reason": "Not ours."})
        for order in (pending, rejected):
            r = self.approve(order, confirm_unmatched=True)
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "not_reviewable"))
        self.assertEqual(self.approve({"id": "nope"}).status_code, 404)
        self.assertEqual((self.credits(), self.db.query(Purchase).count()), (0, 0))

    def test_a_hash_changed_since_the_admin_looked_is_not_approved(self):
        # The conditional claim names the hash the route read: if the user
        # replaces it in between, nothing is granted.
        self.as_user(self.user)
        order = self.create()
        self.submit(order["id"], tx(1))                         # not_found: may still be replaced
        self.admin()
        text = crypto_pay.usdc_text

        def swap(cents):
            # Runs right after the route read the order's hash: the row gets another one.
            self.db.query(CryptoOrder).filter(CryptoOrder.id == order["id"]).update(
                {CryptoOrder.tx_hash: tx(9)}, synchronize_session=False)
            return text(cents)
        with patch.object(crypto_pay, "usdc_text", swap):
            r = self.approve(order, confirm_unmatched=True)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "changed"))
        self.assertEqual((self.credits(), self.db.query(Purchase).count(), self.db.query(StripeEvent).count()), (0, 0, 0))
        self.assertEqual(self.db.query(AdminAction).filter(AdminAction.action == "crypto_approve").count(), 0)

    def test_an_approval_names_the_transaction_it_is_for(self):
        # The admin's list showed one hash; the user has replaced it since.
        self.as_user(self.user)
        order = self.create()
        self.submit(order["id"], tx(1))                         # not_found: may still be replaced
        self.submit(order["id"], tx(2))
        self.admin()
        url = f"/admin/crypto/orders/{order['id']}/approve"
        stale = self.client.post(url, json={"tx_hash": tx(1), "confirm_unmatched": True})
        self.assertEqual((stale.status_code, stale.json()["detail"]["error"]), (409, "changed"))
        for body in ({}, {"confirm_unmatched": True}, {"tx_hash": "0x1234"}, {"tx_hash": None}):
            self.assertEqual(self.client.post(url, json=body).status_code, 422, body)
        self.assertEqual((self.credits(), self.db.query(Purchase).count(), self.row(order["id"]).status),
                         (0, 0, "submitted"))
        # The hash it carries now, in any case of the hex, is approved.
        ok = self.client.post(url, json={"tx_hash": tx(2).upper().replace("0X", "0x"), "confirm_unmatched": True})
        self.assertEqual((ok.status_code, ok.json()["granted"]), (200, True))

    def test_new_buyer_bonus_as_for_a_card_payment(self):
        order = self.paid_order(1)
        self.admin()
        with patch.object(main, "LAUNCH_BONUS_LIMIT", 10):
            r = self.approve(order)
        bonus = main.LAUNCH_BONUS_CREDITS
        self.assertEqual((r.json()["credits_granted"], r.json()["bonus_credits"]), (10 + bonus, bonus))
        self.assertEqual(self.credits(), 10 + bonus)
        self.assertEqual(self.db.query(LaunchBonus).one().user_id, self.user.id)
        # The buyer's page says what was added, not only what the order showed.
        self.as_user(self.user)
        mine = self.client.get("/crypto/orders").json()["orders"][0]
        self.assertEqual((mine["status"], mine["total_credits"], mine["credits_granted"]), ("approved", 10, 10 + bonus))
        # A second crypto purchase is not a first payment.
        second = self.paid_order(2)
        self.admin()
        with patch.object(main, "LAUNCH_BONUS_LIMIT", 10):
            self.assertEqual(self.approve(second).json()["credits_granted"], 10)

    def test_an_account_deleted_since_gets_nothing(self):
        self.admin()                                            # before the deletion: SQLite reuses ids
        buyer = make_user(self.db, email="gone@test.io")
        order = self.paid_order(1, user=buyer)
        self.db.delete(self.db.get(User, buyer.id))             # removed behind the route's back
        self.db.commit()
        self.admin()
        r = self.approve(order)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "no_account"))
        self.assertEqual((self.db.query(Purchase).count(), self.row(order["id"]).status), (0, "submitted"))
        # Nor a newer account that was handed the same id.
        reborn = User(id=buyer.id, email="new@test.io", password_hash="x", credits=0, generations_used=0,
                      created_at=datetime.utcnow() + timedelta(seconds=5))
        self.db.add(reborn)
        self.db.commit()
        self.admin()
        self.assertEqual(self.approve(order).status_code, 409)
        self.assertEqual(self.credits(reborn), 0)
        self.as_user(reborn)
        self.assertEqual(self.client.get("/crypto/orders").json()["orders"], [])
        self.assertEqual(self.submit(order["id"], tx(1)).status_code, 404)


class ApproveRaceTest(unittest.TestCase):
    """Six approvals of one order at once, each on its own connection to a
    file SQLite: one grants, the rest answer what it did."""

    def test_six_at_once_grant_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine = create_engine(f"sqlite:///{tmp}/race.db", connect_args={"check_same_thread": False, "timeout": 30})
            Base.metadata.create_all(engine)
            Session = sessionmaker(bind=engine, autoflush=False)
            db = Session()
            buyer = make_user(db, email="buyer@test.io", email_verified=True)
            admin = make_user(db, email="owner@test.io", is_admin=True)
            now = datetime.utcnow()
            db.add(CryptoOrder(id="o1", user_id=buyer.id, pack="starter", credits=10, bonus_credits=0, eur_cents=499,
                               fx_rate="1.0850", fx_buffer="0.02", usdc_cents=561, address=ADDRESS, status="submitted",
                               tx_hash=tx(1), auto_check="match", created_at=now, expires_at=now + timedelta(minutes=30),
                               submitted_at=now, purchase_id="p1", credit_unit=1))
            db.commit()
            buyer_id, admin_id = buyer.id, admin.id
            db.close()

            def session():
                s = Session()
                try:
                    yield s
                finally:
                    s.close()

            def current_admin():
                s = Session()
                try:
                    return SimpleNamespace(id=admin_id, is_admin=True, email="owner@test.io")
                finally:
                    s.close()
            main.app.dependency_overrides[get_db] = session
            main.app.dependency_overrides[main.get_current_user] = current_admin
            trust_admin_session(main)
            rate_limit.api_limiter.reset()
            send = AsyncMock(return_value=True)
            try:
                with patch.dict(os.environ, ENV), patch.object(main, "LAUNCH_BONUS_LIMIT", 0), \
                        patch.object(main.email_sender, "send_lead_email", send):
                    client = TestClient(main.app)
                    with concurrent.futures.ThreadPoolExecutor(6) as pool:
                        answers = list(pool.map(
                            lambda _: client.post("/admin/crypto/orders/o1/approve", json={"tx_hash": tx(1)}),
                            range(6)))
            finally:
                main.app.dependency_overrides.clear()
            self.assertEqual([a.status_code for a in answers], [200] * 6, [a.text for a in answers])
            self.assertEqual(sorted(a.json()["granted"] for a in answers), [False] * 5 + [True])
            db = Session()
            self.assertEqual(db.query(User.credits).filter(User.id == buyer_id).scalar(), 10)
            self.assertEqual((db.query(Purchase).count(), db.query(StripeEvent).count()), (1, 1))
            self.assertEqual(db.query(AdminAction).filter(AdminAction.action == "crypto_approve").count(), 1)
            self.assertEqual(db.query(UserEmail).filter(UserEmail.kind == "crypto_approved").count(), 1)
            self.assertEqual(send.await_count, 1)
            db.close()
            engine.dispose()


class RejectTest(ApiBase):
    def reject(self, order, reason="The payment came from another network."):
        return self.client.post(f"/admin/crypto/orders/{order['id']}/reject", json={"reason": reason})

    def test_the_reason_reaches_the_user(self):
        order = self.paid_order(1)
        admin = self.admin()
        r = self.reject(order, "  The payment came from another network.  ")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["order"]["status"], r.json()["order"]["reject_reason"]),
                         ("rejected", "The payment came from another network."))
        self.as_user(self.user)
        mine = self.client.get("/crypto/orders").json()["orders"][0]
        self.assertEqual((mine["status"], mine["reject_reason"], mine["can_submit"], mine["tx_hash"]),
                         ("rejected", "The payment came from another network.", False, tx(1)))
        self.assertEqual((self.credits(), self.db.query(Purchase).count()), (0, 0))
        log = self.db.query(AdminAction).filter(AdminAction.action == "crypto_reject").one()
        self.assertEqual((log.actor_id, log.target_user_id), (admin.id, self.user.id))
        self.assertIn("another network", log.reason)
        self.send.assert_not_awaited()

    def test_a_reason_is_required(self):
        order = self.paid_order(1)
        self.admin()
        for body in ({}, {"reason": ""}, {"reason": "  a "}, {"reason": "x" * 501}):
            self.assertEqual(self.client.post(f"/admin/crypto/orders/{order['id']}/reject", json=body).status_code, 422)
        self.assertEqual(self.row(order["id"]).status, "submitted")

    def test_once_and_never_after_an_approval(self):
        rejected, approved = self.paid_order(1), self.paid_order(2)
        self.admin()
        self.assertEqual(self.reject(rejected).status_code, 200)
        again = self.reject(rejected, "Another reason.")
        self.assertEqual((again.status_code, again.json()["detail"]["message"]), (409, "This order is already closed."))
        self.assertEqual(self.row(rejected["id"]).reject_reason, "The payment came from another network.")
        self.assertEqual(self.approve(approved).status_code, 200)
        late = self.reject(approved)
        self.assertEqual(late.status_code, 409)
        self.assertIn("credits were granted", late.json()["detail"]["message"])
        self.assertEqual((self.row(approved["id"]).status, self.credits()), ("approved", 10))

    def test_a_rejected_order_gives_its_hash_back(self):
        # A payment entered on the wrong order: rejected there, it can be entered on the right one.
        wrong = self.paid_order(1)
        self.admin()
        self.assertEqual(self.reject(wrong, "Entered on the wrong order.").status_code, 200)
        row = self.row(wrong["id"])
        self.assertEqual((row.tx_hash, row.rejected_tx_hash), (None, tx(1)))
        self.as_user(self.user)
        right = self.create()
        self.assertEqual(self.submit(right["id"], tx(1)).status_code, 200)
        self.assertEqual(self.row(right["id"]).tx_hash, tx(1))

    def test_an_order_without_a_hash_can_be_closed_too(self):
        order = self.create()
        self.admin()
        self.assertEqual(self.reject(order, "Opened by mistake.").status_code, 200)
        self.as_user(self.user)
        r = self.submit(order["id"], tx(1))
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "closed"))


class ApprovalEmailTest(ApiBase):
    def test_approval_sends_the_account_email_once(self):
        order = self.paid_order(1)
        usdc = order["usdc_amount"]
        self.admin()
        r = self.approve(order)
        self.assertEqual(r.json()["email"], "sent")
        self.send.assert_awaited_once()
        to, subject, text, unsubscribe, one_click = self.send.await_args.args
        self.assertEqual((to, subject), ("buyer@test.io", "Your USDC payment is confirmed"))
        self.assertIn(f"We received your payment of {usdc} USDC and added 10 credits to your RPForge account.", text)
        self.assertIn("/pay-crypto", text)
        # The account emails' own footer and unsubscribe links.
        self.assertIn("You're getting this because you have an RPForge account.", text)
        self.assertIn(f"Unsubscribe: {unsubscribe}", text)
        self.assertIn("/email-updates?stop=", unsubscribe)
        self.assertIn("/emails/unsubscribe/one-click?t=", one_click)
        self.assertNotIn(ADDRESS, text)                          # the address is on /pay-crypto only
        sent = self.db.query(UserEmail).one()
        self.assertEqual((sent.user_id, sent.kind, sent.key), (self.user.id, "crypto_approved", order["id"]))
        self.assertEqual(self.approve(order).json()["email"], "already")
        self.send.assert_awaited_once()

    def test_it_names_every_credit_the_payment_granted(self):
        order = self.paid_order(1, pack="builder")
        self.admin()
        with patch.object(main, "LAUNCH_BONUS_LIMIT", 10):
            self.approve(order)
        self.assertIn(f"added {50 + main.LAUNCH_BONUS_CREDITS} credits", self.send.await_args.args[2])

    def test_a_failed_send_is_tried_again_by_the_next_approval(self):
        order = self.paid_order(1)
        self.admin()
        self.send.return_value = False
        r = self.approve(order)
        self.assertEqual((r.status_code, r.json()["granted"], r.json()["email"]), (200, True, "failed"))
        self.assertEqual((self.credits(), self.db.query(UserEmail).count()), (10, 0))    # granted all the same
        self.send.side_effect = OSError("provider down")
        self.assertEqual(self.approve(order).json()["email"], "failed")
        self.send.side_effect, self.send.return_value = None, True
        again = self.approve(order)
        self.assertEqual((again.json()["granted"], again.json()["email"]), (False, "sent"))
        self.assertEqual((self.credits(), self.db.query(UserEmail).count()), (10, 1))

    def test_not_to_an_unverified_address_or_one_that_turned_them_off(self):
        unverified = make_user(self.db, email="unverified@test.io", email_verified=False)
        opted_out = make_user(self.db, email="quiet@test.io", email_verified=True, email_opt_out_at=NOW)
        for n, (user, why) in enumerate(((unverified, "unverified"), (opted_out, "opted_out")), start=1):
            order = self.paid_order(n, user=user)
            self.admin()
            r = self.approve(order)
            self.assertEqual((r.json()["granted"], r.json()["email"]), (True, why))
            self.assertEqual(self.credits(user), 10)
        self.send.assert_not_awaited()
        self.assertEqual(self.db.query(UserEmail).count(), 0)

    def test_needs_neither_the_jobs_switch_nor_the_72_hour_gap(self):
        self.db.add(UserEmail(user_id=self.user.id, kind="inactive", key="k", sent_at=datetime.utcnow()))
        self.db.commit()
        order = self.paid_order(1)
        self.admin()
        with patch.dict(os.environ, {"LIFECYCLE_EMAILS_ENABLED": ""}):
            self.assertFalse(lifecycle_emails.enabled())
            self.assertEqual(self.approve(order).json()["email"], "sent")
        # And the job's own emails then wait their 72 hours after it.
        self.assertIn(self.user.id, lifecycle_emails._recently_emailed(self.db, datetime.utcnow()))

    def test_the_copy(self):
        facts = main._lead_facts()
        links = {"unsubscribe": "https://x/u", "one_click": "https://x/o"}
        subject, one = lifecycle_emails.compose_crypto_approved(facts, links, credits=1, usdc="0.61")
        self.assertIn("added 1 credit to your RPForge account", one)
        self.assertIn("Use it in ScriptForge", one)
        _, many = lifecycle_emails.compose_crypto_approved(facts, links, credits=63, usdc="22.07")
        self.assertIn("payment of 22.07 USDC and added 63 credits", many)
        self.assertIn("Use them in ScriptForge", many)
        self.assertNotIn("!", subject + many)


class DeletedAccountTest(ApiBase):
    def test_deleting_an_account_closes_its_orders_and_keeps_the_paid_ones(self):
        buyer = make_user(self.db, email="leaving@test.io")
        approved = self.paid_order(1, user=buyer)
        self.admin()
        self.approve(approved)
        waiting = self.paid_order(2, user=buyer)
        self.as_user(buyer)
        pending, expired = self.create(), self.create()
        self.expire(expired["id"])
        buyer_id = buyer.id
        self.admin()
        with patch.object(main.resend_contacts, "remove_contact", AsyncMock()):
            r = self.client.delete(f"/admin/users/{buyer_id}?reason=asked")
        self.assertEqual(r.status_code, 200, r.text)
        self.db.expire_all()
        left = {o.id: o for o in self.db.query(CryptoOrder)}
        # Orders no payment was ever entered on are gone; the two with a hash stay as the record.
        self.assertEqual(set(left), {approved["id"], waiting["id"]})
        self.assertEqual(left[approved["id"]].status, "approved")
        closed = left[waiting["id"]]
        self.assertEqual((closed.status, closed.reject_reason, closed.tx_hash, closed.rejected_tx_hash),
                         ("rejected", crypto_pay.ACCOUNT_DELETED_REASON, None, tx(2)))
        # Nothing is left open, so nothing can be approved for an account that is gone.
        r = self.approve(waiting, confirm_unmatched=True)
        self.assertEqual(r.status_code, 409)
        listed = self.client.get(f"/admin/crypto/orders?q={waiting['id']}").json()["items"]
        self.assertEqual([(o["status"], o["user_email"]) for o in listed], [("rejected", None)])


# ─── Copy the page shows ─────────────────────────────────────────────────────

class CopyTest(unittest.TestCase):
    def test_the_warning_is_the_owners_sentence(self):
        self.assertEqual(crypto_pay.WARNING_TEXT,
                         "Send USDC on the Base network only. Send the exact amount. "
                         "Other coins or networks can't be recovered.")

    def test_the_frontend_holds_the_same_words(self):
        source = (ROOT / "frontend-react" / "src" / "lib" / "cryptoPay.ts").read_text()
        for text in (crypto_pay.WARNING_TEXT, crypto_pay.UNAVAILABLE_TEXT):
            self.assertIn(text.replace("'", "\\'"), source.replace("\u2019", "'"))
        self.assertIn(crypto_pay.EXPLORER_TX_URL, source)

    def test_calm_copy(self):
        for text in (crypto_pay.WARNING_TEXT, crypto_pay.UNAVAILABLE_TEXT, crypto_pay.EXPIRED_TEXT,
                     crypto_pay.DUPLICATE_TEXT, crypto_pay.TX_FORMAT_TEXT):
            self.assertNotIn("!", text)

    def test_privacy_policy_says_what_a_crypto_payment_stores(self):
        from test_leads import legal_section
        text = legal_section("Payment and consent records")
        for phrase in ("USDC", "transaction hash", "the address it was sent from", "exchange rate",
                       "the Base network", "public"):
            self.assertIn(phrase, text)
        self.assertIn("European Central Bank", text)
        providers = legal_section("Providers and sharing")
        self.assertIn("Base network node", providers)
        emails = legal_section("Emails about your account")
        self.assertIn("payment in USDC is approved", emails)


if __name__ == "__main__":
    unittest.main(verbosity=2)
