"""The comparison is a document, and documents drift.

These two tests do not touch the network - that is `tools/check_competitors.py`'s
job, and it is deliberately not in CI (an unauthenticated GitHub call is a
flaky gate, and a flaky gate teaches people to ignore gates). What is checkable
offline is that the recorded baseline is complete, and that the picture on the
front of it says what the baseline says.
"""
import json
import os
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


class TestUpdateKeepsWhatItCouldNotMeasure(unittest.TestCase):
    """A re-record must not trade a measured number for nothing.

    The first version wrote the fresh measurement over the baseline whole, so a
    run without a GitHub token turned stars 12 -> null, forks 2 -> null, and
    replaced both licences and pushed_at with errors. That is the same mistake as
    guessing a gap, only in reverse: yesterday's fact deleted because today's
    request was refused.
    """

    def test_a_field_that_answered_keeps_a_field_that_did_not(self):
        import sys
        sys.path.insert(0, os.path.join(_REPO, "tools"))
        import check_competitors as cc

        baseline = {"ours": {"stars": 12, "pypi_latest": "0.5.5", "pypi_releases": 12},
                    "peer": {"stars": 2, "pypi_latest": "0.19.0"}}
        now = {"ours": {"stars": None, "pypi_latest": "0.5.8", "pypi_releases": 14,
                        "github_error": "HTTPError: HTTP Error 403: Forbidden"},
               "peer": {"stars": None, "pypi_latest": "0.19.0"}}
        merged = cc.merge(baseline, now, "2026-12-03")
        self.assertEqual(merged["ours"]["stars"], 12, "an answered-then-refused field was deleted")
        self.assertEqual(merged["ours"]["pypi_latest"], "0.5.8")
        self.assertEqual(merged["ours"]["pypi_releases"], 14)
        self.assertEqual(merged["peer"]["stars"], 2)
        self.assertIn("ours", merged["_unmeasured"])
        self.assertIn("github_error", merged["_unmeasured"]["ours"],
                      "the refusal is recorded as a refusal, not silently dropped")
        self.assertEqual(merged["_recorded"], "2026-12-03")


if __name__ == "__main__":
    unittest.main()
