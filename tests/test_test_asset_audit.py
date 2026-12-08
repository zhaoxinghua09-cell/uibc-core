"""A new test case cannot skip the ten fields; the old ones are measured, not blessed.

The baseline is the point at which honesty is possible: the 58 cases that existed
before the rule are listed by id, so their missing fields are a printed reading.
Anything added after the freeze has to be complete - otherwise the rule would be
a sentence in a document with nothing behind it.

These tests build their cases in a temporary tree, so they do not depend on the
shape of the real corpus and cannot break when someone adds a case.
"""

import json
import os
import shutil
import tempfile
import unittest
import importlib.util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "test_asset_audit.py")


def load_tool():
    spec = importlib.util.spec_from_file_location("test_asset_audit", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FULL = {
    "objective": "a package whose evidence root is one byte off",
    "expected_output": "REJECT with E-EVIDENCE",
    "spec_basis": "SPEC-PROPOSAL-v0.1 §4.2",
    "risk_class": "tamper",
    "contributor": "example <example@example.org>",
    "version": "1",
    "license": "Apache-2.0",
    "acceptance": "accepted",
}


class TheBaseline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "conformance", "cases"))
        os.makedirs(os.path.join(self.tmp, "conformance", "decisions", "cases"))
        os.makedirs(os.path.join(self.tmp, "governance"))
        self.saved = (self.tool.CASES, self.tool.DECISIONS, self.tool.BASELINE)
        self.tool.CASES = os.path.join(self.tmp, "conformance", "cases")
        self.tool.DECISIONS = os.path.join(self.tmp, "conformance", "decisions", "cases")
        self.tool.BASELINE = os.path.join(self.tmp, "governance", "test-assets.json")

    def tearDown(self):
        self.tool.CASES, self.tool.DECISIONS, self.tool.BASELINE = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add_case(self, name, meta=None):
        d = os.path.join(self.tool.CASES, name)
        os.makedirs(d)
        if meta is not None:
            with open(os.path.join(d, "case.json"), "w", encoding="utf-8") as fh:
                json.dump(meta, fh)

    def test_a_new_case_without_fields_fails(self):
        self.add_case("99-a-new-case")
        self.tool.freeze()
        self.add_case("100-another-new-case")          # after the freeze
        r = self.tool.audit()
        self.assertEqual([n for n, _ in r["new_incomplete"]], ["100-another-new-case"])

    def test_a_new_case_with_all_ten_fields_passes(self):
        self.tool.freeze()
        self.add_case("98-complete", dict(FULL, id="98-complete"))
        r = self.tool.audit()
        self.assertEqual(r["new_incomplete"], [])
        self.assertEqual(r["complete"], 1)

    def test_a_case_frozen_before_the_rule_is_not_punished(self):
        self.add_case("01-legacy")
        self.tool.freeze()
        r = self.tool.audit()
        self.assertEqual(r["new_incomplete"], [],
                         "a case that existed before the freeze must not be reported "
                         "as a violation - it is a reading, not a failure")
        self.assertEqual(r["complete"], 0)

    def test_the_field_histogram_counts_what_the_tree_proves(self):
        self.add_case("01-legacy")
        os.makedirs(os.path.join(self.tool.DECISIONS, "01"))
        self.tool.freeze()
        r = self.tool.audit()
        self.assertEqual(r["per_field"]["id"], 1)
        self.assertEqual(r["per_field"]["input"], 1)
        self.assertEqual(r["per_field"]["expected_output"], 1)
        self.assertEqual(r["per_field"]["contributor"], 0)

    def test_a_half_filled_metadata_file_does_not_count(self):
        meta = dict(FULL, objective="   ")
        self.tool.freeze()
        self.add_case("97-half", meta)
        r = self.tool.audit()
        self.assertEqual(len(r["new_incomplete"]), 1)
        self.assertIn("objective", r["new_incomplete"][0][1])


class TheRealCorpus(unittest.TestCase):
    def test_the_shipped_baseline_covers_every_case_already_here(self):
        tool = load_tool()
        known = set(tool.load_baseline().get("known", []))
        current = set(tool.case_dirs())
        self.assertEqual(current - known, set(),
                         "a case exists that the baseline does not list; either add it "
                         "to the baseline deliberately or give it all ten fields")


if __name__ == "__main__":
    unittest.main()