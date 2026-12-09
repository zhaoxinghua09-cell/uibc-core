"""A P0 has to stop its capability, and a drill has to have the last word.

Two contracts, and both of them are about the same failure: a register that
reads well while the thing it registers is broken.

* §二 says a P0 blocks the related capability from being marked as fully
  passing. So a capability claiming PASS with a P0 that is not MITIGATED is a
  build failure, not a style question.
* an entry whose status is verified by a drill may not be rosier than that
  drill. Type MITIGATED next to an INCOMPLETE drill and this file fails.

The rest is hygiene: levels and layers from the order's own vocabulary, a P0
with no evidence path, a basis-less claim.
"""

import copy
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "failure_register.py")


def load_tool():
    spec = importlib.util.spec_from_file_location("failure_register", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TheRegister(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()
        cls.doc = cls.tool.load()
        cls.drills = cls.tool.load_drills()
        cls.m = cls.tool.measure(cls.doc, cls.drills)

    def setUp(self):
        self.doc = copy.deepcopy(self.doc)

    def problems(self):
        m = self.tool.measure(self.doc, self.drills)
        return self.tool.check(self.doc, m, self.drills)

    def test_the_shipped_file_is_consistent(self):
        self.assertEqual(self.tool.check(self.doc, self.m, self.drills), [])

    def test_every_p0_has_a_verification_path(self):
        for e in self.doc["entries"]:
            if e["level"] == "P0":
                self.assertTrue(e.get("verified_by") or e.get("evidence"),
                                "%s is a P0 with nothing behind it" % e["id"])

    def test_a_capability_may_not_pass_over_an_open_p0(self):
        cap = next(c for c in self.doc["capabilities"] if c["claim"] == "PASS")
        entry = next(e for e in self.doc["entries"] if e["id"] == cap["entries"][0])
        entry["level"] = "P0"
        entry["status"] = "OPEN"
        entry["verified_by"] = None
        self.assertTrue(any("claims PASS but P0" in p for p in self.problems()),
                        "an open P0 no longer stops the capability")

    def test_a_capability_may_pass_over_a_mitigated_p0(self):
        cap = next(c for c in self.doc["capabilities"] if c["claim"] == "PASS")
        entry = next(e for e in self.doc["entries"] if e["id"] == cap["entries"][0])
        entry["level"] = "P0"
        entry["status"] = "MITIGATED"
        entry["verified_by"] = "D3"
        self.assertEqual(self.problems(), [])

    def test_the_register_may_not_be_rosier_than_the_drill(self):
        entry = next(e for e in self.doc["entries"] if e.get("verified_by"))
        rec = self.drills[entry["verified_by"]]
        was = (entry["status"], rec["status"])
        entry["status"] = "MITIGATED"
        rec["status"] = "INCOMPLETE"
        try:
            self.assertTrue(any("rosier" in p for p in self.problems()))
        finally:
            entry["status"], rec["status"] = was

    def test_a_p0_with_no_evidence_is_an_opinion(self):
        entry = next(e for e in self.doc["entries"] if e["level"] == "P0")
        entry["evidence"] = []
        self.assertTrue(any("opinion" in p for p in self.problems()))

    def test_an_unknown_level_is_rejected(self):
        self.doc["entries"][0]["level"] = "P9"
        self.assertTrue(any("P9" in p for p in self.problems()))

    def test_a_layer_outside_the_order_is_rejected(self):
        self.doc["entries"][0]["layer"] = "SomebodyElse"
        self.assertTrue(any("SomebodyElse" in p for p in self.problems()))

    def test_the_duplicate_is_caught(self):
        twin = copy.deepcopy(self.doc["entries"][0])
        self.doc["entries"].append(twin)
        self.assertTrue(any("duplicate" in p for p in self.problems()))

    def test_seven_layers_are_covered(self):
        layers = {e["layer"] for e in self.doc["entries"]}
        self.assertEqual(layers, set(self.doc["layers"]),
                         "§三 names seven layers to isolate; one is missing")

    def test_the_page_is_a_fresh_render(self):
        page = os.path.join(ROOT, "docs", "RESILIENCE.md")
        self.assertTrue(os.path.isfile(page), "docs/RESILIENCE.md is missing")
        with open(page, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), self.tool.render(self.doc, self.m, self.drills))


class TheIndicators(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()
        cls.doc = cls.tool.load()
        cls.drills = cls.tool.load_drills()
        cls.m = cls.tool.measure(cls.doc, cls.drills)

    def test_eight_indicators_none_invented(self):
        ind = self.tool.indicators(self.doc, self.m)
        self.assertEqual(len(ind), 8)
        for _, _, value, method, depth in ind:
            self.assertTrue(method.strip())
            if depth == "UNKNOWN":
                self.assertEqual(value, "UNKNOWN", "an unknown is not a number")
            if value == "UNKNOWN":
                self.assertEqual(depth, "UNKNOWN", "a string UNKNOWN must not claim COUNTED")

    def test_unresolved_p0_is_the_counted_number(self):
        ind = dict((i[0], i[2]) for i in self.tool.indicators(self.doc, self.m))
        self.assertEqual(int(ind["A6"]), self.m["p0_open"])


if __name__ == "__main__":
    unittest.main()