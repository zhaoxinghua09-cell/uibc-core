"""Agreement has to be computed, not asserted."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import compare_readings as c  # noqa: E402

GOOD = {
    "platform": "linux", "python": "3.12.11",
    "clean": {"exit": 0, "result": "PASS", "root_detail": "computed=r, manifest=r", "sha": "aa"},
    "tampered": {"exit": 1, "result": "FAIL", "sha": "bb", "failing": ["S4", "S8", "S5"]},
}


def clone(mut=None):
    import copy
    d = copy.deepcopy(GOOD)
    d["platform"] = "windows"
    if mut:
        mut(d)
    return d


class TestCompareReadings(unittest.TestCase):
    def test_identical_readings_agree(self) -> None:
        self.assertEqual(c.compare(GOOD, clone())["verdict"], "agree")

    def test_different_evidence_digest_disagrees(self) -> None:
        v = c.compare(GOOD, clone(lambda d: d["clean"].update(sha="zz")))
        self.assertEqual(v["verdict"], "disagree")
        self.assertIn("clean.sha", v["differs"])

    def test_different_failing_checks_disagree(self) -> None:
        v = c.compare(GOOD, clone(lambda d: d["tampered"].update(failing=["S4"])))
        self.assertEqual(v["verdict"], "disagree")

    def test_two_machines_that_both_pass_tampered_do_not_agree(self) -> None:
        v = c.compare(GOOD, clone(lambda d: d["tampered"].update(exit=0, result="PASS")))
        self.assertEqual(v["verdict"], "disagree")

    def test_missing_field_is_cannot_judge_not_green(self) -> None:
        v = c.compare(GOOD, clone(lambda d: d["clean"].pop("root_detail")))
        self.assertEqual(v["verdict"], "cannot judge")
        self.assertIn("clean.root_detail", v["missing"])

    def test_page_keeps_the_limit(self) -> None:
        page = c.render(c.compare(GOOD, clone()))
        self.assertIn("not third-party verification", page)


if __name__ == "__main__":
    unittest.main()
