"""The comparison is a document, and documents drift.

These two tests do not touch the network - that is `tools/check_competitors.py`'s
job, and it is deliberately not in CI (an unauthenticated GitHub call is a
flaky gate, and a flaky gate teaches people to ignore gates). What is checkable
offline is that the recorded baseline is complete, and that the picture on the
front of it says what the baseline says.
"""
import json
import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BASELINE = os.path.join(_REPO, "docs", "COMPETITORS.json")
_SVG = os.path.join(_REPO, "docs", "COMPETITORS.svg")


class TestCompetitorBaseline(unittest.TestCase):
    def test_the_baseline_records_both_projects(self):
        with open(_BASELINE, encoding="utf-8") as fh:
            d = json.load(fh)
        for side in ("ours", "peer"):
            self.assertIn(side, d)
            self.assertTrue(d[side].get("pypi_latest"), side + " has no version recorded")
            self.assertIsInstance(d[side].get("pypi_releases"), int, side)
        # A baseline with an error string instead of a number is a measurement
        # that failed and got written down as if it had succeeded.
        for side in ("ours", "peer"):
            self.assertNotIn("pypi_error", d[side])

    def test_the_picture_states_the_same_numbers(self):
        with open(_BASELINE, encoding="utf-8") as fh:
            d = json.load(fh)
        tree = ET.parse(_SVG)
        text = " ".join((t.text or "") for t in tree.iter()
                        if t.tag.endswith("text"))
        self.assertIn(str(d["ours"]["tests"]), text)
        self.assertIn(str(d["ours"]["pypi_releases"]), text)
        self.assertIn(str(d["peer"]["pypi_releases"]), text)
        self.assertIn(str(d["ours"]["conformance_cases"]), text)
        self.assertIn("agent-action-capsule", text)


class TestTheComparisonCountsWhatExists(unittest.TestCase):
    """Two numbers were being published under one word, and one of them was typed.

    `tools/check_competitors.py` wrote `out["ours"]["checks"] = 19` as a literal
    while the verifier's own list holds S0..S19, twenty. The 19 is a different
    denominator -- the checks a conformance case can drive -- and no page said
    which was which. Both are measured now and both are named.
    """

    def _source(self):
        with open(os.path.join(_REPO, "tools", "check_competitors.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_the_check_count_is_measured_rather_than_typed(self):
        sys.path.insert(0, os.path.join(_REPO, "tools"))
        sys.path.insert(0, _REPO)
        import check_competitors as cc
        from uibc_core.basis import BASIS
        self.assertEqual(cc._own_checks(), len(BASIS))
        with open(os.path.join(_REPO, "conformance", "coverage.json"), encoding="utf-8") as fh:
            self.assertEqual(cc._own_conformance_checks(), len(json.load(fh)["checks"]))
        src = self._source()
        # A statement, not a mention: the docstring explains the old line, and a
        # substring search would flag the explanation instead of the code.
        self.assertIsNone(re.search(r'^\s+out\["ours"\]\["checks"\] = 19$', src, re.M))
        self.assertIn("_own_checks()", src)

    def test_the_baseline_carries_both_denominators(self):
        with open(_BASELINE, encoding="utf-8") as fh:
            d = json.load(fh)
        sys.path.insert(0, os.path.join(_REPO, "tools"))
        sys.path.insert(0, _REPO)
        import check_competitors as cc
        self.assertEqual(d["ours"]["checks"], cc._own_checks())
        self.assertEqual(d["ours"]["conformance_checks"], cc._own_conformance_checks())
        # The two are different numbers, which is the whole reason both are named.
        self.assertNotEqual(d["ours"]["checks"], d["ours"]["conformance_checks"])

    def test_the_checker_queries_the_repository_that_exists(self):
        sys.path.insert(0, os.path.join(_REPO, "tools"))
        sys.path.insert(0, _REPO)
        import check_competitors as cc
        self.assertEqual(cc.OURS_REPO, "UIBC/uibc-core")
        self.assertNotIn("zhaoxinghua09-cell", self._source().split("OURS_REPO =")[1].split("\n")[0])


if __name__ == "__main__":
    unittest.main()
