"""Unit tests for Bulgarian → English request preprocessing (TASK 2).

Bulgarian goes in, English comes out: the model never sees Cyrillic, and every
concrete value the user gave (amounts, keys, item names, cooldowns, command
names) survives the translation byte for byte.

Run directly:  python3 tests/test_bg_translate.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from bg_translate import (  # noqa: E402
    contains_cyrillic,
    cyrillic_ratio,
    preserved_values,
    to_english,
    translate_bulgarian_to_english as tr,
    transliterate,
)
from script_preprocess import preprocess_description  # noqa: E402


class DetectionTest(unittest.TestCase):
    def test_detects_cyrillic(self):
        self.assertTrue(contains_cyrillic("искам хъд"))
        self.assertTrue(contains_cyrillic("a QBCore скрипт"))

    def test_plain_english_is_not_cyrillic(self):
        self.assertFalse(contains_cyrillic("a QBCore drug script"))
        self.assertFalse(contains_cyrillic(""))
        self.assertFalse(contains_cyrillic(None))

    def test_ratio(self):
        self.assertEqual(cyrillic_ratio("abc"), 0.0)
        self.assertEqual(cyrillic_ratio("абв"), 1.0)
        self.assertAlmostEqual(cyrillic_ratio("abcабв"), 0.5)
        self.assertEqual(cyrillic_ratio("123 !!"), 0.0)


class PassthroughTest(unittest.TestCase):
    def test_english_is_returned_unchanged(self):
        src = "A QBCore drug lab where the chemist crafts cocaine, 30s progress bar."
        self.assertEqual(tr(src), src)

    def test_empty_input(self):
        self.assertEqual(tr(""), "")
        self.assertEqual(tr(None), "")


class TranslationTest(unittest.TestCase):
    def test_hud_request(self):
        # The Task 2 acceptance case.
        out = tr("искам хъд със скорост и гориво")
        self.assertNotRegex(out, r"[Ѐ-ӿ]")
        for word in ("HUD", "speed", "fuel"):
            self.assertIn(word, out, out)

    def test_shop_request_keeps_framework_and_item_names(self):
        out = tr("магазин за оръжия където играчите купуват pistol_ammo за $150 от банката")
        self.assertIn("weapon shop", out)
        self.assertIn("pistol_ammo", out)      # Latin item name untouched
        self.assertIn("$150", out)             # amount untouched
        self.assertIn("bank", out)

    def test_definite_article_and_plural_suffixes(self):
        self.assertIn("player", tr("играчът"))
        self.assertIn("players", tr("играчите"))
        self.assertIn("shop", tr("магазина"))
        self.assertIn("menu", tr("менюто"))

    def test_conjugated_verbs_resolve(self):
        self.assertNotRegex(tr("играчите купуват"), r"[Ѐ-ӿ]")
        self.assertNotRegex(tr("полицаите получават заплата"), r"[Ѐ-ӿ]")

    def test_phrases_beat_word_by_word(self):
        self.assertIn("black money", tr("мръсни пари"))
        self.assertIn("police alert", tr("полицейски сигнал"))
        self.assertIn("minimum grade", tr("минимален ранг"))
        self.assertIn("progress bar", tr("прогрес бар"))

    def test_fee_is_not_a_taxi(self):
        # "такса" (a fee) shares its stem with "такси" (a taxi): "такса за
        # паркиране" reached the Prompt Builder as "taxi for parkirane", a paid job.
        self.assertEqual(tr("такса за паркиране"), "fee for parking")
        self.assertEqual(tr("таксата"), "fee")
        self.assertEqual(tr("таксито"), "taxi")
        # "таблетка" is a pill, "бус" a van.
        self.assertEqual(tr("таблетка"), "pill")
        self.assertEqual(tr("бусът"), "van")

    def test_paid_job_vocabulary(self):
        # Transliterated ("avtobus", "poshtalyon", "darvar") these never matched
        # a paid-job signal.
        cases = {
            "шофьор на автобус с маршрут и 10 спирки": ("bus driver", "route", "10", "stops"),
            "събиране на боклук": ("garbage collection",),
            "доставка на колети": ("parcel delivery",),
            "работа като пощальон": ("postman",),
            "рибар, ловец и фермер": ("fisherman", "hunter", "farmer"),
            "дървар на смяна": ("lumberjack", "on duty"),
            "платена работа за електротехник": ("paid", "electrician"),
            "автобусен шофьор": ("bus driver",),
            "сметосъбирач": ("garbage collector",),
            "гопостал и постоп": ("GoPostal", "PostOP"),
        }
        for bg, words in cases.items():
            out = tr(bg)
            self.assertNotRegex(out, r"[Ѐ-ӿ]")
            for word in words:
                self.assertIn(word, out, out)
        # "смяна" (a shift) must not take over "смени" (change).
        self.assertIn("change", tr("смени цвета"))

    def test_unknown_words_are_transliterated_not_dropped(self):
        out = tr("искам скрипт за Мездра")
        self.assertNotRegex(out, r"[Ѐ-ӿ]")
        self.assertIn("Mezdra", out)

    def test_transliteration_preserves_case(self):
        self.assertEqual(transliterate("Бургас"), "Burgas")
        self.assertEqual(transliterate("щора"), "shtora")


class PreservedValuesTest(unittest.TestCase):
    """Everything the user was specific about must come out byte-identical."""

    def test_amounts_cooldowns_percentages_keys_commands(self):
        src = ("дрога скрипт с трева, кулдаун 30 секунди, 25% шанс за полицейски сигнал, "
               "натисни E, команда /sellweed, предмет weed_baggy, награда $850")
        out = tr(src)
        for value in ("30", "25%", "E", "/sellweed", "weed_baggy", "$850"):
            self.assertIn(value, out, f"{value} lost in: {out}")
        self.assertNotRegex(out, r"[Ѐ-ӿ]")

    def test_quoted_strings_survive(self):
        out = tr('магазин с име "Ammu-Nation" и цена 500')
        self.assertIn('"Ammu-Nation"', out)
        self.assertIn("500", out)

    def test_preserved_values_listing(self):
        vals = preserved_values("кулдаун 30 секунди и 25% шанс, натисни F7")
        self.assertIn("30", vals)
        self.assertIn("25%", vals)
        self.assertIn("F7", vals)

    def test_numbers_never_reordered_or_rounded(self):
        out = tr("цена 1500 лева, отстъпка 12.5%, изчакване 300 секунди")
        self.assertIn("1500", out)
        self.assertIn("12.5%", out)
        self.assertIn("300", out)


class ToEnglishTest(unittest.TestCase):
    def test_reports_translation(self):
        r = to_english("искам хъд")
        self.assertTrue(r["translated"])
        self.assertEqual(r["original"], "искам хъд")
        self.assertNotRegex(r["text"], r"[Ѐ-ӿ]")

    def test_english_passthrough_reports_no_translation(self):
        r = to_english("a QBCore hud")
        self.assertFalse(r["translated"])
        self.assertEqual(r["text"], "a QBCore hud")
        self.assertEqual(r["preserved"], [])


class PreprocessIntegrationTest(unittest.TestCase):
    """preprocess_description must translate first, then detect — otherwise a
    Cyrillic request matches no framework/resource-type keyword at all."""

    def test_bulgarian_hud_is_translated_and_classified(self):
        pre = preprocess_description("искам хъд със скорост и гориво", "QBCore")
        self.assertTrue(pre["translated"])
        self.assertEqual(pre["original_description"], "искам хъд със скорост и гориво")
        self.assertNotRegex(pre["description"], r"[Ѐ-ӿ]")
        # Detection now works on the English text.
        self.assertEqual(pre["resource_type"], "hud")
        self.assertIs(pre["needs_database"], False)
        # And the model is told the values are already exact.
        self.assertTrue(any("Bulgarian" in h for h in pre["hints"]))

    def test_bulgarian_job_words_reach_the_classifier(self):
        # "куриерска работа ... колети" reached the classifier as "kurierska job ...
        # koleti" and fell to UTILITY; "таблет" was not seen as a UI.
        import ai_generator
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, "ai"))
        from prompt_builder_spec import ECONOMIC, classify_resource_type
        for bg, words in (("куриерска работа, доставяш колети и ти плащат на колет, с таблет", ("courier", "parcels", "tablet")),
                          ("работа за боклукчия с худ", ("garbage collector",)),
                          ("работа доставчик с таблет", ("delivery driver", "tablet"))):
            en = tr(bg)
            for word in words:
                self.assertIn(word, en)
            self.assertEqual(classify_resource_type(en), ECONOMIC, en)
            self.assertIs(ai_generator._needs_nui(en), True, en)

    def test_bulgarian_esx_request_still_detects_the_framework(self):
        pre = preprocess_description(
            "искам ESX скрипт с xPlayer.getAccount проверка", "QBCore")
        self.assertEqual(pre["framework"], "ESX")

    def test_english_description_is_untouched(self):
        src = "A QBCore shop that charges $150 from the bank."
        pre = preprocess_description(src, "QBCore")
        self.assertFalse(pre["translated"])
        self.assertEqual(pre["description"], src)
        self.assertFalse(any("Bulgarian" in h for h in pre["hints"]))

    def test_values_survive_into_the_prompt_text(self):
        pre = preprocess_description(
            "магазин където плащаш $150 за weed_baggy, кулдаун 30 секунди", "QBCore")
        for value in ("$150", "weed_baggy", "30"):
            self.assertIn(value, pre["description"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
