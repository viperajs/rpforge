"""Handling Tuner — reading, checking and editing a handling.meta
(handling_meta.py, 2026-11-26). Pure: no model, no database, no network.

The fixtures under tests/fixtures/handling/ are invented add-on vehicles in
the game's file layout: one car, a pack (two cars, a bike, a boat), a file
with comments (a BOM, CRLF, tabs, single quotes, a commented-out item), one
with sub-handling data, one that is not well-formed, and the pack's
vehicles.meta.

The game's own handling.meta is not in the repository: VanillaTest holds the
range table to the committed envelope of it (data/handling_vanilla.json) and
reads the whole file when HANDLING_VANILLA names it
(tools/handling_corpus.py fetch — CI does).

Run directly:  python3 tests/test_handling_meta.py
"""
import os
import random
import re
import sys
import time
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))
sys.path.insert(0, os.path.join(HERE, os.pardir, "tools"))

import handling_corpus  # noqa: E402
import handling_meta as hm  # noqa: E402
from handling_files import (  # noqa: E402
    car, changed_values, expected_changes, fixture, line_of, value_line, wrap,
)
from handling_meta import HandlingEditError, HandlingInputError  # noqa: E402


def rules(result: dict) -> "list[str]":
    return [f["rule"] for f in result["findings"]]


def finding(result: dict, rule: str) -> dict:
    found = [f for f in result["findings"] if f["rule"] == rule]
    assert len(found) == 1, (rule, rules(result))
    return found[0]


def tune(data: bytes, handling_name: str, new: dict) -> "tuple[bytes, dict]":
    """Apply {key: number} to the named item the way the tuner does. Returns
    the new file and {key: (old raw, new raw)}."""
    doc = hm.read(data)
    [item] = hm.duplicates(doc, handling_name)
    raw = {key: hm.format_number(item.values[key].raw, number) for key, number in new.items()}
    out = doc.encode(hm.apply(doc, item, raw))
    hm.verify(doc, item, raw, out)
    return out, {key: (item.values[key].raw, raw[key]) for key in new}


# ── the table ────────────────────────────────────────────────────────────────

class TableTest(unittest.TestCase):
    def test_every_field_is_listed_once_with_a_range_and_a_line_for_the_model(self):
        keys = [f.key for f in hm.FIELDS]
        self.assertEqual(len(keys), len(set(keys)))
        for f in hm.FIELDS:
            self.assertLess(f.lo, f.hi, f.key)
            self.assertIn(f.attr, ("value", "x", "y", "z"), f.key)
            self.assertEqual(f.key, f.tag if f.attr == "value" else f"{f.tag}.{f.attr}")
            self.assertTrue(f.label and f.about.endswith("."), f.key)
            self.assertEqual(hm.RANGES[f.key], (f.lo, f.hi))

    def test_the_ranges_the_brief_names(self):
        # "biases 0-1, steering lock 20-70, traction curve 0.5-4.0, brake force
        # 0.1-3.0, drive force 0.05-1.0" — two of them widened for a stock
        # vehicle (VanillaTest): steering lock to 85, brake force to 5.
        for key in ("fDriveBiasFront", "fBrakeBiasFront", "fSuspensionBiasFront", "fAntiRollBarBiasFront"):
            self.assertEqual(hm.RANGES[key], (0.0, 1.0), key)
        self.assertEqual(hm.RANGES["fTractionCurveMax"], (0.5, 4.0))
        self.assertEqual(hm.RANGES["fTractionCurveMin"], (0.5, 4.0))
        self.assertEqual(hm.RANGES["fInitialDriveForce"], (0.05, 1.0))
        self.assertEqual(hm.RANGES["fSteeringLock"], (20.0, 85.0))
        self.assertEqual(hm.RANGES["fBrakeForce"], (0.1, 5.0))

    def test_what_is_never_edited_is_not_in_the_table(self):
        tags = {f.tag for f in hm.FIELDS}
        for name in hm.NEVER_EDITED:
            self.assertNotIn(name, tags)
        for name in ("nInitialDriveGears", "strModelFlags", "strHandlingFlags", "strDamageFlags", "AIHandling",
                     "SubHandlingData", "handlingName"):
            self.assertIn(name, hm.NEVER_EDITED)

    def test_every_finding_is_in_the_catalog_with_its_severity(self):
        # The page lists hm.RULES (frontend-react tests/handling.test.mjs holds its copy to it).
        source = Path(hm.__file__).read_text(encoding="utf-8")
        calls = re.findall(r'_finding\(\s*"([a-z-]+)",\s*("(?:error|warning|note)"|[^,]+),', source)
        self.assertEqual({rule for rule, _ in calls}, set(hm.RULES))
        for rule, severity in calls:
            if re.fullmatch(r'"(error|warning|note)"', severity):
                self.assertEqual(severity.strip('"'), hm.RULES[rule][0], rule)
            else:   # an error when an item here is used by no vehicle, a warning when every item is used
                self.assertEqual((rule, hm.RULES[rule][0]), ("handling-id-unmatched", "error"))
        for rule, (severity, title) in hm.RULES.items():
            self.assertIn(severity, ("error", "warning", "note"), rule)
            self.assertTrue(title and not title.endswith("."), rule)
        with self.assertRaises(KeyError):
            hm._finding("not-a-rule", "error", "x", "y")

    def test_every_pair_is_two_fields_of_the_table(self):
        for low, high in hm.PAIRS:
            self.assertIn(low, hm.FIELD_BY_KEY)
            self.assertIn(high, hm.FIELD_BY_KEY)
        self.assertIn(("fTractionCurveMin", "fTractionCurveMax"), hm.PAIRS)


# ── reading ──────────────────────────────────────────────────────────────────

class ReadTest(unittest.TestCase):
    def test_a_single_car(self):
        doc = hm.read(fixture("single.meta"))
        self.assertIsNone(doc.problem)
        self.assertEqual(doc.findings, [])
        [item] = doc.items
        self.assertEqual((item.name, item.klass, item.gears, item.line), ("RPFSEDAN", "car", 6, 5))
        self.assertEqual(set(item.values), set(hm.FIELD_BY_KEY))       # every field the tuner edits
        self.assertEqual(item.values["fMass"].raw, "1650.000000")
        self.assertEqual(item.values["fMass"].number, 1650.0)
        self.assertEqual(item.values["vecCentreOfMassOffset.y"].number, 0.05)
        self.assertEqual(item.values["fSuspensionLowerLimit"].number, -0.12)
        data = fixture("single.meta")
        for key, value in item.values.items():
            f = hm.FIELD_BY_KEY[key]
            self.assertEqual(value.line, value_line(data, "RPFSEDAN", f.tag, f.attr), key)
            self.assertEqual(doc.text[value.start:value.end], value.raw)

    def test_a_pack_lists_every_item_with_its_class(self):
        doc = hm.read(fixture("pack.meta"))
        self.assertEqual([(i.name, i.klass, i.tunable) for i in doc.items],
                         [("PACKCOUPE", "car", True), ("packtruck", "car", True), ("PACKBIKE", "bike", True),
                          ("PACKBOAT", "boat", False)])
        self.assertEqual(doc.items[1].values["fMass"].number, 9500.0)
        self.assertEqual(doc.items[1].gears, 5)

    def test_comments_are_never_values(self):
        doc = hm.read(fixture("comments.meta"))
        self.assertIsNone(doc.problem)
        # The commented-out item is not an item; the fMass in a comment is not the car's.
        self.assertEqual([i.name for i in doc.items], ["CMTCAR", "CMTCAR2"])
        first = doc.items[0]
        self.assertEqual(first.values["fMass"].raw, "1650.0")           # <fMass   value = '1650.0'/>
        self.assertEqual(first.values["fBrakeForce"].raw, "0.700000")
        self.assertEqual(first.values["fSteeringLock"].raw, "38")       # the tag is spread over three lines
        self.assertEqual((doc.label, doc.bom, doc.encoding), ("UTF-8 with BOM", b"\xef\xbb\xbf", "utf-8"))
        self.assertIn("\r\n", doc.text)

    def test_sub_handling_data_is_not_read_as_the_cars_own(self):
        doc = hm.read(fixture("subhandling.meta"))
        [item] = doc.items                                                # its nested <Item>s are not vehicles
        self.assertEqual((item.name, item.klass), ("SUBCAR", "car"))
        self.assertEqual(set(item.values), set(hm.FIELD_BY_KEY))
        # A field of the same name inside the sub-handling block is not the item's.
        nested = wrap(car("NEST", sub='<Item type="CCarHandlingData"><fMass value="1.0" /></Item>'))
        self.assertEqual(hm.read(nested).items[0].values["fMass"].number, 1500.0)

    def test_classes(self):
        for sub_type, klass in (("CCarHandlingData", "car"), ("CBikeHandlingData", "bike"),
                                ("CFlyingHandlingData", "aircraft"), ("CSeaPlaneHandlingData", "aircraft"),
                                ("CBoatHandlingData", "boat"), ("CSubmarineHandlingData", "submarine"),
                                ("CTrailerHandlingData", "trailer"), ("NULL", "car")):
            doc = hm.read(wrap(car(sub=f'<Item type="{sub_type}" /><Item type="NULL" />')))
            self.assertEqual(doc.items[0].klass, klass, sub_type)
        # A flying car is still tuned as what flies; a car with weapons as a car.
        both = '<Item type="CCarHandlingData" /><Item type="CFlyingHandlingData" />'
        self.assertEqual(hm.read(wrap(car(sub=both))).items[0].klass, "aircraft")
        armed = '<Item type="CCarHandlingData" /><Item type="CVehicleWeaponHandlingData" />'
        self.assertEqual(hm.read(wrap(car(sub=armed))).items[0].klass, "car")

    def test_numbers(self):
        for raw, number in (("1.5", 1.5), ("-0.12", -0.12), ("22", 22.0), (" 3.0 ", 3.0), (".5", 0.5),
                            ("1.", 1.0), ("+2", 2.0), ("-27.5f", -27.5), ("1e2", 100.0)):
            self.assertEqual(hm.parse_number(raw), number, raw)
        for raw in ("", " ", "1,5", "abc", "1.5.2", "0x10", "nan", "inf", "1e999", "--1", "1 2", "&#49;"):
            self.assertIsNone(hm.parse_number(raw), raw)


class TextTest(unittest.TestCase):
    def test_a_file_is_never_re_encoded(self):
        plain = wrap(car())
        cases = {
            "utf-8": plain,
            "utf-8 with a BOM": b"\xef\xbb\xbf" + plain,
            "utf-16 le": b"\xff\xfe" + plain.decode().encode("utf-16-le"),
            "utf-16 be": b"\xfe\xff" + plain.decode().encode("utf-16-be"),
            "windows-1252 comment": plain.replace(b"<CHandlingDataMgr>", b"<!-- caf\xe9 \x93tuned\x94 -->\n<CHandlingDataMgr>"),
            "crlf": plain.replace(b"\n", b"\r\n"),
        }
        for what, data in cases.items():
            with self.subTest(what):
                doc = hm.read(data)
                self.assertIsNone(doc.problem, doc.problem)
                self.assertEqual(doc.encode(doc.text), data)              # the text as read is the file
                self.assertEqual(doc.items[0].values["fMass"].number, 1500.0)

    def test_binary_and_empty_uploads_are_refused_in_words(self):
        for data, code, words in (
            (b"", "empty", "empty"),
            (b"  \n\t", "empty", "empty"),
            (b"PSIN\x00\x00\x12\x34rest", "binary", "OpenIV"),
            (b"RSC7\x01\x02", "binary", "OpenIV"),
            (b"<a>\x00</a>", "binary", "NUL"),
            (wrap(car()).decode().encode("utf-16-le"), "binary", "UTF-8"),   # UTF-16 without a BOM
        ):
            with self.assertRaises(HandlingInputError) as ctx:
                hm.read(data)
            self.assertEqual(ctx.exception.code, code, data[:12])
            self.assertIn(words, str(ctx.exception))

    def test_the_size_cap(self):
        self.assertEqual(hm.MAX_HANDLING_BYTES, 300_000)
        pad = b"<!-- " + b"x" * (hm.MAX_HANDLING_BYTES - len(wrap(car())) - 9) + b" -->"
        at_cap = wrap(car()) + pad
        self.assertEqual(len(at_cap), hm.MAX_HANDLING_BYTES)
        self.assertIsNone(hm.read(at_cap).problem)
        with self.assertRaises(HandlingInputError) as ctx:
            hm.read(at_cap + b" ")
        self.assertEqual((ctx.exception.code, ctx.exception.status), ("too_large", 413))
        # A size over the cap never reads as the cap.
        self.assertEqual(str(ctx.exception), "This handling.meta is 301 KB; the limit is 300 KB.")

    def test_line_endings(self):
        self.assertEqual(hm.check(wrap(car()))["file"]["line_endings"], "lf")
        self.assertEqual(hm.check(wrap(car()).replace(b"\n", b"\r\n"))["file"]["line_endings"], "crlf")
        mixed = wrap(car()).replace(b"\n", b"\r\n", 2)
        self.assertEqual(hm.check(mixed)["file"]["line_endings"], "mixed")


class XmlErrorTest(unittest.TestCase):
    def only(self, data: bytes) -> dict:
        result = hm.check(data)
        self.assertFalse(result["ok"])
        self.assertEqual((result["errors"], result["items"]), (1, []))
        [f] = result["findings"]
        return f

    def test_a_tag_that_is_never_closed_is_named_on_its_own_line(self):
        data = fixture("malformed.meta")
        f = self.only(data)
        self.assertEqual((f["rule"], f["severity"], f["file"]), ("xml-error", "error", "handling.meta"))
        brake = data.count(b"\n", 0, data.find(b"<fBrakeForce")) + 1
        self.assertEqual(f["line"], brake)                               # where the fix goes, not where it was noticed
        self.assertEqual(f["message"], f"This file is not valid XML: <fBrakeForce> on line {brake} is never closed "
                                       "(the parser noticed at line 65).")
        self.assertIn('" />"', f["fix"])

    def test_a_closing_tag_that_closes_nothing(self):
        data = wrap(car()).replace(b"</Item>", b"</Item>\n</Item>")
        f = self.only(data)
        line = data.count(b"\n", 0, data.rfind(b"</Item>")) + 1
        self.assertEqual((f["line"], f["message"]),
                         (line, f"This file is not valid XML: </Item> on line {line} closes a tag that is not open."))

    def test_other_errors_carry_the_parsers_line(self):
        cases = (
            # a quote that never closes is noticed at the next "<", one line down
            (wrap(car(body='<fBrakeForce value="0.7 />\n')), "not well-formed", "<SubHandlingData"),
            (wrap(car(body="<fBrakeForce value=0.7 />\n")), "not well-formed", "<fBrakeForce"),
            (wrap(car(body="<note>fish & chips</note>\n")), "not well-formed", "<note"),
            (wrap(car()) + b"<extra/>", "junk after document element", "<extra"),
            (wrap(car()).replace(b"</CHandlingDataMgr>\n", b""), "no element found", None),
            (wrap(car())[:-30], "unclosed token", None),
            (wrap(car(body='<fBrakeForce value="1" value="2" />\n')), "duplicate attribute", "<fBrakeForce"),
        )
        for data, reason, where in cases:
            f = self.only(data)
            self.assertIn(reason, f["message"], reason)
            if where is not None:
                self.assertEqual(f["line"], line_of(data, where), reason)
                self.assertIn(f"at line {f['line']}, column ", f["message"])
            self.assertTrue(f["fix"])

    def test_declarations_are_refused_not_expanded(self):
        bomb = (b'<?xml version="1.0"?>\n<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;">]>\n'
                b"<CHandlingDataMgr><HandlingData>&lol2;</HandlingData></CHandlingDataMgr>")
        f = self.only(bomb)
        self.assertEqual(f["rule"], "xml-error")
        self.assertIn("DOCTYPE", f["message"])
        external = b'<!DOCTYPE a SYSTEM "http://example.invalid/x.dtd"><CHandlingDataMgr/>'
        self.assertIn("DOCTYPE", self.only(external)["message"])

    def test_what_the_game_reads_is_not_an_error(self):
        # Hand-edited files are full of both; strict XML refuses them.
        dashes = wrap(car(body="<!-- ----- brakes ----- -->\n<!-- a -- b --->\n"))
        self.assertEqual(hm.check(dashes)["findings"], [])
        late = wrap(car(), head='\n\n  <?xml version="1.0" encoding="UTF-8"?>\n')
        result = hm.check(late)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["items"][0]["line"], line_of(late, "<Item"))   # lines still count from the top

    def test_another_meta_file_is_named(self):
        f = self.only(fixture("vehicles.meta"))
        self.assertEqual(f["rule"], "not-handling-meta")
        self.assertEqual(f["message"], "This is a vehicles.meta (its root element is "
                                       "<CVehicleModelInfo__InitDataList>), not a handling.meta.")
        f = self.only(b"<Root><x/></Root>")
        self.assertIn("its root element is <Root>", f["message"])
        f = self.only(b"<CHandlingDataMgr><Other/></CHandlingDataMgr>")
        self.assertIn("no <HandlingData> list", f["message"])

    def test_a_list_with_no_items(self):
        f = self.only(b"<CHandlingDataMgr>\n<HandlingData>\n</HandlingData>\n</CHandlingDataMgr>")
        self.assertEqual((f["rule"], f["line"]), ("no-items", 2))                 # the empty list's own line

    def test_namespaces_are_not_guessed_at(self):
        f = self.only(b'<CHandlingDataMgr xmlns:a="urn:x"><a:HandlingData/></CHandlingDataMgr>')
        self.assertEqual(f["rule"], "xml-unsupported")


# ── the free checks, a firing and a quiet case each ───────────────────────────

class RuleTest(unittest.TestCase):
    def test_clean_fixtures_have_no_findings(self):
        for name in ("single.meta", "pack.meta", "comments.meta", "subhandling.meta"):
            result = hm.check(fixture(name))
            self.assertEqual((result["ok"], result["errors"], result["warnings"], result["minor"], result["findings"]),
                             (True, 0, 0, 0, []), name)

    def test_handling_name_missing(self):
        data = wrap(car("GOOD"), car(None))
        result = hm.check(data)
        f = finding(result, "handling-name-missing")
        self.assertEqual((f["severity"], f["line"]), ("error", line_of(data, "<Item", 2)))
        self.assertFalse(result["ok"])
        self.assertEqual([(i["name"], i["tunable"], i["why_not"]) for i in result["items"]],
                         [("GOOD", True, None), ("", False, "It has no handlingName.")])
        self.assertNotIn("handling-name-missing", rules(hm.check(wrap(car("GOOD")))))
        # An empty name is a missing one.
        self.assertIn("handling-name-missing", rules(hm.check(wrap(car("  ")))))

    def test_handling_name_duplicate(self):
        data = wrap(car("Sultan"), car("OTHER"), car("SULTAN"))
        result = hm.check(data)
        f = finding(result, "handling-name-duplicate")                    # names are compared without case
        first, second = line_of(data, "<Item"), line_of(data, "<Item", 3)
        self.assertEqual((f["severity"], f["line"], f["item"]), ("error", second, "Sultan"))
        self.assertIn(f"used by 2 items (lines {first}, {second})", f["message"])
        why = {i["name"]: i["why_not"] for i in result["items"]}
        self.assertIsNone(why["OTHER"])
        self.assertIn("more than one item", why["Sultan"])
        self.assertNotIn("handling-name-duplicate", rules(hm.check(wrap(car("SULTAN"), car("SULTAN2")))))

    def test_value_not_number(self):
        for raw in ("1,5", "fast", "", "1.5.0", "&#49;.5"):
            data = wrap(car(body=f'<fBrakeForce value="{raw}" />\n'))
            f = finding(hm.check(data), "value-not-number")
            self.assertEqual((f["severity"], f["line"], f["field"], f["item"]),
                             ("error", line_of(data, "<fBrakeForce"), "fBrakeForce", "CAR"), raw)
        self.assertIn('is "1,5", which is not a number', finding(
            hm.check(wrap(car(body='<fBrakeForce value="1,5" />\n'))), "value-not-number")["message"])
        # A field the tuner does not edit is not judged: stock files have a "-27.5f" in one.
        quiet = hm.check(wrap(car(body='<fPopUpLightRotation value="-27.5f" />\n<fOilVolume value="lots" />\n')))
        self.assertEqual(quiet["findings"], [])
        self.assertEqual(hm.check(wrap(car(body='<fBrakeForce value="0.7f" />\n')))["findings"], [])

    def test_value_missing(self):
        data = wrap(car(body="<fBrakeForce>0.7</fBrakeForce>\n"))
        f = finding(hm.check(data), "value-missing")
        self.assertEqual((f["severity"], f["field"], f["line"]), ("error", "fBrakeForce", line_of(data, "<fBrakeForce")))
        vector = hm.check(wrap(car(body='<vecCentreOfMassOffset x="0" y="0" />\n')))
        self.assertEqual(finding(vector, "value-missing")["field"], "vecCentreOfMassOffset.z")
        self.assertEqual(hm.check(wrap(car(body='<fBrakeForce value="0.7"/>\n')))["findings"], [])

    def test_field_duplicate(self):
        data = wrap(car(body='<fMass value="1600.0" />\n'))
        f = finding(hm.check(data), "field-duplicate")
        first, second = line_of(data, "<fMass"), line_of(data, "<fMass", 2)
        self.assertEqual((f["severity"], f["line"], f["field"]), ("warning", first, "fMass"))
        self.assertIn(f"2 times (lines {first}, {second})", f["message"])
        # Neither copy is one the tuner would edit: which one counts is not ours to guess.
        self.assertNotIn("fMass", hm.read(wrap(car(body='<fMass value="1600.0" />\n'))).items[0].values)

    def test_value_out_of_range(self):
        for body, key in (('<fSteeringLock value="400.0" />\n', "fSteeringLock"),
                          ('<fBrakeForce value="0.01" />\n', "fBrakeForce"),
                          ('<fInitialDriveForce value="3.2" />\n', "fInitialDriveForce"),
                          ('<vecCentreOfMassOffset x="0" y="0" z="-4" />\n', "vecCentreOfMassOffset.z")):
            data = wrap(car(body=body))
            f = finding(hm.check(data), "value-out-of-range")
            self.assertEqual((f["severity"], f["field"], f["line"]), ("warning", key, line_of(data, body.split()[0])))
        self.assertEqual(finding(hm.check(wrap(car(body='<fSteeringLock value="400.0" />\n'))),
                                 "value-out-of-range")["message"],
                         "fSteeringLock of CAR is 400. Stock cars and bikes stay between 20 and 85.")
        # The edges are inside.
        for key, (lo, hi) in hm.RANGES.items():
            f = hm.FIELD_BY_KEY[key]
            if f.attr != "value" or f.tag in ("fMass", "fTractionCurveMax", "fTractionCurveMin"):
                continue
            for edge in (lo, hi):
                result = hm.check(wrap(car(body=f'<{f.tag} value="{edge}" />\n')))
                self.assertNotIn("value-out-of-range", rules(result), (key, edge))
        # A warning never makes the file "not ok".
        self.assertTrue(hm.check(wrap(car(body='<fSteeringLock value="400.0" />\n')))["ok"])

    def test_ranges_are_for_cars_and_bikes(self):
        boat = wrap(car("BOAT", body='<fInitialDriveForce value="12.0" />\n', sub='<Item type="CBoatHandlingData" />'))
        result = hm.check(boat)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["notes"], ["Values of boats are not compared with the ranges: those are for cars and bikes."])
        self.assertEqual(result["items"][0]["why_not"], "It is a boat. The tuner works on cars and bikes.")
        bike = wrap(car("BIKE", body='<fInitialDriveForce value="12.0" />\n', sub='<Item type="CBikeHandlingData" />'))
        self.assertEqual(rules(hm.check(bike)), ["value-out-of-range"])

    def test_traction_min_above_max(self):
        data = wrap(car().replace('<fTractionCurveMin value="2.1" />', '<fTractionCurveMin value="2.6" />'))
        f = finding(hm.check(data), "traction-min-above-max")
        self.assertEqual((f["severity"], f["line"], f["field"]),
                         ("warning", line_of(data, "<fTractionCurveMin"), "fTractionCurveMin"))
        self.assertIn("fTractionCurveMin of CAR is 2.6, above its fTractionCurveMax of 2.3", f["message"])
        equal = wrap(car().replace('<fTractionCurveMin value="2.1" />', '<fTractionCurveMin value="2.3" />'))
        self.assertEqual(hm.check(equal)["findings"], [])

    def test_suspension_limits_crossed(self):
        body = '<fSuspensionUpperLimit value="-0.1" />\n<fSuspensionLowerLimit value="0.1" />\n'
        result = hm.check(wrap(car(body=body)))
        self.assertIn("suspension-limits-crossed", rules(result))
        fine = '<fSuspensionUpperLimit value="0.1" />\n<fSuspensionLowerLimit value="-0.1" />\n'
        self.assertEqual(hm.check(wrap(car(body=fine)))["findings"], [])

    def test_the_answer_s_shape(self):
        result = hm.check(fixture("pack.meta"))
        self.assertEqual(set(result), {"ok", "errors", "warnings", "minor", "file", "items", "findings", "vehicles", "notes"})
        self.assertEqual(result["file"], {"bytes": len(fixture("pack.meta")), "encoding": "UTF-8", "line_endings": "lf",
                                          "items": 4})
        self.assertIsNone(result["vehicles"])
        coupe = result["items"][0]
        self.assertEqual(coupe, {"name": "PACKCOUPE", "line": 5, "class": "car", "tunable": True, "why_not": None,
                                 "editable": 40, "gears": 6, "drivetrain": "AWD", "approx_top_speed_kmh": 186,
                                 "models": None})
        self.assertEqual([i["drivetrain"] for i in result["items"]], ["AWD", "RWD", "RWD", "RWD"])
        self.assertIsNone(result["items"][3]["approx_top_speed_kmh"])     # a boat: the rule of thumb is a car's
        for f in hm.check(wrap(car(None)))["findings"]:
            self.assertEqual(set(f), {"rule", "severity", "file", "line", "item", "field", "message", "fix"})

    def test_errors_come_first(self):
        data = wrap(car("A", body='<fSteeringLock value="400" />\n'), car(None), car("A"))
        self.assertEqual([f["severity"] for f in hm.check(data)["findings"]], ["error", "error", "warning"])

    def test_long_lists_are_cut_and_say_so(self):
        many = wrap(*[car(None) for _ in range(hm.MAX_ITEMS + 5)])
        result = hm.check(many, max_bytes=None)
        self.assertEqual((len(result["items"]), len(result["findings"])), (hm.MAX_ITEMS, hm.MAX_FINDINGS))
        self.assertEqual(result["errors"], hm.MAX_ITEMS + 5)
        self.assertEqual(result["notes"], [f"{hm.MAX_ITEMS + 5 - hm.MAX_FINDINGS} more findings are not listed.",
                                           f"This file has {hm.MAX_ITEMS + 5} items; the first {hm.MAX_ITEMS} are listed."])


class VehiclesTest(unittest.TestCase):
    """handlingId against handlingName — the usual reason an edit "does nothing"."""

    @staticmethod
    def vehicles(*pairs) -> bytes:
        items = "".join(f"<Item><modelName>{model}</modelName><handlingId>{hid}</handlingId></Item>\n"
                        for model, hid in pairs)
        return (f"<CVehicleModelInfo__InitDataList>\n<InitDatas>\n{items}</InitDatas>\n"
                "</CVehicleModelInfo__InitDataList>\n").encode()

    def test_the_pack_and_its_vehicles_meta(self):
        result = hm.check(fixture("pack.meta"), fixture("vehicles.meta"))
        self.assertEqual(result["vehicles"], {"models": 4, "matched": 2})
        self.assertEqual({i["name"]: i["models"] for i in result["items"]},
                         {"PACKCOUPE": ["packcoupe"], "packtruck": [], "PACKBIKE": ["packbike"], "PACKBOAT": []})
        self.assertEqual([(f["rule"], f["severity"], f["file"], f["line"]) for f in result["findings"]], [
            ("handling-id-unmatched", "error", "vehicles.meta", 16),
            ("handling-unused", "warning", "handling.meta", 66),
            ("handling-unused", "warning", "handling.meta", 190),
            ("handling-id-base-game", "note", "vehicles.meta", 23),
        ])
        self.assertEqual((result["ok"], result["errors"], result["warnings"], result["minor"]), (False, 1, 2, 1))
        unmatched = result["findings"][0]
        self.assertIn("packvan has handlingId PACKVAN, but no item in this handling.meta has that handlingName",
                      unmatched["message"])
        self.assertIn("SULTAN", result["findings"][3]["message"])

    def test_two_names_meant_to_be_one(self):
        result = hm.check(wrap(car("MYCAR_V2")), self.vehicles(("mycar", "MYCAR")))
        f = finding(result, "handling-id-unmatched")
        self.assertEqual(f["severity"], "error")
        self.assertEqual(f["message"], "mycar has handlingId MYCAR, but no item in this handling.meta has that "
                                       "handlingName, so edits here do nothing for mycar. This file has MYCAR_V2, "
                                       "which no vehicle uses.")
        self.assertEqual(f["fix"], "If MYCAR_V2 is meant for mycar, set its <handlingId> to MYCAR_V2 (or rename "
                                   "the item to MYCAR).")
        self.assertIn("handling-unused", rules(result))
        # Of several unused items the closest name is the one suggested.
        result = hm.check(wrap(car("TRUCKX"), car("MYCARR"), car("USED")),
                          self.vehicles(("mycar", "MYCAR"), ("used", "USED")))
        self.assertIn("This file has MYCARR, which no vehicle uses.", finding(result, "handling-id-unmatched")["message"])

    def test_a_handling_that_may_live_elsewhere_is_a_warning(self):
        # Every item here is used: the other name may be in another handling file.
        result = hm.check(wrap(car("ONE")), self.vehicles(("one", "ONE"), ("two", "TWO")))
        f = finding(result, "handling-id-unmatched")
        self.assertEqual(f["severity"], "warning")
        self.assertTrue(f["message"].endswith("If TWO is defined in another handling file, this is fine."))
        self.assertTrue(result["ok"])

    def test_names_match_without_case(self):
        result = hm.check(wrap(car("Sultan_RS")), self.vehicles(("sultanrs", "SULTAN_rs")))
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["vehicles"], {"models": 1, "matched": 1})

    def test_a_base_game_handling(self):
        # A vehicle that reuses a stock handling, and an item that replaces one: neither is a mistake.
        reuse = hm.check(wrap(car("MINE")), self.vehicles(("mine", "MINE"), ("cab", "adder")))
        f = finding(reuse, "handling-id-base-game")
        self.assertEqual((f["severity"], f["file"]), ("note", "vehicles.meta"))
        self.assertTrue(reuse["ok"])
        self.assertEqual((reuse["errors"], reuse["warnings"], reuse["minor"]), (0, 0, 1))
        replace = hm.check(wrap(car("ADDER"), car("MINE")), self.vehicles(("mine", "MINE")))
        self.assertEqual(replace["findings"], [])

    def test_a_vehicles_meta_that_cannot_be_used(self):
        broken = hm.check(wrap(car()), b"<CVehicleModelInfo__InitDataList><InitDatas></CVehicleModelInfo__InitDataList>")
        f = finding(broken, "xml-error")
        self.assertEqual(f["file"], "vehicles.meta")
        self.assertEqual(len(broken["items"]), 1)                        # the handling.meta is still checked
        wrong = hm.check(wrap(car()), wrap(car()))
        f = finding(wrong, "not-vehicles-meta")
        self.assertEqual(f["message"], "The second file is a handling.meta, not a vehicles.meta with an <InitDatas> list.")
        with self.assertRaises(HandlingInputError) as ctx:
            hm.check(wrap(car()), b"x" * (hm.MAX_VEHICLES_BYTES + 1))
        self.assertEqual((ctx.exception.code, ctx.exception.status), ("too_large", 413))
        self.assertIn("vehicles.meta", str(ctx.exception))

    def test_an_unreadable_handling_meta_is_not_compared(self):
        result = hm.check(fixture("malformed.meta"), fixture("vehicles.meta"))
        self.assertEqual(rules(result), ["xml-error"])
        self.assertEqual(result["notes"], ["The vehicles.meta was not compared: the handling.meta has to be readable first."])

    def test_entries_without_a_handling_id_are_skipped(self):
        data = (b"<CVehicleModelInfo__InitDataList><InitDatas><Item><modelName>a</modelName></Item>"
                b"<Item><modelName>b</modelName><handlingId> </handlingId></Item></InitDatas>"
                b"</CVehicleModelInfo__InitDataList>")
        self.assertEqual(hm.read_vehicles(data), ([], None))


# ── writing ──────────────────────────────────────────────────────────────────

class FormatNumberTest(unittest.TestCase):
    def test_a_new_value_is_written_like_the_one_it_replaces(self):
        for old, value, text in (
            ("1550.000000", 1400, "1400.000000"), ("0.720000", 0.85, "0.850000"), ("0.72", 0.8, "0.80"),
            ("0.72", 0.855, "0.855"), ("22", 24, "24"), ("22", 22.5, "22.5"), ("38", 41.25, "41.25"),
            ("-0.115000", -0.1, "-0.100000"), ("0.000000", -0.05, "-0.050000"), ("1.5", 0, "0.0"),
            ("-27.5f", 3, "3.0"), ("1.", 2, "2"), ("0.5", 0.123456789, "0.123457"), ("1e2", 90, "90"),
            (" 1.50 ", 1.75, "1.75"), ("0.5", -0.0000001, "0.0"),
        ):
            self.assertEqual(hm.format_number(old, value), text, (old, value))

    def test_what_it_writes_always_reads_back(self):
        rng = random.Random(7)
        for _ in range(2000):
            old = rng.choice(["1.000000", "0.5", "12", "-0.25", "3.14159", "100.0"])
            value = round(rng.uniform(-500, 500), rng.randint(0, 4))
            text = hm.format_number(old, value)
            self.assertEqual(hm.parse_number(text), value, (old, value, text))
            self.assertRegex(text, r"\A-?\d+(\.\d{1,6})?\Z")


class ApplyTest(unittest.TestCase):
    """Only the values asked for change; every other byte of the file stays."""

    CHANGES = {"fInitialDriveForce": 0.31, "fBrakeForce": 0.9, "fSteeringLock": 41.5, "fMass": 1580,
               "vecCentreOfMassOffset.z": -0.1, "vecInertiaMultiplier.y": 1.25, "fSuspensionLowerLimit": -0.14,
               "fTractionCurveMin": 2.2}

    def check_fixture(self, name: str, handling_name: str):
        before = fixture(name)
        after, pairs = tune(before, handling_name, self.CHANGES)
        self.assertEqual(changed_values(before, after), expected_changes(before, handling_name, pairs), name)
        # It still reads, and reads the new values.
        doc = hm.read(after)
        [item] = hm.duplicates(doc, handling_name)
        for key, number in self.CHANGES.items():
            self.assertEqual(item.values[key].number, number, key)
        return before, after

    def test_a_single_car(self):
        before, after = self.check_fixture("single.meta", "RPFSEDAN")
        self.assertEqual(len(after), len(before))            # six decimals in, six decimals out
        self.assertIn(b'<fInitialDriveForce value="0.310000" />', after)
        self.assertIn(b'<vecCentreOfMassOffset x="0.000000" y="0.050000" z="-0.100000" />', after)

    def test_one_car_of_a_pack(self):
        before, after = self.check_fixture("pack.meta", "packtruck")
        # The other three items are byte for byte what they were.
        cut = lambda data: re.split(rb'(?=<Item type="CHandlingData">)', data)  # noqa: E731
        b_items, a_items = cut(before), cut(after)
        self.assertEqual(len(b_items), 5)
        self.assertEqual([b == a for b, a in zip(b_items, a_items)], [True, True, False, True, True])

    def test_a_file_with_comments_a_bom_and_crlf(self):
        before, after = self.check_fixture("comments.meta", "CMTCAR")
        self.assertTrue(after.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(after.count(b"\r\n"), before.count(b"\r\n"))
        self.assertEqual(after.count(b"\n"), before.count(b"\r\n"))        # no bare \n crept in
        # The comments still say what they said, the single quotes are still single.
        self.assertIn(b'<!-- stock was <fMass value="9999.000000" /> -- no wait: 1500 -->', after)
        self.assertIn(b"<fMass   value = '1580.0'/>", after)
        self.assertIn(b'<fBrakeForce value="0.900000" /> <!-- brakes: was value="0.45" -->', after)
        self.assertIn("тест, café, 日本".encode("utf-8"), after)
        self.assertIn(b"<handlingName>DISABLED</handlingName>", after)
        # And the second car, CMTCAR2, was not touched.
        self.assertEqual(before[before.find(b"CMTCAR2"):], after[after.find(b"CMTCAR2"):])

    def test_a_car_with_sub_handling_data(self):
        before, after = self.check_fixture("subhandling.meta", "SUBCAR")
        start = before.find(b"<SubHandlingData>")
        self.assertEqual(before[start:], after[after.find(b"<SubHandlingData>"):])
        for untouched in (b"<strModelFlags>440010</strModelFlags>", b"<strHandlingFlags>20000</strHandlingFlags>",
                          b"<AIHandling>AVERAGE</AIHandling>", b'<nInitialDriveGears value="6" />',
                          b"<handlingName>SUBCAR</handlingName>", b'<Value value="0.09" />'):
            self.assertIn(untouched, after)

    def test_only_fields_of_the_table_can_change(self):
        doc = hm.read(fixture("single.meta"))
        [item] = doc.items
        for key in ("nInitialDriveGears", "strHandlingFlags", "handlingName", "AIHandling", "fPercentSubmerged",
                    "fDownforceModifier", "SubHandlingData", "nope"):
            with self.assertRaises(HandlingEditError, msg=key):
                hm.apply(doc, item, {key: "1"})
        for raw in ("fast", "1,5", "", '1" /><evil value="2'):
            with self.assertRaises(HandlingEditError, msg=raw):
                hm.apply(doc, item, {"fMass": raw})

    def test_other_encodings_come_back_as_they_went_in(self):
        plain = wrap(car("ENC", body='<fBrakeForce value="0.5" />\n'))
        cases = {
            "utf-16 le": b"\xff\xfe" + plain.decode().encode("utf-16-le"),
            "windows-1252 comment": plain.replace(b"<Item", b"<!-- caf\xe9 \x93x\x94 -->\n<Item", 1),
            "bare cr": plain.replace(b"\n", b"\r"),
        }
        for what, before in cases.items():
            with self.subTest(what):
                after, _ = tune(before, "ENC", {"fBrakeForce": 0.9})
                doc = hm.read(before)
                self.assertEqual(after, doc.encode(doc.text.replace('"0.5"', '"0.9"')))
                self.assertEqual(hm.read(after).items[0].values["fBrakeForce"].number, 0.9)

    def test_no_changes_is_the_same_file(self):
        before = fixture("comments.meta")
        after, _ = tune(before, "CMTCAR", {})
        self.assertEqual(after, before)

    def test_verify_refuses_anything_but_the_edit(self):
        before = fixture("pack.meta")
        doc = hm.read(before)
        [item] = hm.duplicates(doc, "PACKCOUPE")
        raw = {"fBrakeForce": "1.000000"}
        good = doc.encode(hm.apply(doc, item, raw))
        hm.verify(doc, item, raw, good)
        tampered = {
            "another value of the same car": good.replace(b'<fMass value="1400.000000" />', b'<fMass value="1401.000000" />'),
            "another car": good.replace(b'<fMass value="9500.000000" />', b'<fMass value="9501.000000" />'),
            "a comment added": good.replace(b"<HandlingData>", b"<HandlingData><!-- hi -->"),
            "whitespace": good.replace(b"\n", b"\n ", 1),
            "an item removed": re.sub(rb'    <Item type="CHandlingData">\n      <handlingName>PACKBOAT.*?\n    </Item>\n',
                                      b"", good, flags=re.S),
            "the value not written": before,
            "not xml any more": good.replace(b"</HandlingData>", b""),
            "a flag": good.replace(b"<strHandlingFlags>0</strHandlingFlags>", b"<strHandlingFlags>1</strHandlingFlags>", 1),
        }
        for what, data in tampered.items():
            with self.assertRaises(HandlingEditError, msg=what):
                hm.verify(doc, item, raw, data)


def _random_document(rng: random.Random) -> "tuple[bytes, list[tuple[str, dict]]]":
    """A handling.meta in awkward but valid formatting, and what it holds:
    [(handlingName, {field key: raw value})]."""
    noise = ["<!-- <fMass value=\"1\" /> -->", "<!-- a > b, \"quoted\" and 'single' -- dashes -->",
             "<![CDATA[ <fBrakeForce value='9'/> ]]>", "<?tool value=\"3\"?>",
             "<fOther note=\"a 'b' > c\" value='1'/>", "<Extra><fMass value=\"7\" /></Extra>", ""]
    held, items = [], []
    for n in range(rng.randint(1, 4)):
        name = f"RND{n}"
        fields = {}
        lines = [f"<handlingName>{name}</handlingName>"]
        tags = rng.sample(sorted({f.tag for f in hm.FIELDS}), rng.randint(1, 12))
        for tag in tags:
            attrs = []
            for f in hm._FIELDS_BY_TAG[tag]:
                raw = rng.choice(["{:.6f}", "{:.2f}", "{:.0f}", "{}"]).format(round(rng.uniform(-2, 90), 3))
                fields[f.key] = raw
                q = rng.choice("\"'")
                attrs.append(f"{f.attr}{rng.choice(['', ' ', '  '])}={rng.choice(['', ' '])}{q}{raw}{q}")
            gap = rng.choice([" ", "  ", "\t", "\n\t\t"])
            end = rng.choice([" />", "/>", f"></{tag}>", f">\n</{tag}>"])
            lines.append(f"<{tag}{gap}{gap.join(attrs)}{end}")
            lines.append(rng.choice(noise))
        rng.shuffle(lines)
        sub = rng.choice(["", '<Item type="CCarHandlingData"><fMass value="3"/></Item>', '<Item type="NULL" />'])
        items.append('<Item type="CHandlingData">' + rng.choice(["\n", "\r\n", " "]).join(lines)
                     + f"<SubHandlingData>{sub}</SubHandlingData></Item>")
        held.append((name, fields))
    text = (rng.choice(["", '<?xml version="1.0" encoding="UTF-8"?>\n', "<!-- top -->\n"])
            + "<CHandlingDataMgr>" + rng.choice(noise) + "<HandlingData>\n" + "\n".join(items)
            + "\n</HandlingData>" + rng.choice(noise) + "</CHandlingDataMgr>\n")
    return text.encode("utf-8"), held


class ScannerPropertyTest(unittest.TestCase):
    def test_values_are_found_and_edits_stay_put_in_awkward_files(self):
        rng = random.Random(20261126)
        for round_no in range(300):
            data, held = _random_document(rng)
            doc = hm.read(data)
            self.assertIsNone(doc.problem, (round_no, doc.problem, data))
            self.assertEqual([(i.name, {k: v.raw for k, v in i.values.items()}) for i in doc.items], held, round_no)
            # Change a few values of one item; every other value, and all the noise, stays.
            item = rng.choice(doc.items)
            keys = rng.sample(sorted(item.values), min(len(item.values), rng.randint(1, 4)))
            raw = {k: hm.format_number(item.values[k].raw, round(rng.uniform(-2, 90), 2)) for k in keys}
            out = doc.encode(hm.apply(doc, item, raw))
            hm.verify(doc, item, raw, out)
            again = hm.read(out)
            expected = [(name, {k: (raw[k] if name == item.name and k in raw else v) for k, v in fields.items()})
                        for name, fields in held]
            self.assertEqual([(i.name, {k: v.raw for k, v in i.values.items()}) for i in again.items], expected)
            # Outside the new values nothing moved: take them out of both and the rest is equal.
            strip = lambda d, values: [d.text[a:b] for a, b in zip(  # noqa: E731
                [0] + [v.end for v in values], [v.start for v in values] + [len(d.text)])]
            spans_before = sorted((item.values[k] for k in keys), key=lambda v: v.start)
            spans_after = sorted((again.items[item.index].values[k] for k in keys), key=lambda v: v.start)
            self.assertEqual(strip(doc, spans_before), strip(again, spans_after), round_no)


class CostTest(unittest.TestCase):
    """The check is public and takes 300 KB (and a megabyte of vehicles.meta)
    without an account. Every shape here is read in one pass; the bound is far
    above what that takes and far below what a quadratic one would."""

    BOUND = 10.0

    def test_awkward_shapes_at_the_cap(self):
        cap = hm.MAX_HANDLING_BYTES
        fill = lambda unit: (unit * (cap // len(unit) + 1))[:cap]  # noqa: E731
        deep = cap // 7
        shapes = {
            "open brackets": fill("<"),
            "tags that never close": fill("<a "),
            "comments that never close": fill("<!--"),
            "quotes that never close": fill('<a b="'),
            "nested and never closed": fill("<a>"),
            "nested, closed with another name": "<a>" * 50000 + "</b>",
            "nested and closed": "<a>" * deep + "</a>" * deep,
            "comments": "<CHandlingDataMgr><HandlingData>" + fill("<!-- - -->")[:cap - 80] + "</HandlingData></CHandlingDataMgr>",
            "dashes in one comment": "<CHandlingDataMgr><!--" + "-" * (cap - 60) + "--><HandlingData/></CHandlingDataMgr>",
            "one tag, many attributes": "<CHandlingDataMgr " + " ".join(f'a{n}="1"' for n in range(27000)) + "/>",
            "blank lines": "\n" * cap,
            "spaces before a declaration": " " * (cap - 60) + '<?xml version="1.0"?><CHandlingDataMgr/>',
            "many nameless items": "<CHandlingDataMgr><HandlingData>" + "<Item/>" * 40000 + "</HandlingData></CHandlingDataMgr>",
            "many items with one name": ("<CHandlingDataMgr><HandlingData>"
                                         + "<Item><handlingName>A</handlingName></Item>" * 6500
                                         + "</HandlingData></CHandlingDataMgr>"),
            "one item, one field many times": ("<CHandlingDataMgr><HandlingData><Item><handlingName>A</handlingName>"
                                               + '<fMass value="1"/>' * 15000 + "</Item></HandlingData></CHandlingDataMgr>"),
        }
        for what, text in shapes.items():
            data = text.encode()
            self.assertLessEqual(len(data), cap, what)
            started = time.perf_counter()
            try:
                result = hm.check(data)
            except HandlingInputError:
                result = {"findings": []}                                 # nothing but blank space
            took = time.perf_counter() - started
            self.assertLess(took, self.BOUND, f"{what}: {took:.2f}s")
            self.assertIn("findings", result)

    def test_a_megabyte_of_vehicles(self):
        handling = ("<CHandlingDataMgr><HandlingData>"
                    + "".join(f"<Item><handlingName>H{n}</handlingName></Item>" for n in range(6000))
                    + "</HandlingData></CHandlingDataMgr>").encode()
        self.assertLessEqual(len(handling), hm.MAX_HANDLING_BYTES)
        vehicles = ("<CVehicleModelInfo__InitDataList><InitDatas>"
                    + "".join(f"<Item><modelName>m{n}</modelName><handlingId>X{n}</handlingId></Item>" for n in range(13000))
                    + "</InitDatas></CVehicleModelInfo__InitDataList>").encode()
        self.assertLessEqual(len(vehicles), hm.MAX_VEHICLES_BYTES)
        started = time.perf_counter()
        result = hm.check(handling, vehicles)
        took = time.perf_counter() - started
        self.assertLess(took, self.BOUND, f"{took:.2f}s")
        self.assertEqual(result["errors"], 13000)                         # each one counted, the list cut
        self.assertEqual(len(result["findings"]), hm.MAX_FINDINGS)


# ── the base game's file ─────────────────────────────────────────────────────

class VanillaTest(unittest.TestCase):
    """Every stock car and bike sits inside RANGES: a range was widened only
    where a stock value fell outside it (the comment beside it names the
    vehicle), so nothing the game ships is ever called out of range."""

    def test_the_table_holds_every_stock_car_and_bike(self):
        data = hm.vanilla()
        self.assertEqual(set(data["ranges"]), set(hm.RANGES))             # run tools/handling_corpus.py envelope --write
        for key, (low, high) in data["ranges"].items():
            lo, hi = hm.RANGES[key]
            self.assertGreaterEqual(low, lo, f"{key}: a stock vehicle has {low}")
            self.assertLessEqual(high, hi, f"{key}: a stock vehicle has {high}")
        self.assertEqual((data["source"], data["commit"]), (handling_corpus.SOURCE, handling_corpus.COMMIT))
        self.assertEqual(data["items"], len(data["names"]))
        self.assertEqual(data["land_items"], data["classes"]["car"] + data["classes"]["bike"])
        self.assertGreater(data["land_items"], 600)

    def test_stock_names_are_known_without_case(self):
        names = hm._vanilla_names()
        for name in ("adder", "sultanrs", "police", "bati"):
            self.assertIn(name, names)
        self.assertNotIn("rpfsedan", names)

    def test_the_whole_stock_file_when_it_is_here(self):
        path = os.getenv("HANDLING_VANILLA", "")
        if not path:
            self.skipTest("HANDLING_VANILLA is not set (tools/handling_corpus.py fetch <dir>)")
        raw = Path(path).read_bytes()
        result = hm.check(raw, max_bytes=None)
        self.assertEqual(result["file"]["items"], hm.vanilla()["items"])
        # Zero errors, and not one stock value called out of range.
        self.assertEqual((result["ok"], result["errors"]), (True, 0), result["findings"][:5])
        self.assertNotIn("value-out-of-range", rules(result))
        # What is left is true of the game's own file: one stock vehicle has its two grip values the wrong way round.
        self.assertEqual([(f["rule"], f["item"]) for f in result["findings"]], [("traction-min-above-max", "BULLDOZE")])
        doc = hm.read(raw, max_bytes=None)
        self.assertEqual(handling_corpus.envelope(doc), hm.vanilla())     # the committed data is this file's
        self.assertEqual(handling_corpus.render(hm.vanilla()), handling_corpus.DATA_PATH.read_text(encoding="utf-8"))
        # Every stock car and bike can be tuned and written back.
        for item in doc.items:
            if item.tunable:
                self.assertIsNone(hm.why_not_tunable(doc, item), item.name)
        item = next(i for i in doc.items if i.name == "SULTANRS")
        new = {"fInitialDriveForce": hm.format_number(item.values["fInitialDriveForce"].raw, 0.4)}
        out = doc.encode(hm.apply(doc, item, new))
        hm.verify(doc, item, new, out)
        self.assertEqual(changed_values(raw, out),
                         {(value_line(raw, "SULTANRS", "fInitialDriveForce"), "value"):
                          (item.values["fInitialDriveForce"].raw, new["fInitialDriveForce"])})


if __name__ == "__main__":
    unittest.main(verbosity=2)
