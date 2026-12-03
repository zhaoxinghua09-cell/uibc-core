"""Tests for tools/foreign_to_product.py.

The ledger's whole value is that it is rebuilt rather than retold. So the tests
pin three things a hand edit could quietly break:

1. the committed JSON and Markdown equal a fresh rebuild, byte for byte;
2. the one product entry still answers the four foreign fixtures the way the
   round-107 reading recorded;
3. the claim extraction is strict — a wrong field path is an error, not an empty
   cell that renders as "nothing to see".
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import foreign_to_product as ftp  # noqa: E402


class TestLedgerRebuilds(unittest.TestCase):
    def test_committed_json_equals_a_fresh_rebuild(self) -> None:
        fresh = json.dumps(ftp.build(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        committed = (ROOT / "docs" / "foreign-to-product.json").read_text(encoding="utf-8")
        self.assertEqual(committed, fresh, "docs/foreign-to-product.json was edited by hand")

    def test_committed_markdown_equals_a_fresh_render(self) -> None:
        fresh = ftp.render_md(ftp.build())
        committed = (ROOT / "docs" / "FOREIGN-TO-PRODUCT.md").read_text(encoding="utf-8")
        self.assertEqual(committed, fresh, "docs/FOREIGN-TO-PRODUCT.md was edited by hand")

    def test_rounds_are_contiguous_and_classified(self) -> None:
        doc = ftp.build()
        numbers = [r["round"] for r in doc["rounds"]]
        # 108 is the round that produced this ledger, so it has no reading of its own;
        # it is declared rather than silently skipped.
        self.assertEqual(numbers, list(range(101, 108))
                         + [109, 110, 113, 114, 116, 117, 118, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137])
        # 111/112 extended the v1.4.0 reading rather than writing a new file; 113 is
        # the mutation round, which asks the opposite question on the same corpus,
        # and 116 asks the other half of it: repair the negative, then judge again.
        self.assertEqual(list(doc["rounds_without_reading"]), ["108"])
        self.assertEqual(
            sorted(doc["landed_in_product"] + doc["tools_only"]), numbers,
            "every round must be either landed or tools-only",
        )
        self.assertEqual(doc["landed_in_product"], [107])

    def test_every_reading_digest_matches_the_file(self) -> None:
        doc = ftp.build()
        self.assertTrue(doc["reading_digests_match"])
        for row in doc["rounds"]:
            self.assertTrue((ROOT / row["reading"]).is_file(), row["reading"])


class TestProductEntryStillAnswers(unittest.TestCase):
    def test_replay_agrees_with_the_round_107_reading(self) -> None:
        replay = ftp.build()["product_entry"]["replay"]
        self.assertTrue(replay["module_importable"])
        self.assertEqual(replay["cases_replayed"], 4)
        self.assertTrue(replay["all_verdicts_agree_with_reading"], replay["rows"])
        self.assertEqual(replay["distinct_verdicts_now"], 4)
        self.assertIn("SELF_DECLARED_KEY_MATCHES", replay["verdicts"])

    def test_no_row_claims_provenance(self) -> None:
        replay = ftp.build()["product_entry"]["replay"]
        self.assertTrue(replay["provenance_false_on_every_row"])


class TestClaimExtractionIsStrict(unittest.TestCase):
    def test_a_missing_field_path_is_an_error(self) -> None:
        with self.assertRaises(SystemExit):
            ftp._get({"a": {}}, ("a", "b"))

    def test_the_fold_only_accepts_known_forms(self) -> None:
        self.assertEqual(ftp._reduce([{"ok": True}, {"ok": True}], "all:ok"),
                         {"count": 2, "all_true": True})
        self.assertEqual(ftp._reduce([{"ok": True}, {"ok": False}], "all:ok"),
                         {"count": 2, "all_true": False})
        self.assertEqual(ftp._reduce([1, 2, 3], "len"), 3)
        with self.assertRaises(SystemExit):
            ftp._reduce([], "nope")

    def test_check_mode_is_green_on_the_committed_tree(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "foreign_to_product.py"), "--check"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OK docs/foreign-to-product.json", proc.stdout)
        self.assertIn("REPLAY AGREES", proc.stdout)


if __name__ == "__main__":
    unittest.main()

    def test_write_settles_in_one_pass(self):
        # The entry reading this tool regenerates is also one of its inputs, so a
        # single blind write can leave the page hashing the previous entry.
        import subprocess
        tool = str(ROOT / "tools" / "foreign_to_product.py")
        first = subprocess.run([sys.executable, tool, "--write"], capture_output=True, text=True)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = subprocess.run([sys.executable, tool, "--write"], capture_output=True, text=True)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("stable after 1 pass", second.stdout)
        check = subprocess.run([sys.executable, tool, "--check"], capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
