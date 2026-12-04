"""The red trusted-verify has to name its cases, and keep its base."""

from __future__ import annotations

import os
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import trusted_verify as tv  # noqa: E402


def rows(*bad: str) -> list[dict]:
    return [{"id": c["id"], "result": c["result"], "expected": c["expected"], "agrees": c["agrees"],
             "verifier_version": "0.5.8",
             "not_pass": [{"check": ch, "result": "FAIL", "detail": "detail of " + ch}
                          for ch in c.get("checks", [])]}
            for c in bad]


CASES = [
    {"id": "01", "result": "INCONCLUSIVE", "expected": "INCONCLUSIVE", "agrees": True},
    {"id": "04", "result": "FAIL", "expected": "INCONCLUSIVE", "agrees": False, "checks": ["S7", "S8"]},
    {"id": "06", "result": "FAIL", "expected": "PASS", "agrees": False, "checks": ["S1"]},
]


class TestTheBaseOracle(unittest.TestCase):
    def build(self, rs: list[dict]) -> dict:
        with mock.patch.object(tv, "resolve_base", return_value="1be320c5e4fa4f2ab0b7752e52cca49423f2bba4"), \
                mock.patch.object(tv, "export_base", return_value=None), \
                mock.patch.object(tv, "run_cases", return_value=rs):
            return tv.build(None)

    def test_disagreeing_cases_are_named(self) -> None:
        doc = self.build(rows(*CASES))
        self.assertEqual(doc["disagreeing"], ["04", "06"])
        self.assertIn("04, 06", doc["verdict"])

    def test_the_page_says_which_check_said_no(self) -> None:
        page = tv.render_md(self.build(rows(*CASES)))
        self.assertIn("`S7` FAIL", page)
        self.assertIn("`04`", page)

    def test_all_agree_is_a_clean_verdict(self) -> None:
        doc = self.build(rows(CASES[0]))
        self.assertTrue(doc["agrees"])
        self.assertEqual(doc["verdict"], "all 1 cases agree with the base verifier")

    def test_the_base_is_part_of_the_reading(self) -> None:
        doc = json.loads((ROOT / "docs" / "trusted-verify.json").read_text(encoding="utf-8"))
        self.assertEqual(len(doc["base"]), 40)
        self.assertEqual(doc["base_verifier_versions"], ["0.5.8"])
        # 04 used to be counted here as a disagreement. Its bytes were re-cut under the
        # v1.2 seal and the sealed package cannot declare a floor without breaking
        # MANIFEST.sha256, so the harness manifest declares it and 04 joins 05/06 on the
        # far side. The job's gate has not moved: it still refuses those three.
        self.assertEqual(doc["disagreeing"], [])
        self.assertEqual([b["id"] for b in doc["out_of_base_reach"]], ["04", "05", "06"])

    def test_all_names_the_checks_behind_a_disagreement(self) -> None:
        # A verdict alone is not a reason; the CI log is the only place a reader sees it.
        doc = {"verdict": "1 of 2 cases disagree: 04", "agrees": False,
               "cases": [{"id": "01", "agrees": True, "result": "PASS", "expected": "PASS", "not_pass": []},
                         {"id": "04", "agrees": False, "result": "FAIL", "expected": "INCONCLUSIVE",
                          "not_pass": [{"check": "S7", "result": "FAIL"},
                                       {"check": "S6", "result": "INCONCLUSIVE"}]}]}
        argv = ["trusted_verify.py", "--all"]
        out = io.StringIO()
        with mock.patch.object(tv, "build", return_value=doc), \
                mock.patch.object(sys, "argv", argv), mock.patch.object(sys, "stdout", out):
            rc = tv.main()
        text = out.getvalue()
        self.assertEqual(rc, 1)
        self.assertIn("04: base FAIL, expected INCONCLUSIVE | S7 FAIL, S6 INCONCLUSIVE", text)
        self.assertNotIn("01:", text)

    def test_a_presupplied_base_tree_is_used_as_given(self) -> None:
        # In CI the base is already checked out and the pull request is shallow, so
        # git archive <sha> cannot name it; measured in run 47114958311.
        seen = {}

        def fake_run(path):
            seen["path"] = str(path)
            return rows(*CASES)

        with mock.patch.object(tv, "resolve_base", return_value="1be320c"), \
                mock.patch.object(tv, "run_cases", side_effect=fake_run):
            tv.build(None, base_dir="/tmp/base-x")
        # macOS resolves /tmp to /private/tmp; the path is used as given, not as written.
        self.assertEqual(os.path.realpath(seen["path"]), os.path.realpath("/tmp/base-x"))

    def test_the_limit_does_not_call_the_cases_wrong(self) -> None:
        doc = json.loads((ROOT / "docs" / "trusted-verify.json").read_text(encoding="utf-8"))
        self.assertIn("not a claim that", doc["limit"])

    def test_a_case_below_the_base_floor_is_counted_separately(self) -> None:
        # Case 04's package was re-cut under 0.5.9 digest scope; a 0.5.8 verifier fails it
        # and its own S1 says INCONCLUSIVE. That failure is a fallback, not a reading.
        doc = {"base": "4b595f2fd604a26d6467b77f4229d24464a5bdb4", "base_is": "x",
               "base_verifier_versions": ["0.5.8"],
               "cases": [{"id": "04", "agrees": False, "floor": "0.5.9",
                          "verifier_version": "0.5.8", "result": "FAIL",
                          "expected": "INCONCLUSIVE", "not_pass": []}],
               "disagreeing": [], "out_of_base_reach": [{"id": "04", "floor": "0.5.9",
                                                        "base_verifier_version": "0.5.8",
                                                        "base_said": "FAIL",
                                                        "expected": "INCONCLUSIVE"}],
               "agrees": True, "verdict": "x", "verdict_with_reach": "y",
               "what_this_is": "the base verifier applied to this tree's cases",
               "limit": "not a claim that the case is wrong"}
        text = tv.render_md(doc)
        self.assertIn("Below the base verifier's floor", text)
        self.assertIn("| 04 | 0.5.9 |", text)
        # and the rule is called ours, not the job's
        self.assertIn("This rule is ours", text)

    def test_the_floor_is_emitted_by_the_generator_not_hand_written(self) -> None:
        """A hand edit to conformance/manifest.json does not survive a rebuild - this does.

        Case 04 cannot declare its own floor (growing a field in the sealed package breaks
        MANIFEST.sha256), so the harness manifest carries it. Were that field pasted in by
        hand, the regen test would flag it as drift; were it dropped, a version boundary
        would be read as a disagreement again.
        """
        import export_conformance as ec

        doc = json.loads((ROOT / "conformance" / "manifest.json").read_text(encoding="utf-8"))
        case = next(c for c in doc["cases"] if c["id"] == "04")
        self.assertEqual(case.get("min_verifier_version"),
                         ec.FLOOR["a package with a checkpoint appended"])
        self.assertTrue(case["sha256"], "the digest travels with the entry")

    def test_the_declared_floor_is_the_measured_one(self) -> None:
        """04 is on the base's far side, and the reading says so - not a preference."""
        doc = json.loads((ROOT / "docs" / "trusted-verify.json").read_text(encoding="utf-8"))
        reach = {b["id"]: b for b in doc["out_of_base_reach"]}
        self.assertIn("04", reach, "04 must be counted as below the floor, not as agreement")
        self.assertEqual(reach["04"]["base_said"], "FAIL")
        self.assertIn("below the base verifier's floor", doc["verdict_with_reach"])
        self.assertIn("does not clear it", doc["limit"],
                      "the page must say the job is still red, or 'no case disagrees' reads as green")


if __name__ == "__main__":
    unittest.main()
