"""Paying for a credit pack with USDC on Base (2026-12-09).

A signed-in user picks a pack on /pay-crypto and gets an order: the exact
USDC amount, the address to send it to, 30 minutes. They send it from their
own wallet and enter the transaction hash; the server reads that transaction
from the Base network and stores what it found (`auto_check`). An admin then
approves or rejects the order in Admin → Crypto payments. Nothing here grants
a credit: approval goes through main._apply_credit_purchase, the function the
Stripe webhook uses, and only an admin starts it.

No price lives in this file. The pack, its EUR price, its credits and its
promo bonus come from pricing.py through the same calls /credits/purchase
makes (main.create_crypto_order), so a changed price or a new promo is the
crypto price too, with no change here. This module turns that EUR price into
USDC:

    usdc = eur × rate × (1 + CRYPTO_FX_BUFFER), rounded UP to the next 0.10,
           plus a random 0.01–0.09 that no other open order has

`rate` is the ECB's daily euro reference rate for the US dollar, read at most
every RATE_TTL (12 h) and kept in the database (fx_rates). When the ECB cannot
be read the last rate serves until it is RATE_MAX_AGE (72 h) old; after that
there is no rate and new orders are refused with UNAVAILABLE_TEXT.

Read-only by construction: there is no private key, no signing and no
transaction sent anywhere in this codebase. The Base node (BASE_RPC_URL) is
asked three things — its chain id, a transaction's receipt and a block's
header — and rpc_call refuses any other method (READ_METHODS).

The order's rules:
  - an order is open while it is `pending` and not past `expires_at`, or
    `submitted` and not yet decided; at most MAX_OPEN_ORDERS per account, and
    no two open orders share an amount (a unique index, models.CryptoOrder);
  - a hash must be entered before `expires_at`; an order that expires without
    one can no longer be used;
  - a hash belongs to one order (unique over all of them); a rejected order
    gives its hash back;
  - the transaction matches when it succeeded, carries a USDC Transfer to the
    order's address of exactly the order's amount, and was confirmed no
    earlier than the order was created and no later than BLOCK_GRACE (2 h)
    after it expired.
"""
from __future__ import annotations

import logging
import os
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from typing import Any, Awaitable, Callable, Optional

import httpx
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import CryptoOrder, FxRate, User

logger = logging.getLogger("rpforge")

# ─── Config ──────────────────────────────────────────────────────────────────

NETWORK_NAME = "Base"
BASE_CHAIN_ID = 8453
# Native USDC on Base, issued by Circle — copied from Circle's "USDC Contract
# Addresses" page (https://developers.circle.com/stablecoins/usdc-contract-addresses,
# row "Base", read 2026-12-09). Not the bridged USDbC, which is another token
# at another address. tests/test_crypto_pay.py checks the copy against the
# address's own EIP-55 checksum.
USDC_CONTRACT = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
# USDC's smallest unit is 0.000001 (the contract's decimals() is 6).
USDC_DECIMALS = 6
EXPLORER_TX_URL = "https://basescan.org/tx/"

# The rate below converts from euros, so orders exist only while pricing.py
# prices in them (main._crypto_rate).
PRICE_CURRENCY = "eur"
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
ECB_MAX_BYTES = 200_000          # the file is under 2 KB
RATE_PAIR = "EURUSD"
RATE_TTL = timedelta(hours=12)
RATE_MAX_AGE = timedelta(hours=72)
# After a failed read the ECB is not asked again for this long: without it
# every page view while the ECB is down would wait for a timeout.
RATE_RETRY_AFTER = timedelta(minutes=10)
# EUR/USD has stayed between 0.82 and 1.60 since the euro exists. A figure
# outside these bounds is a broken file, not a rate.
RATE_BOUNDS = (Decimal("0.5"), Decimal("2.5"))

DEFAULT_FX_BUFFER = Decimal("0.02")
ORDER_TTL = timedelta(minutes=30)
BLOCK_GRACE = timedelta(hours=2)
MAX_OPEN_ORDERS = 3
# Nine endings (0.01–0.09) per 0.10 step. When all nine of a step are taken by
# open orders the next step up is used, at most this many steps (45 open
# orders of one price, 0.40 USDC above the first step at worst).
AMOUNT_STEPS = 5
ORDERS_SHOWN = 20

OPEN = ("pending", "submitted")
AUTO_CHECKS = ("match", "mismatch", "not_found", "too_early")

# Shown as they are; tests/test_crypto_pay.py and the frontend's
# tests/cryptoPay.test.mjs hold lib/cryptoPay.ts to the same words.
UNAVAILABLE_TEXT = "Crypto payments temporarily unavailable"
WARNING_TEXT = ("Send USDC on the Base network only. Send the exact amount. "
                "Other coins or networks can't be recovered.")
EXPIRED_TEXT = "This order expired before a transaction hash was entered. Create a new order."
DUPLICATE_TEXT = "This transaction hash is already attached to another order."
TX_FORMAT_TEXT = "Enter the transaction hash: 0x followed by 64 characters (0-9, a-f)."

_HTTP_TIMEOUT = 8.0
_RPC_TIMEOUT = 10.0
RPC_MAX_BYTES = 4_000_000         # a receipt with every log of a large transaction

_ADDRESS_RE = re.compile(r"0x[0-9a-fA-F]{40}")
_TX_RE = re.compile(r"0x[0-9a-fA-F]{64}")
_WORD_RE = re.compile(r"0x[0-9a-f]{64}")


# ─── Keccak-256, for addresses and the Transfer topic ────────────────────────
# Ethereum's hash is the original Keccak, not NIST SHA-3 (hashlib.sha3_256
# pads differently), and nothing in requirements.txt has it. It is used only
# on a few short strings: an address's checksum (EIP-55) and the event
# signature below. The tests check it against published vectors and, with
# SHA-3's padding, against hashlib over inputs of every length up to 300.

_MASK64 = (1 << 64) - 1
_ROUND_CONSTANTS = (
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
)
# Rotation of lane (x, y): _ROTATION[x][y].
_ROTATION = (
    (0, 36, 3, 41, 18),
    (1, 44, 10, 45, 2),
    (62, 6, 43, 15, 61),
    (28, 55, 25, 21, 56),
    (27, 20, 39, 8, 14),
)
_KECCAK_RATE = 136


def _rol(value: int, shift: int) -> int:
    return ((value << shift) | (value >> (64 - shift))) & _MASK64 if shift else value


def _keccak_f(a: "list[int]") -> None:
    for rc in _ROUND_CONSTANTS:
        c = [a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
        for i in range(25):
            a[i] ^= d[i % 5]
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                b[y + 5 * ((2 * x + 3 * y) % 5)] = _rol(a[x + 5 * y], _ROTATION[x][y])
        for y in range(5):
            row = b[5 * y:5 * y + 5]
            for x in range(5):
                a[x + 5 * y] = row[x] ^ (~row[(x + 1) % 5] & _MASK64 & row[(x + 2) % 5])
        a[0] ^= rc


def _sponge(data: bytes, pad: int) -> bytes:
    """The 256-bit sponge over Keccak-f[1600]. `pad` is the one thing that
    tells Keccak-256 (0x01) from SHA3-256 (0x06) — which is how the tests
    check the permutation against hashlib."""
    padded = bytearray(data)
    padded.append(pad)
    while len(padded) % _KECCAK_RATE:
        padded.append(0)
    padded[-1] |= 0x80
    state = [0] * 25
    for start in range(0, len(padded), _KECCAK_RATE):
        for i in range(_KECCAK_RATE // 8):
            state[i] ^= int.from_bytes(padded[start + 8 * i:start + 8 * i + 8], "little")
        _keccak_f(state)
    return b"".join(lane.to_bytes(8, "little") for lane in state[:4])


def keccak256(data: bytes) -> bytes:
    return _sponge(data, 0x01)


def checksum_address(address: str) -> str:
    """An address in its EIP-55 form: the capitals are a checksum of the
    address itself, which wallets check when one is pasted."""
    body = address[2:].lower()
    digest = keccak256(body.encode("ascii")).hex()
    return "0x" + "".join(ch.upper() if ch in "abcdef" and int(digest[i], 16) >= 8 else ch
                          for i, ch in enumerate(body))


# keccak256("Transfer(address,address,uint256)"): topic 0 of every ERC-20 transfer.
TRANSFER_TOPIC = "0x" + keccak256(b"Transfer(address,address,uint256)").hex()


# ─── What the environment sets ───────────────────────────────────────────────

def _address_problem(raw: str) -> Optional[str]:
    if not raw:
        return "CRYPTO_USDC_ADDRESS is not set"
    if not _ADDRESS_RE.fullmatch(raw):
        return "CRYPTO_USDC_ADDRESS is not an address (0x and 40 hex characters)"
    if int(raw, 16) == 0 or raw.lower() == USDC_CONTRACT.lower():
        return "CRYPTO_USDC_ADDRESS is not a wallet address"
    body = raw[2:]
    if body not in (body.lower(), body.upper()) and checksum_address(raw) != raw:
        # Mixed case is a checksum: one wrong character and it no longer holds.
        return "CRYPTO_USDC_ADDRESS fails its checksum — it has a typo"
    return None


def receiving_address() -> Optional[str]:
    """CRYPTO_USDC_ADDRESS in its checksum form, or None when it is missing or
    not a sound address. A mixed-case value whose capitals are not its
    checksum is refused: payments to a mistyped address are gone for good."""
    raw = (os.getenv("CRYPTO_USDC_ADDRESS") or "").strip()
    return None if _address_problem(raw) else checksum_address(raw)


def rpc_url() -> Optional[str]:
    url = (os.getenv("BASE_RPC_URL") or "").strip()
    return url if url.startswith(("https://", "http://")) else None


def fx_buffer() -> Decimal:
    """CRYPTO_FX_BUFFER as a share (0.02 = 2 %), read on every call. A value
    that is not a number from 0 up to 0.5 is the default: a typo must not
    move a price."""
    raw = (os.getenv("CRYPTO_FX_BUFFER") or "").strip()
    if not raw:
        return DEFAULT_FX_BUFFER
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return DEFAULT_FX_BUFFER
    return value if value.is_finite() and 0 <= value < Decimal("0.5") else DEFAULT_FX_BUFFER


def config_problems() -> "list[str]":
    """Why crypto payments are off, in the owner's terms (Admin → Crypto
    payments shows it; a user only ever reads UNAVAILABLE_TEXT)."""
    problems = []
    address = _address_problem((os.getenv("CRYPTO_USDC_ADDRESS") or "").strip())
    if address:
        problems.append(address)
    if rpc_url() is None:
        problems.append("BASE_RPC_URL is not set")
    return problems


def configured() -> bool:
    """Both an address to be paid at and a node to check payments on."""
    return not config_problems()


# ─── The rate ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Rate:
    rate: Decimal                 # US dollars for one euro
    date: Optional[str]           # the day the ECB gives it for
    fetched_at: datetime
    stale: bool = False           # older than RATE_TTL: the ECB could not be read


# One <Cube currency='USD' rate='1.0492'/> inside <Cube time='2026-12-08'>.
# Read with two bounded patterns, never an XML parser: the file is fetched
# from outside, and nothing but these two attributes is wanted from it.
_ECB_USD_RE = re.compile(r"<Cube[ \t]+currency=['\"]USD['\"][ \t]+rate=['\"](\d{1,4}(?:\.\d{1,8})?)['\"]")
_ECB_DATE_RE = re.compile(r"<Cube[ \t]+time=['\"](\d{4}-\d{2}-\d{2})['\"]")


def parse_ecb(xml: str) -> "tuple[Decimal, Optional[str]]":
    """(USD per EUR, the ECB's date) from eurofxref-daily.xml. ValueError when
    the file has no dollar rate or one outside RATE_BOUNDS."""
    found = _ECB_USD_RE.search(xml)
    if not found:
        raise ValueError("no USD rate in the ECB file")
    rate = Decimal(found.group(1))
    if not RATE_BOUNDS[0] < rate < RATE_BOUNDS[1]:
        raise ValueError("the ECB file's USD rate is out of bounds")
    day = _ECB_DATE_RE.search(xml)
    return rate, day.group(1) if day else None


async def fetch_ecb() -> "tuple[Decimal, Optional[str]]":
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.get(ECB_URL)
    resp.raise_for_status()
    if len(resp.content) > ECB_MAX_BYTES:
        raise ValueError("the ECB file is too large")
    return parse_ecb(resp.text)


_last_failed_at: Optional[datetime] = None
# A read of the ECB is in flight. The pricing page's quote is public, so many
# requests can find the stored rate too old at the same moment: one of them
# reads the ECB, the others take what is stored meanwhile.
_fetching = False


def reset() -> None:
    """Forget the last failed ECB read, a read in flight and the node already
    asked for its chain id (the tests' reset)."""
    global _last_failed_at, _fetching
    _last_failed_at = None
    _fetching = False
    _BASE_NODES.clear()


def _as_rate(row: FxRate, now: datetime) -> Rate:
    return Rate(Decimal(row.rate), row.rate_date, row.fetched_at, stale=now - row.fetched_at >= RATE_TTL)


def _store_rate(db: Session, rate: Decimal, day: Optional[str], now: datetime) -> None:
    values = {"rate": str(rate), "rate_date": day, "fetched_at": now}
    if db.query(FxRate).filter(FxRate.pair == RATE_PAIR).update(values, synchronize_session=False):
        db.commit()
        return
    try:
        db.add(FxRate(pair=RATE_PAIR, **values))
        db.commit()
    except IntegrityError:        # another request stored the first rate meanwhile
        db.rollback()
        db.query(FxRate).filter(FxRate.pair == RATE_PAIR).update(values, synchronize_session=False)
        db.commit()


def stored_rate(db: Session, now: datetime) -> Optional[Rate]:
    """The rate in the database as it is, whatever its age — for the admin
    tab; never fetches."""
    row = db.query(FxRate).filter(FxRate.pair == RATE_PAIR).first()
    return _as_rate(row, now) if row is not None else None


Fetcher = Callable[[], Awaitable["tuple[Decimal, Optional[str]]"]]


async def current_rate(db: Session, now: datetime, fetch: Optional[Fetcher] = None) -> Optional[Rate]:
    """The rate an order made now is priced at, or None when there is none:
    the stored one while it is younger than RATE_TTL; else a fresh read of the
    ECB; else, when that fails, the stored one while it is younger than
    RATE_MAX_AGE. One read of the ECB at a time: a request that finds another's
    in flight takes the stored rate as if the read had failed."""
    global _last_failed_at, _fetching
    row = db.query(FxRate).filter(FxRate.pair == RATE_PAIR).first()
    if row is not None and now - row.fetched_at < RATE_TTL:
        return _as_rate(row, now)
    if not _fetching and (_last_failed_at is None or now - _last_failed_at >= RATE_RETRY_AFTER):
        _fetching = True
        try:
            rate, day = await (fetch or fetch_ecb)()
            _store_rate(db, rate, day, now)
            _last_failed_at = None
            return Rate(rate, day, now)
        except Exception as e:
            db.rollback()
            _last_failed_at = now
            logger.warning("crypto.rate_fetch_failed error=%s", type(e).__name__)
            row = db.query(FxRate).filter(FxRate.pair == RATE_PAIR).first()
        finally:
            _fetching = False
    if row is not None and now - row.fetched_at < RATE_MAX_AGE:
        return _as_rate(row, now)
    return None


# ─── The amount ──────────────────────────────────────────────────────────────

def usdc_base_cents(eur_cents: int, rate: Decimal, buffer: Decimal) -> int:
    """eur × rate × (1 + buffer) rounded UP to the next 0.10 USDC, in USDC
    cents — the amount before its unique ending."""
    usd = Decimal(eur_cents) * rate * (1 + buffer) / 100
    return int((usd * 10).to_integral_value(rounding=ROUND_CEILING)) * 10


def usdc_units(usdc_cents: int) -> int:
    """USDC cents as the token's own integer (6 decimals): what a Transfer carries."""
    return usdc_cents * 10 ** (USDC_DECIMALS - 2)


def usdc_text(usdc_cents: int) -> str:
    return f"{usdc_cents // 100}.{usdc_cents % 100:02d}"


def _units_text(units: int) -> str:
    """A token integer in words: 5430000 → '5.43', 5430001 → '5.430001'."""
    whole, frac = divmod(units, 10 ** USDC_DECIMALS)
    digits = f"{frac:0{USDC_DECIMALS}d}".rstrip("0")
    return f"{whole}.{digits.ljust(2, '0')}"


# ─── Reading a transaction (read-only) ───────────────────────────────────────

READ_METHODS = frozenset({"eth_chainId", "eth_getTransactionReceipt", "eth_getBlockByNumber"})


class RpcError(Exception):
    """The node could not be read. Its text is safe to show: it never holds
    the node's address, which may carry an API key."""


async def rpc_call(method: str, params: list) -> Any:
    """One JSON-RPC read from the Base node. Any method outside READ_METHODS
    is refused before a request is made."""
    if method not in READ_METHODS:
        raise RpcError(f"{method} is not a read this server makes")
    url = rpc_url()
    if url is None:
        raise RpcError("no Base node is configured")
    try:
        async with httpx.AsyncClient(timeout=_RPC_TIMEOUT) as client:
            resp = await client.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        status, size = resp.status_code, len(resp.content)
        body = resp.json() if status == 200 and size <= RPC_MAX_BYTES else None
    except Exception as e:
        # Never the exception's own text: httpx puts the URL in it.
        raise RpcError(f"the Base node could not be reached ({type(e).__name__})") from None
    if status != 200:
        raise RpcError(f"the Base node answered HTTP {status}")
    if size > RPC_MAX_BYTES:
        raise RpcError("the Base node's answer was too large")
    if not isinstance(body, dict) or body.get("error") or "result" not in body:
        raise RpcError("the Base node answered with an error")
    return body["result"]


RpcCall = Callable[[str, list], Awaitable[Any]]
# Nodes already asked for their chain id, by URL: asked once per process.
_BASE_NODES: "set[str]" = set()


async def _require_base(call: RpcCall) -> None:
    """The node must be Base mainnet: on any other chain the USDC contract's
    address means nothing."""
    key = rpc_url() or ""
    if key in _BASE_NODES:
        return
    chain = await call("eth_chainId", [])
    if not isinstance(chain, str) or _hex_int(chain) != BASE_CHAIN_ID:
        raise RpcError("BASE_RPC_URL is not a Base mainnet node")
    _BASE_NODES.add(key)


def _hex_int(value: Any) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]{1,64}", value):
        raise ValueError("not a hex quantity")
    return int(value, 16)


@dataclass(frozen=True)
class Transfer:
    sender: str
    value: int                    # in the token's smallest unit


def usdc_transfers(receipt: Any, to: str, contract: str = USDC_CONTRACT) -> "list[Transfer]":
    """Every USDC Transfer to `to` in a transaction receipt's logs: a log of
    the USDC contract itself whose topics are the Transfer signature, a
    sender and exactly `to`, and whose data is one 32-byte amount. Anything
    shaped otherwise is skipped — another token, another recipient, an
    Approval, a log the node marks removed."""
    logs = receipt.get("logs") if isinstance(receipt, dict) else None
    if not isinstance(logs, list):
        return []
    recipient = "0x" + "0" * 24 + to[2:].lower()
    out = []
    for log in logs:
        if not isinstance(log, dict) or log.get("removed") is True:
            continue
        if str(log.get("address") or "").lower() != contract.lower():
            continue
        topics = log.get("topics")
        if not isinstance(topics, list) or len(topics) != 3:
            continue
        topics = [t.lower() if isinstance(t, str) else "" for t in topics]
        if topics[0] != TRANSFER_TOPIC or topics[2] != recipient or not _WORD_RE.fullmatch(topics[1]):
            continue
        data = log.get("data")
        if not isinstance(data, str) or not _WORD_RE.fullmatch(data.lower()):
            continue
        out.append(Transfer(checksum_address("0x" + topics[1][26:]), int(data, 16)))
    return out


@dataclass(frozen=True)
class Verdict:
    """What the chain says about a hash for one order. `result` is one of
    AUTO_CHECKS, or None when the chain could not be read; `detail` says it
    in words (shown to the user and the admin)."""
    result: Optional[str]
    detail: str
    block_time: Optional[datetime] = None
    sender: Optional[str] = None


def _when(dt: datetime) -> str:
    return f"{dt.day} {dt:%b %Y %H:%M} UTC"


def judge(receipt: Any, block_time: Optional[datetime], *, usdc_cents: int, address: str,
          created_at: datetime, expires_at: datetime) -> Verdict:
    """The verdict on a receipt (None: the node knows no such transaction) and
    the time of its block. Pure."""
    if receipt is None:
        return Verdict("not_found", "No transaction with this hash was found on Base. It may not be "
                                    "confirmed yet, or the hash may be mistyped.")
    if not isinstance(receipt, dict) or block_time is None:
        return Verdict(None, "The transaction could not be read from the network.")
    try:
        succeeded = _hex_int(receipt.get("status")) == 1
    except ValueError:
        succeeded = False
    if not succeeded:
        return Verdict("mismatch", "The transaction failed on the network, so nothing was sent.", block_time)
    transfers = usdc_transfers(receipt, address)
    if not transfers:
        return Verdict("mismatch", "This transaction sends no USDC on Base to our address. Another coin, "
                                   "network or address was used.", block_time)
    want = usdc_units(usdc_cents)
    exact = next((t for t in transfers if t.value == want), None)
    shown = exact or max(transfers, key=lambda t: t.value)
    sent = f"{_units_text(shown.value)} USDC"
    asked = f"{usdc_text(usdc_cents)} USDC"
    # A block's time is whole seconds: the order's is cut to its own second.
    if block_time < created_at.replace(microsecond=0):
        other = "" if exact else f" The order asks for exactly {asked}."
        return Verdict("too_early", f"This transaction was confirmed on {_when(block_time)}, before this order "
                                    f"was created. It sent {sent}.{other}", block_time, shown.sender)
    if exact is None:
        return Verdict("mismatch", f"This transaction sent {sent}. The order asks for exactly {asked}.",
                       block_time, shown.sender)
    if block_time > expires_at + BLOCK_GRACE:
        return Verdict("mismatch", f"This transaction was confirmed on {_when(block_time)}, after the order's "
                                   "payment window had closed.", block_time, shown.sender)
    return Verdict("match", f"{asked} arrived at our address, confirmed on {_when(block_time)}.",
                   block_time, exact.sender)


async def verify(tx_hash: str, *, usdc_cents: int, address: str, created_at: datetime, expires_at: datetime,
                 call: Optional[RpcCall] = None) -> Verdict:
    """Read `tx_hash` from the Base node and judge it for an order. Never
    raises: a node that cannot be read is a Verdict with no result."""
    call = call or rpc_call
    try:
        await _require_base(call)
        receipt = await call("eth_getTransactionReceipt", [tx_hash])
        if receipt is None:
            return judge(None, None, usdc_cents=usdc_cents, address=address,
                         created_at=created_at, expires_at=expires_at)
        if not isinstance(receipt, dict) or str(receipt.get("transactionHash") or "").lower() != tx_hash:
            raise RpcError("the Base node answered with another transaction")
        block = await call("eth_getBlockByNumber", [receipt.get("blockNumber"), False])
        if not isinstance(block, dict):
            raise RpcError("the Base node did not return the transaction's block")
        block_time = datetime.utcfromtimestamp(_hex_int(block.get("timestamp")))
    except RpcError as e:
        return Verdict(None, f"The network could not be read just now: {e}.")
    except (ValueError, OverflowError, OSError):
        return Verdict(None, "The network could not be read just now: the Base node's answer made no sense.")
    return judge(receipt, block_time, usdc_cents=usdc_cents, address=address,
                 created_at=created_at, expires_at=expires_at)


# ─── Orders ──────────────────────────────────────────────────────────────────

class OrderError(Exception):
    """A refusal the user reads: `code` for the page, `message` in words."""

    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def grant_ref(order_id: str) -> str:
    """The id an approved order's grant is recorded under — as the Purchase
    row's session and the processed event. No Stripe id starts like this."""
    return f"crypto_{order_id}"


def normalize_tx_hash(raw: Optional[str]) -> Optional[str]:
    """A transaction hash as it is stored (lower case), or None when the text
    is not one: 0x and 64 hex characters."""
    value = (raw or "").strip()
    return value.lower() if _TX_RE.fullmatch(value) else None


def is_open(order: CryptoOrder, now: datetime) -> bool:
    return order.status == "submitted" or (order.status == "pending" and now < order.expires_at)


def shown_status(order: CryptoOrder, now: datetime) -> str:
    """The order's status as of `now`: a pending order past its time is
    expired whether or not a sweep has written it yet."""
    return "expired" if order.status == "pending" and now >= order.expires_at else order.status


def _open_filter(now: datetime):
    return or_(CryptoOrder.status == "submitted",
               and_(CryptoOrder.status == "pending", CryptoOrder.expires_at > now))


def expire_due(db: Session, now: datetime) -> int:
    """Pending orders past their time become `expired` (which also frees
    their amounts). The caller commits."""
    return db.query(CryptoOrder).filter(CryptoOrder.status == "pending", CryptoOrder.expires_at <= now).update(
        {CryptoOrder.status: "expired"}, synchronize_session=False)


def _own(user: User):
    """A user's own orders. Rows from before the account was created are left
    out: SQLite hands a deleted account's id to the next signup, and orders
    are payment records that outlive their account."""
    mine = [CryptoOrder.user_id == user.id]
    if user.created_at is not None:
        mine.append(CryptoOrder.created_at >= user.created_at)
    return mine


def open_count(db: Session, user: User, now: datetime) -> int:
    return db.query(func.count(CryptoOrder.id)).filter(*_own(user), _open_filter(now)).scalar() or 0


def counts(db: Session, user: User, now: datetime) -> dict:
    """How many orders the account has, and how many of them wait for its
    payment or for the review: the Account page's entry. Numbers only."""
    own = db.query(func.count(CryptoOrder.id)).filter(*_own(user))
    return {
        "total": own.scalar() or 0,
        "pending": own.filter(CryptoOrder.status == "pending", CryptoOrder.expires_at > now).scalar() or 0,
        "submitted": own.filter(CryptoOrder.status == "submitted").scalar() or 0,
    }


def orders_of(db: Session, user: User, limit: int = ORDERS_SHOWN) -> "list[CryptoOrder]":
    return (db.query(CryptoOrder).filter(*_own(user))
            .order_by(CryptoOrder.created_at.desc(), CryptoOrder.id.desc()).limit(limit).all())


def order_of(db: Session, user: User, order_id: str) -> Optional[CryptoOrder]:
    return db.query(CryptoOrder).filter(CryptoOrder.id == order_id, *_own(user)).first()


def create_order(db: Session, user: User, *, pack: str, credits: int, bonus_credits: int, promo: Optional[str],
                 credit_unit: int, eur_cents: int, rate: Rate, address: str, consent: dict, now: datetime,
                 choose: Callable[[list], int] = secrets.choice) -> CryptoOrder:
    """A new order for `pack` at the facts the caller read from pricing.py.
    Refuses a fourth open order; picks an amount no open order has (the
    unique index settles a race: the loser picks again)."""
    buffer = fx_buffer()
    base = usdc_base_cents(eur_cents, rate.rate, buffer)
    for step in range(AMOUNT_STEPS):
        low = base + step * 10
        for _attempt in range(4):
            expire_due(db, now)
            # One account's orders are made one at a time (a row lock on
            # Postgres), so two requests cannot both be its third.
            db.query(User.id).filter(User.id == user.id).with_for_update().first()
            if open_count(db, user, now) >= MAX_OPEN_ORDERS:
                db.commit()
                raise OrderError("too_many_open", f"You have {MAX_OPEN_ORDERS} open crypto orders. Wait for one "
                                                  "of them to be reviewed or to expire before you create another.")
            taken = {cents for (cents,) in db.query(CryptoOrder.usdc_cents).filter(
                CryptoOrder.status.in_(OPEN), CryptoOrder.usdc_cents > low, CryptoOrder.usdc_cents < low + 10)}
            free = [low + ending for ending in range(1, 10) if low + ending not in taken]
            if not free:
                db.commit()
                break
            order = CryptoOrder(
                id=secrets.token_hex(16), user_id=user.id, pack=pack, credits=credits,
                bonus_credits=bonus_credits, promo=promo, credit_unit=credit_unit, eur_cents=eur_cents,
                fx_rate=str(rate.rate), fx_date=rate.date, fx_buffer=str(buffer), usdc_cents=choose(free),
                address=address, status="pending", created_at=now, expires_at=now + ORDER_TTL,
                purchase_id=secrets.token_hex(16), accepted_at=now, **consent)
            db.add(order)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                continue
            return order
    raise OrderError("busy", "Too many crypto orders are open right now. Try again in a few minutes.", 503)


def attach_hash(db: Session, order: CryptoOrder, tx_hash: str, now: datetime) -> None:
    """Bind a (normalised) hash to an order, committed before the chain is
    asked. A pending order takes one until it expires; a submitted order
    whose hash did not match may take another (a mistyped hash can be
    corrected). The same hash again changes nothing — it is only checked
    again."""
    if order.status == "pending":
        if now >= order.expires_at:
            expire_due(db, now)
            db.commit()
            raise OrderError("expired", EXPIRED_TEXT)
    elif order.status == "submitted":
        if order.tx_hash == tx_hash:
            return
        if order.auto_check == "match":
            raise OrderError("already_matched", "This order already has a payment that matches. "
                                                "It is waiting for review.")
    elif order.status == "expired":
        raise OrderError("expired", EXPIRED_TEXT)
    else:
        raise OrderError("closed", "This order is closed.")
    if db.query(CryptoOrder.id).filter(CryptoOrder.tx_hash == tx_hash, CryptoOrder.id != order.id).first():
        raise OrderError("duplicate_tx", DUPLICATE_TEXT)
    try:
        taken = db.query(CryptoOrder).filter(CryptoOrder.id == order.id, _open_filter(now)).update({
            CryptoOrder.tx_hash: tx_hash, CryptoOrder.status: "submitted",
            CryptoOrder.submitted_at: func.coalesce(CryptoOrder.submitted_at, now),
            CryptoOrder.auto_check: None, CryptoOrder.auto_check_detail: None, CryptoOrder.checked_at: None,
            CryptoOrder.tx_block_time: None, CryptoOrder.tx_from: None}, synchronize_session=False)
        db.commit()
    except IntegrityError:            # the same hash landed on another order meanwhile
        db.rollback()
        raise OrderError("duplicate_tx", DUPLICATE_TEXT) from None
    db.refresh(order)
    if not taken:
        raise OrderError("closed", EXPIRED_TEXT if order.status == "expired" else "This order is closed.")


def record_verdict(db: Session, order: CryptoOrder, tx_hash: str, verdict: Verdict, now: datetime) -> None:
    """Store what the chain said — only while the order still waits with that
    same hash (a slow answer about a hash since replaced, or about an order
    since decided, is dropped)."""
    db.query(CryptoOrder).filter(CryptoOrder.id == order.id, CryptoOrder.status == "submitted",
                                 CryptoOrder.tx_hash == tx_hash).update({
        CryptoOrder.auto_check: verdict.result, CryptoOrder.auto_check_detail: verdict.detail,
        CryptoOrder.checked_at: now, CryptoOrder.tx_block_time: verdict.block_time,
        CryptoOrder.tx_from: verdict.sender}, synchronize_session=False)
    db.commit()
    db.refresh(order)


async def check_order(db: Session, order: CryptoOrder, now: datetime, call: Optional[RpcCall] = None) -> Verdict:
    """Read the order's hash from the chain and store the verdict."""
    tx_hash = order.tx_hash
    verdict = await verify(tx_hash, usdc_cents=order.usdc_cents, address=order.address,
                           created_at=order.created_at, expires_at=order.expires_at, call=call)
    record_verdict(db, order, tx_hash, verdict, now)
    logger.info("crypto.checked order=%s user=%s result=%s", order.id, order.user_id, verdict.result)
    return verdict


def reject(db: Session, order_id: str, admin_id: Optional[int], reason: str, now: datetime) -> bool:
    """Close an open order as rejected, once. Its hash goes back (kept in
    rejected_tx_hash for the record). The caller commits."""
    return bool(db.query(CryptoOrder).filter(CryptoOrder.id == order_id, CryptoOrder.status.in_(OPEN)).update({
        CryptoOrder.status: "rejected", CryptoOrder.reject_reason: reason, CryptoOrder.decided_at: now,
        CryptoOrder.decided_by: admin_id, CryptoOrder.rejected_tx_hash: CryptoOrder.tx_hash,
        CryptoOrder.tx_hash: None}, synchronize_session=False))


ACCOUNT_DELETED_REASON = "The account was deleted."


def close_for_user(db: Session, user_id: int, now: datetime) -> None:
    """An account is being deleted: its open orders can never be approved
    (nobody could receive the credits), so they are closed. One that already
    carries a payment is said out loud — it may have to be sent back by hand.
    Orders a transaction hash was entered on stay, like Purchase rows: they
    are the record of a payment. The rest are deleted. The caller commits."""
    for order in db.query(CryptoOrder).filter(CryptoOrder.user_id == user_id, CryptoOrder.status == "submitted"):
        logger.error("crypto order %s (%s USDC, tx %s, check %s) was waiting for review when account #%s was "
                     "deleted: nothing granted — if it was paid, send it back by hand",
                     order.id, usdc_text(order.usdc_cents), order.tx_hash, order.auto_check, user_id)
    db.query(CryptoOrder).filter(CryptoOrder.user_id == user_id, CryptoOrder.status.in_(OPEN)).update({
        CryptoOrder.status: "rejected", CryptoOrder.reject_reason: ACCOUNT_DELETED_REASON,
        CryptoOrder.decided_at: now, CryptoOrder.rejected_tx_hash: CryptoOrder.tx_hash,
        CryptoOrder.tx_hash: None}, synchronize_session=False)
    db.query(CryptoOrder).filter(CryptoOrder.user_id == user_id, CryptoOrder.tx_hash.is_(None),
                                 CryptoOrder.rejected_tx_hash.is_(None)).delete(synchronize_session=False)
