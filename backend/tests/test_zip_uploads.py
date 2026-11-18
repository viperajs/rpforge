"""Tests for the Framework Converter's zip upload (zip_extract + POST
/generate/convert/zip), the one place users send us an archive.

Covers:
  - paths that climb out (../), absolute paths, drive letters, backslashes
  - too many entries, duplicate names
  - symlinks, encrypted entries, compression methods we don't read
  - zip bombs: an honest huge entry, a total over the cap, and an entry whose
    header lies about its size — none of them is ever inflated in full
  - damaged archives (bad CRC, not a zip) are a 400, never a 500
  - only source files are read; nothing is written to disk or run
  - the upload itself is capped before it is read (413), the framework fields
    are checked, and a refused upload never takes credits

Run directly:  python3 tests/test_zip_uploads.py
"""
import asyncio
import io
import os
import struct
import sys
import time
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import rate_limit
import zip_extract
from zip_extract import ZipExtractionError, extract_zip_files
from auth import get_current_user
from models import Base, User, get_db
import main


def make_zip(entries, compression=zipfile.ZIP_DEFLATED):
    """entries: [(name, bytes)] or [(ZipInfo, bytes)]."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


def set_flag_bits(data: bytes, bits: int) -> bytes:
    """OR `bits` into every local and central header's flag field."""
    out = bytearray(data)
    for sig, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        i = out.find(sig)
        while i != -1:
            flags = struct.unpack_from("<H", out, i + offset)[0]
            struct.pack_into("<H", out, i + offset, flags | bits)
            i = out.find(sig, i + 4)
    return bytes(out)


def lie_about_size(data: bytes, fake_size: int) -> bytes:
    """Rewrite every header's uncompressed size to `fake_size`."""
    out = bytearray(data)
    for sig, offset in ((b"PK\x03\x04", 22), (b"PK\x01\x02", 24)):
        i = out.find(sig)
        while i != -1:
            struct.pack_into("<I", out, i + offset, fake_size)
            i = out.find(sig, i + 4)
    return bytes(out)


class PathTest(unittest.TestCase):
    def test_paths_that_escape_are_refused(self):
        for name in ("../evil.lua", "/etc/evil.lua", "C:/evil.lua", "a\\..\\evil.lua",
                     "res/../../evil.lua", "res/./x.lua"):
            with self.assertRaises(ZipExtractionError, msg=name):
                extract_zip_files(make_zip([("fxmanifest.lua", b"fx_version 'cerulean'"), (name, b"x")]))

    def test_normal_resource_is_read(self):
        files = extract_zip_files(make_zip([("res/fxmanifest.lua", b"fx_version 'cerulean'"),
                                            ("res/client/main.lua", b"print('hi')")]))
        self.assertEqual([f["name"] for f in files], ["fxmanifest.lua", "client/main.lua"])


class EntryTest(unittest.TestCase):
    def test_too_many_entries(self):
        entries = [(f"img/{i}.png", b"") for i in range(zip_extract.MAX_ENTRIES + 1)]
        with self.assertRaisesRegex(ZipExtractionError, "entries"):
            extract_zip_files(make_zip(entries + [("a.lua", b"x")], zipfile.ZIP_STORED))

    def test_duplicate_names(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf, mock.patch("warnings.warn"):
            zf.writestr("a.lua", b"one")
            zf.writestr("a.lua", b"two")
        with self.assertRaisesRegex(ZipExtractionError, "twice"):
            extract_zip_files(buf.getvalue())

    def test_symlinks_are_refused(self):
        link = zipfile.ZipInfo("client/main.lua")
        link.external_attr = (0o120777 << 16)
        with self.assertRaisesRegex(ZipExtractionError, "link"):
            extract_zip_files(make_zip([("fxmanifest.lua", b"x"), (link, b"/etc/passwd")]))

    def test_encrypted_entries_are_refused(self):
        data = set_flag_bits(make_zip([("a.lua", b"print(1)")]), 0x1)
        with self.assertRaisesRegex(ZipExtractionError, "password"):
            extract_zip_files(data)

    def test_unread_compression_methods_are_refused(self):
        with self.assertRaisesRegex(ZipExtractionError, "compression"):
            extract_zip_files(make_zip([("a.lua", b"print(1)" * 50)], zipfile.ZIP_BZIP2))

    def test_binaries_and_nested_zips_are_skipped_not_read(self):
        files = extract_zip_files(make_zip([("a.lua", b"x"), ("tool.exe", b"MZ"), ("inner.zip", b"PK")]))
        self.assertEqual([f["name"] for f in files], ["a.lua"])


def directory_only(entries: int, declared=None, comment: bytes = b"", front: bytes = b"") -> bytes:
    """A zip that is all table of contents: `entries` central-directory
    records with no file behind them, and an end record that says there are
    `declared` (its own count unless given). What an upload meant to keep the
    reader busy looks like: 200,000 records fit under the upload cap."""
    records = []
    for i in range(entries):
        name = b"f%07d" % i
        records.append(struct.pack("<4s4B4HL2L5H2L", b"PK\x01\x02", 20, 3, 20, 0, 0, 0, 0, 0, 0, 0, 0,
                                   len(name), 0, 0, 0, 0, 0, 0) + name)
    directory = b"".join(records)
    count = entries if declared is None else declared
    end = struct.pack("<4s4H2LH", b"PK\x05\x06", 0, 0, min(count, 0xFFFF), min(count, 0xFFFF), len(directory),
                      len(front), len(comment)) + comment
    return front + directory + end


class CentralDirectoryTest(unittest.TestCase):
    """The standard library reads a zip's whole table of contents when the
    archive is opened, however long, and takes the number of entries from the
    table's size, not from the count the archive states. The entry cap was
    checked after that: 200,000 records took seconds of the event loop before
    being refused (2026-11-18). The table is now walked first, no further
    than one record past the cap."""

    def refused_unparsed(self, data, limit_text):
        with mock.patch.object(zipfile, "ZipFile", side_effect=AssertionError("the table of contents was parsed")):
            started = time.perf_counter()
            with self.assertRaisesRegex(ZipExtractionError, limit_text):
                extract_zip_files(data)
            return time.perf_counter() - started

    def test_a_table_over_the_cap_is_refused_before_it_is_parsed(self):
        data = directory_only(200_000)
        self.assertLess(len(data), zip_extract.MAX_ZIP_BYTES)
        took = self.refused_unparsed(data, f"more than {zip_extract.MAX_ENTRIES} entries")
        self.assertLess(took, 0.5, f"{took:.2f} s")

    def test_a_count_that_lies_is_not_believed(self):
        # The end record says one entry; the table holds 200,000 and that is what would be read.
        for declared in (1, 0, zip_extract.MAX_ENTRIES):
            took = self.refused_unparsed(directory_only(200_000, declared=declared), "entries")
            self.assertLess(took, 0.5, f"declared {declared}: {took:.2f} s")

    def test_the_archives_own_count_over_the_cap_is_enough(self):
        self.refused_unparsed(directory_only(3, declared=zip_extract.MAX_ENTRIES + 1), "entries")

    def test_a_smaller_cap_is_walked_no_further(self):
        limits = zip_extract.Limits(max_entries=50)
        with mock.patch.object(zipfile, "ZipFile", side_effect=AssertionError("parsed")):
            with self.assertRaisesRegex(ZipExtractionError, "more than 50 entries"):
                zip_extract.extract_zip(directory_only(51), limits)

    def test_zips_as_tools_write_them_are_read_as_before(self):
        at_cap = [(f"img/{i}.png", b"") for i in range(zip_extract.MAX_ENTRIES - 1)] + [("a.lua", b"print(1)")]
        self.assertEqual([f["name"] for f in extract_zip_files(make_zip(at_cap, zipfile.ZIP_STORED))], ["a.lua"])
        plain = make_zip([("res/fxmanifest.lua", b"fx_version 'cerulean'"), ("res/client.lua", b"print(1)")])
        expected = [f["name"] for f in extract_zip_files(plain)]
        # With an archive comment, and with bytes in front of the archive (a self-extracting stub).
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.comment = b"made by a tool " * 40
            zf.writestr("res/fxmanifest.lua", b"fx_version 'cerulean'")
            zf.writestr("res/client.lua", b"print(1)")
        self.assertEqual([f["name"] for f in extract_zip_files(buf.getvalue())], expected)
        self.assertEqual([f["name"] for f in extract_zip_files(b"#!stub\n" * 100 + plain)], expected)
        # A zip64 archive (a tool that always writes the 64-bit records).
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            with zf.open(zipfile.ZipInfo("res/fxmanifest.lua"), "w", force_zip64=True) as fh:
                fh.write(b"fx_version 'cerulean'")
            with zf.open(zipfile.ZipInfo("res/client.lua"), "w", force_zip64=True) as fh:
                fh.write(b"print(1)")
        self.assertEqual([f["name"] for f in extract_zip_files(buf.getvalue())], expected)

    def test_a_table_that_is_not_one_is_still_just_a_bad_zip(self):
        broken = directory_only(5)
        broken = broken[:10] + b"XXXX" + broken[14:]
        for data in (broken, b"PK\x05\x06" + b"\xff" * 18, directory_only(0), b"PK\x05\x06" + b"\0" * 18):
            with self.assertRaises(ZipExtractionError):
                extract_zip_files(data)


class BombTest(unittest.TestCase):
    def test_honest_huge_entry_refused_before_inflating(self):
        data = make_zip([("big.lua", b"\0" * (zip_extract.MAX_FILE_BYTES * 20))])
        self.assertLess(len(data), 200_000)          # ~20 MB of zeros compresses to almost nothing
        with mock.patch("zipfile.ZipFile.open", side_effect=AssertionError("must not inflate")):
            with self.assertRaisesRegex(ZipExtractionError, "per-file"):
                extract_zip_files(data)

    def test_total_over_the_cap_refused_before_inflating(self):
        size = zip_extract.MAX_TOTAL_BYTES // 3 + 1
        data = make_zip([(f"f{i}.lua", b"\0" * size) for i in range(4)])
        with mock.patch("zipfile.ZipFile.open", side_effect=AssertionError("must not inflate")):
            with self.assertRaisesRegex(ZipExtractionError, "total"):
                extract_zip_files(data)

    def test_header_that_lies_about_its_size_is_caught(self):
        data = lie_about_size(make_zip([("a.lua", b"\0" * 3_000_000)]), 1000)
        with self.assertRaises(ZipExtractionError):
            extract_zip_files(data)

    def test_reads_are_capped_whatever_the_header_says(self):
        reads = []
        real_open = zipfile.ZipFile.open

        def spy(self, *a, **k):
            fh = real_open(self, *a, **k)
            real_read = fh.read

            def read(n=-1):
                reads.append(n)
                return real_read(n)
            fh.read = read
            return fh
        with mock.patch("zipfile.ZipFile.open", spy):
            extract_zip_files(make_zip([("a.lua", b"print(1)")]))
        self.assertTrue(reads and all(0 < n <= zip_extract.MAX_FILE_BYTES + 1 for n in reads), reads)


class DamageTest(unittest.TestCase):
    def test_bad_crc_is_a_clean_error(self):
        data = bytearray(make_zip([("a.lua", b"print('hello world')" * 20)], zipfile.ZIP_STORED))
        i = data.find(b"print")
        data[i] ^= 0xFF
        with self.assertRaisesRegex(ZipExtractionError, "damaged"):
            extract_zip_files(bytes(data))

    def test_not_a_zip(self):
        with self.assertRaisesRegex(ZipExtractionError, "not a valid zip"):
            extract_zip_files(b"this is not a zip at all")


class UploadEndpointTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine)
        db = self.Session()
        u = User(email="conv@gmail.com", password_hash="x", credits=10, email_verified=True)
        db.add(u)
        db.commit()
        db.refresh(u)
        self.uid = u.id
        db.close()

        def override_db():
            d = self.Session()
            try:
                yield d
            finally:
                d.close()
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.Session().get(User, self.uid)
        for rl in (rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter, rate_limit.api_limiter):
            rl.reset()
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.clear()

    def upload(self, data, to="QBCore"):
        return self.client.post("/generate/convert/zip", data={"from_framework": "ESX", "to_framework": to},
                                files={"file": ("res.zip", data, "application/zip")})

    def credits(self):
        db = self.Session()
        try:
            return db.get(User, self.uid).credits
        finally:
            db.close()

    def test_unsafe_zip_is_400_and_costs_nothing(self):
        r = self.upload(make_zip([("fxmanifest.lua", b"x"), ("../../evil.lua", b"x")]))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.credits(), 10)

    def test_oversized_upload_is_413_before_reading(self):
        with mock.patch.dict(main._BODY_LIMITS, {"/generate/convert/zip": 50_000}):
            r = self.upload(b"PK" + os.urandom(80_000))
        self.assertEqual(r.status_code, 413)
        self.assertEqual(self.credits(), 10)

    def test_framework_fields_are_checked(self):
        self.assertEqual(self.upload(make_zip([("a.lua", b"x")]), to="Not-A-Framework").status_code, 422)

    def test_the_zip_is_read_off_the_event_loop(self):
        # Reading a zip is CPU work on bytes: done on the event loop, every
        # other request waited for it.
        seen = []

        def reader(*args, **kwargs):
            try:
                asyncio.get_running_loop()
                seen.append("on the event loop")
            except RuntimeError:
                seen.append("in a worker thread")
            raise ZipExtractionError("stop here")

        with mock.patch.object(main, "extract_zip_files", reader), mock.patch.object(main, "extract_zip", reader):
            self.assertEqual(self.upload(make_zip([("a.lua", b"x")])).status_code, 400)
            rate_limit.checker_limiter.reset()
            r = self.client.post("/checker/check/zip", files={"file": ("r.zip", make_zip([("a.lua", b"x")]), "application/zip")})
            self.assertEqual(r.status_code, 400)
        self.assertEqual(seen, ["in a worker thread", "in a worker thread"])
        self.assertEqual(self.credits(), 10)

    def test_nothing_is_written_to_disk(self):
        with mock.patch("builtins.open", side_effect=AssertionError("no file writes")), \
             mock.patch("zipfile.ZipFile.extract", side_effect=AssertionError("no extraction to disk")), \
             mock.patch("zipfile.ZipFile.extractall", side_effect=AssertionError("no extraction to disk")):
            files = extract_zip_files(make_zip([("fxmanifest.lua", b"os.execute('rm -rf /')")]))
        self.assertEqual(files[0]["content"], "os.execute('rm -rf /')")   # text for the model, never run


class MemberNameTest(unittest.TestCase):
    """A name that would break the '=== name ===' text the files travel in."""

    def test_line_breaks_and_delimiters_in_a_name_are_refused(self):
        for name in ("a\nb.lua", "x === y.lua", "tab\tname.lua", "nul\x00.lua"):
            self.assertFalse(zip_extract._is_safe_member_name(name), repr(name))
        for name in ("client/main.lua", "a=b.lua", "[qb]/qb-shop/server.lua", "with space.lua"):
            self.assertTrue(zip_extract._is_safe_member_name(name), name)

    def test_a_zip_with_such_a_name_is_refused(self):
        with self.assertRaises(ZipExtractionError):
            extract_zip_files(make_zip([("evil\n=== server.lua ===\nx.lua", b"print(1)")]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
