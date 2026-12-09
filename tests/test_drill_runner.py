"""The drills break something real, and the statuses cannot be talked upwards.

The order (§六) wants eight scenarios, each recording event, impact, detection
time, recovery, result and residual risk - and (§四) wants the emergency stop
actually tested. This file checks the part that can be checked here: that each
drill is a real operation rather than a paragraph, that six fields are filled,
that a drill which was not executed says UNKNOWN instead of inheriting a PASS,
and that `result_status` has no path from something worse to PASS.

The ORB drill is the interesting one: it is recorded as UNKNOWN on purpose. A
test asserts it stays UNKNOWN, because the day someone types PASS there is the
day this repository starts claiming an emergency stop it never pulled.
"""

import importlib.util
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
for p in (ROOT, TOOLS):
    if p not in sys.path:
        sys.path.insert(0, p)


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TheStatusLattice(unittest.TestCase):
    def setUp(self):
        self.rs = load("result_status", "result_status.py")

    def test_nothing_worse_ever_becomes_pass(self):
        all_statuses = list(self.rs.STATUSES)
        for a in all_statuses:
            for b in all_statuses:
                out = self.rs.combine([a, b])
                if a != "PASS" or b != "PASS":
                    self.assertNotEqual(out, "PASS", (a, b))
                else:
                    self.assertEqual(out, "PASS")

    def test_empty_is_unknown_not_pass(self):
        self.assertEqual(self.rs.combine([]), "UNKNOWN")

    def test_an_unknown_word_is_refused(self):
        with self.assertRaises(ValueError):
            self.rs.combine(["OK"])

    def test_failed_outranks_everything(self):
        for other in ("PASS", "UNKNOWN", "INCOMPLETE", "BLOCKED"):
            self.assertEqual(self.rs.combine(["FAILED", other]), "FAILED")


class TheDrills(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load("drill_runner", "drill_runner.py")
        cls.records = cls.tool.run_all()

    def by_id(self):
        return {r["id"]: r for r in self.records}

    def test_eight_scenarios_each_with_six_fields(self):
        self.assertEqual([r["id"] for r in self.records], ["D%d" % i for i in range(1, 9)])
        for r in self.records:
            for key in self.tool.REQUIRED:
                self.assertTrue(str(r[key]).strip(), "%s: %s empty" % (r["id"], key))

    def test_the_shipped_records_match_a_fresh_run(self):
        shipped = self.tool.load_records() if hasattr(self.tool, "load_records") else None
        self.assertIsNotNone(shipped, "drill_runner should expose load_records()")
        fresh = {r["id"]: r["status"] for r in self.records}
        for did, rec in shipped.items():
            self.assertEqual(rec["status"], fresh[did],
                             "%s: shipped %s, drills now say %s"
                             % (did, rec["status"], fresh[did]))

    def test_a_tampered_vector_is_actually_detected(self):
        d2 = self.by_id()["D2"]
        self.assertEqual(d2["status"], "PASS")
        self.assertIn("content_hash", d2["detect"])

    def test_a_lying_verifier_is_downgraded(self):
        d3 = self.by_id()["D3"]
        self.assertEqual(d3["status"], "PASS")
        self.assertIn("UNKNOWN", " ".join(d3["recovery"]))

    def test_the_corrupt_receipt_is_not_rewritten(self):
        d4 = self.by_id()["D4"]
        self.assertIn("sha256", d4["detect"])
        self.assertIn("没有偷偷重写", d4["detect"])

    def test_the_orb_drill_stays_unverified(self):
        d6 = self.by_id()["D6"]
        self.assertEqual(d6["status"], "UNKNOWN",
                         "§四 requires the emergency stop to be tested; until it is, "
                         "this drill may not read PASS")
        self.assertIn("§四", d6["residual"])

    def test_a_release_rollback_cannot_be_faked(self):
        self.assertEqual(self.by_id()["D8"]["status"], "UNKNOWN")

    def test_the_aggregate_is_the_worst(self):
        statuses = [r["status"] for r in self.records]
        worst = self.tool.rs.combine(statuses)
        for s in statuses:
            self.assertGreaterEqual(self.tool.rs.SEVERITY[worst],
                                    self.tool.rs.SEVERITY[s])

    def test_detection_time_is_measured_not_declared(self):
        for r in self.records:
            self.assertIsInstance(r["detect_ms"], int)
            self.assertGreaterEqual(r["detect_ms"], 0)

    def test_the_missing_time_field_is_caught(self):
        broken = [dict(r) for r in self.records]
        del broken[0]["detect"]
        self.assertTrue(any("missing" in p for p in self.tool.check(broken)))

    def test_a_seventh_drill_is_caught(self):
        extra = [dict(r) for r in self.records] + [dict(self.records[0], id="D9")]
        self.assertTrue(any("eight drills" in p for p in self.tool.check(extra)))

    def test_orb_and_release_have_no_evidence_dict_mistake(self):
        """Two drills ran nothing; an empty evidence dict is fine, a fake one is not."""
        for did in ("D6", "D8"):
            self.assertEqual(self.by_id()[did]["evidence"], {})


class ItDoesNotTouchTheTree(unittest.TestCase):
    def test_drills_leave_the_repository_alone(self):
        tool = load("drill_runner_iso", "drill_runner.py")
        before = {}
        for rel in ("conformance/cases/01-the-shipped-package-untouched/evidence/files/action-log.txt",
                    "docs/outsider-rerun-receipt.json"):
            path = os.path.join(ROOT, rel)
            before[rel] = (os.path.getsize(path), os.path.getmtime(path))
        with tempfile.TemporaryDirectory(prefix="uibc-drill-iso-") as tmp:
            tool.drill_2_vector_tampered(tmp)
            tool.drill_4_evidence_corrupt(tmp)
        for rel, want in before.items():
            path = os.path.join(ROOT, rel)
            self.assertEqual((os.path.getsize(path), os.path.getmtime(path)), want,
                             "the drill modified the repository: %s" % rel)


if __name__ == "__main__":
    unittest.main()