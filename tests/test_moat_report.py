"""The moat page and the stage gate answer to evidence, not to the calendar.

Four things this file could get away with, and does not:

* a moat citing evidence that is not there;
* a moat with no gap - which is an advertisement, not a moat;
* an indicator marked UNKNOWN while claiming to be counted;
* a stage reached because time passed rather than because a predicate held.

The stage tests are the important ones: the order says no automatic promotion by
date, so a `date` added to a stage must be invisible to the gate.
"""

import copy
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "moat_report.py")


def load_tool():
    spec = importlib.util.spec_from_file_location("moat_report", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TheMoats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()
        cls.doc = cls.tool.load()
        cls.metrics = cls.tool.measure(cls.doc)

    def test_the_shipped_file_is_consistent(self):
        self.assertEqual(self.tool.check(self.doc, self.metrics), [])

    def test_a_moat_citing_a_missing_path_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["moats"][0]["evidence"].append("docs/THIS-DOES-NOT-EXIST.md")
        found = self.tool.check(doc, self.metrics)
        self.assertTrue(any("does not exist" in f for f in found), found)

    def test_a_moat_without_a_gap_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["moats"][1]["gap"] = "   "
        found = self.tool.check(doc, self.metrics)
        self.assertTrue(any("no gap" in f for f in found), found)

    def test_all_five_moats_are_named(self):
        self.assertEqual(len(self.doc["moats"]), 5)

    def test_nine_indicators(self):
        self.assertEqual(len(self.doc["indicators"]), 9)

    def test_an_unknown_is_not_allowed_to_call_itself_counted(self):
        doc = copy.deepcopy(self.doc)
        for item in doc["indicators"]:
            if item["depth"] == "UNKNOWN":
                item["depth"] = "COUNTED"
        found = self.tool.check(doc, self.metrics)
        self.assertTrue(any("an unknown is not a count" in f for f in found), found)

    def test_the_objective_numbers_are_zero_where_they_are_zero(self):
        # Not a style preference: these two are the whole reason the gate stops
        # at S2. If either becomes non-zero, a human changed it deliberately.
        # A tree without .git (an sdist) reads these from governance/authors.json
        # instead of counting them, so the assertion only means something in a
        # clone.
        if not os.path.isdir(os.path.join(ROOT, ".git")):
            self.skipTest("no .git in this copy: author counts come from the recorded file")
        self.assertEqual(self.metrics["external_authors"], 0)
        self.assertEqual(self.metrics["adoption_at_trial"], 0)


class TheStageGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()
        cls.doc = cls.tool.load()
        cls.metrics = cls.tool.measure(cls.doc)

    def test_the_current_stage_is_read_from_the_metrics(self):
        reached, blocked = self.tool.stage(self.doc, self.metrics)
        self.assertEqual(reached, "S1")
        self.assertIsNotNone(blocked, "S2 should be blocked by the declared predicates")
        self.assertIn(blocked[0]["id"], {"S2", "S3", "S4", "S5"})

    def test_a_date_on_a_stage_changes_nothing(self):
        doc = copy.deepcopy(self.doc)
        for st in doc["stages"]:
            st["date"] = "2030-01-01"
            st["as_of"] = "2030-01-01"
        before = self.tool.stage(self.doc, self.metrics)
        after = self.tool.stage(doc, self.metrics)
        self.assertEqual(before[0], after[0])
        self.assertEqual((before[1][0]["id"] if before[1] else None),
                         (after[1][0]["id"] if after[1] else None))

    def test_a_satisfied_predicate_set_does_advance(self):
        metrics = dict(self.metrics, V2=2, V4=2, V1=1, V5=1, V7=3, V6=3)
        reached, _ = self.tool.stage(self.doc, metrics)
        self.assertEqual(reached, "S5",
                         "the gate must be able to open - a gate that can never "
                         "open is a wall, and nobody would trust its refusals")

    def test_an_unknown_metric_blocks_rather_than_passes(self):
        metrics = dict(self.metrics, V2="UNKNOWN", V4="UNKNOWN")
        reached, blocked = self.tool.stage(self.doc, metrics)
        self.assertEqual(reached, "S1")
        self.assertIsNotNone(blocked)

    def test_the_page_is_the_file_rendered(self):
        page = os.path.join(ROOT, "docs", "MOATS-AND-STAGES.md")
        with open(page, encoding="utf-8") as fh:
            on_disk = fh.read()
        reached, blocked = self.tool.stage(self.doc, self.metrics)
        rendered = self.tool.render(self.doc, self.metrics, reached, blocked)
        self.assertEqual(on_disk, rendered,
                         "docs/MOATS-AND-STAGES.md is stale; regenerate with "
                         "`python tools/moat_report.py --write`")


if __name__ == "__main__":
    unittest.main()