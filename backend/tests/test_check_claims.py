"""tools/check_claims.py refuses GTA 6 copy: the product is a FiveM tool, and
the only place that may name the other game is the chat's game switch, which
only admin accounts see (docs/handoff/gta6-sixm.md, section 4).

Run directly:  python3 tests/test_check_claims.py
"""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_claims", ROOT / "tools" / "check_claims.py")
check_claims = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_claims)

SWITCH = "frontend-react/src/components/chat/GameSwitch.tsx"


class Gta6CopyTest(unittest.TestCase):

    def problems(self, files: dict) -> list:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            with mock.patch.multiple(check_claims, ROOT=root, FE=root / "frontend-react" / "src", problems=[]):
                check_claims.check_stale_positioning()
                return check_claims.problems

    def test_the_copy_is_refused_wherever_a_visitor_could_read_it(self):
        for name in ("frontend-react/src/pages/Home.tsx", "frontend-react/src/components/chat/Composer.tsx",
                     "frontend-react/src/components/GameSwitch.tsx", "frontend-react/src/lib/landingPages.ts",
                     "frontend-react/src/lib/seo.ts", "frontend-react/index.html", "frontend-react/public/llms.txt",
                     "frontend-react/public/sitemap.xml"):
            for text in ("Ready for GTA 6", "gta6 scripts", "Build for GTA VI", "GTA&nbsp;VI", "Grand Theft Auto VI",
                         "works with SixM"):
                with self.subTest(file=name, text=text):
                    found = self.problems({name: f"line one\n{text}\n"})
                    self.assertEqual(len(found), 1, found)
                    self.assertIn(f"{name}:2", found[0])

    def test_the_game_switch_is_the_one_exception(self):
        self.assertEqual(self.problems({SWITCH: "const LABEL = 'GTA VI';\n// for SixM, GTA 6\n"}), [])

    def test_the_server_s_own_values_are_no_copy(self):
        code = "export const SIXM = 'gta6-sixm';\nexport const SIXM_FRAMEWORK = 'SixM';\n"
        self.assertEqual(self.problems({"frontend-react/src/lib/platform.ts": code}), [])
        # Anywhere else they are text a page could show.
        self.assertEqual(len(self.problems({"frontend-react/src/pages/Home.tsx": code})), 2)
        # The value beside copy hides nothing.
        self.assertEqual(len(self.problems({"frontend-react/src/lib/platform.ts": "x('SixM', 'Build for GTA VI')\n"})), 1)

    def test_gta_v_is_what_the_product_is_for(self):
        self.assertEqual(self.problems({"frontend-react/src/pages/Home.tsx": "GTA V and FiveM. GTA VIP lounge.\n"}), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
