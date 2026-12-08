"""Downloads may not become adoption, and a loop may not be claimed without a metric.

Execution order nine says both in one breath: section 9 forbids substituting
downloads or stars for adoption, section 10 asks for seven distinct levels. Each
test below is a way a project could satisfy the words and not the rule -- a
download count promoted to 试用, a loop declared PRESENT with nothing behind it,
the maintainer listed as an external party under another spelling, an artefact
counted as present when the file is gone.
"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "adoption_report", ROOT / "tools" / "adoption_report.py")


def load():
    mod = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(mod)
    return mod


ADOPT = load()


def metric(**over):
    base = {
        "id": "ADOPT-01", "label": "独立贡献者数量", "value": 0, "unit": "people",
        "depth": "NONE",
        "evidence": [{"kind": "repo_scan", "ref": "git log"}],
        "party": "", "method": "count authors",
    }
    base.update(over)
    return base


def doc(metrics, loops=None, funnel=None):
    return {
        "as_of": "2026-12-08",
        "tiers": ADOPT.TIERS,
        "maintainer_aliases": ["Xinghua Zhao", "Steven Zhao"],
        "metrics": metrics,
        "loops": loops or [],
        "funnel": funnel or [],
        "reach": {},
    }


def run(d):
    return ADOPT.check(d, root=ROOT)


class DepthHonesty(unittest.TestCase):
    def test_zero_at_none_is_fine(self):
        self.assertEqual(run(doc([metric()]))["violations"], [])

    def test_downloads_alone_cannot_be_trial(self):
        m = metric(value=5, depth="试用", party="Some Org",
                   evidence=[{"kind": "public_metric", "ref": "pypistats"}])
        codes = [v["code"] for v in run(doc([m]))["violations"]]
        self.assertIn("A3", codes)

    def test_trial_needs_a_third_party_receipt_not_only_a_scan(self):
        m = metric(value=1, depth="试用", party="Some Org",
                   evidence=[{"kind": "repo_scan", "ref": "our own notes"}])
        codes = [v["code"] for v in run(doc([m]))["violations"]]
        self.assertIn("A2", codes)

    def test_trial_with_a_receipt_and_a_party_passes(self):
        m = metric(value=1, depth="试用", party="Some Org",
                   evidence=[{"kind": "receipt", "ref": "receipts/2026-12-08.json"}])
        self.assertEqual(run(doc([m]))["violations"], [])

    def test_trial_without_a_party_is_rejected(self):
        m = metric(value=1, depth="试用",
                   evidence=[{"kind": "receipt", "ref": "r.json"}])
        self.assertIn("A2", [v["code"] for v in run(doc([m]))["violations"]])

    def test_the_maintainer_under_another_spelling_is_not_an_external_party(self):
        m = metric(value=1, depth="集成", party="Steven Zhao",
                   evidence=[{"kind": "receipt", "ref": "r.json"}])
        self.assertIn("A7", [v["code"] for v in run(doc([m]))["violations"]])

    def test_none_with_a_positive_value_is_rejected(self):
        self.assertIn("A4", [v["code"] for v in run(doc([metric(value=3, depth="NONE")]))["violations"]])

    def test_zero_with_a_deeper_depth_is_rejected(self):
        # Zero measured downloads is a measurement; zero people at 试用 is not.
        ok = metric(value=0, depth="下载", evidence=[{"kind": "public_metric", "ref": "x"}])
        self.assertEqual(run(doc([ok]))["violations"], [])
        bad = metric(value=0, depth="试用", party="Some Org",
                     evidence=[{"kind": "receipt", "ref": "r.json"}])
        self.assertIn("A4", [v["code"] for v in run(doc([bad]))["violations"]])

    def test_a_value_without_evidence_is_rejected(self):
        self.assertIn("A1", [v["code"] for v in run(doc([metric(value=2, depth="注册", evidence=[])]))["violations"]])

    def test_unknown_tier_is_rejected(self):
        self.assertIn("A1", [v["code"] for v in run(doc([metric(depth="采用")]))["violations"]])


class Loops(unittest.TestCase):
    def test_present_loop_needs_a_deep_metric(self):
        loop = {"id": "L1", "name": "x", "state": "PRESENT", "reading": "r", "backing": ["ADOPT-04"]}
        codes = [v["code"] for v in run(doc([metric()], loops=[loop]))["violations"]]
        self.assertIn("A5", codes)

    def test_present_loop_with_a_deep_metric_passes(self):
        m = metric(id="ADOPT-04", value=1, depth="集成", party="Some Org",
                   evidence=[{"kind": "receipt", "ref": "r.json"}])
        loop = {"id": "L1", "name": "x", "state": "PRESENT", "reading": "r", "backing": ["ADOPT-04"]}
        self.assertEqual(run(doc([m], loops=[loop]))["violations"], [])

    def test_no_signal_loop_is_always_allowed(self):
        loop = {"id": "L1", "name": "x", "state": "NO-SIGNAL", "reading": "r", "backing": []}
        self.assertEqual(run(doc([metric()], loops=[loop]))["violations"], [])


class Funnel(unittest.TestCase):
    def test_missing_file_is_a_missing_item(self):
        f = [{"id": "F1", "item": "Quick Start", "path": "NO-SUCH.md", "verified": True}]
        self.assertIn("A6", [v["code"] for v in run(doc([metric()], funnel=f))["violations"]])

    def test_present_is_counted_separately_from_verified(self):
        f = [{"id": "F1", "item": "a", "path": "QUICKSTART.md", "verified": True},
             {"id": "F2", "item": "b", "path": "README.md", "verified": False}]
        r = run(doc([metric()], funnel=f))
        self.assertEqual((r["funnel_total"], r["funnel_verified"]), (2, 1))


class ShippedFile(unittest.TestCase):
    def test_the_repository_snapshot_is_clean(self):
        r = run(ADOPT.load(ROOT / "governance" / "adoption.json"))
        self.assertEqual(r["violations"], [], r["violations"])

    def test_no_metric_claims_adoption_today(self):
        # If this ever fails, somebody gave a metric a party and a receipt --
        # which is good news, but it has to be visible in a diff rather than in
        # a paragraph.
        r = run(ADOPT.load(ROOT / "governance" / "adoption.json"))
        self.assertEqual(r["adopting"], [])


if __name__ == "__main__":
    unittest.main()