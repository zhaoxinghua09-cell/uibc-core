"""The ledger's rules must bite, and ACCEPTED must not be reachable by editing a word.

Execution order eight, section 3: VERIFIED is not ACCEPTED. Section 11: a task
without evidence is only "to be verified". Section 7: a later module may not
quietly cover an earlier failure. Each of those is a test below, in the direction
that would let the project lie to itself -- a validator that only fails on
malformed JSON would pass all of them.

The last test runs the shipped `governance/tasks.json` through the same checks.
If this repository's own ledger ever stops being clean, the first CI run after
that edit is the right place to find out, not a reviewer six weeks later.
"""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("ledger_check", ROOT / "tools" / "ledger_check.py")


def load():
    mod = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(mod)
    return mod


LEDGER = load()


def task(**over):
    base = {
        "task_id": "CORE-001",
        "module": "CORE",
        "task": "t",
        "priority": "P1",
        "owner": "A",
        "reviewer": "B",
        "dependency": [],
        "baseline_sha": "f0059c15",
        "acceptance": "a",
        "evidence": ["docs/INVARIANTS.md"],
        "status": "VERIFIED",
        "approval": {"state": "none", "by": "", "at": "", "how": "", "ref": ""},
        "risk": "r",
    }
    base.update(over)
    return base


def doc(*tasks):
    return {"schema": "uibc-task-ledger/1", "modules": {"CORE": "UIBC-Core"}, "tasks": list(tasks)}


def run(d, root=ROOT, sha_ok=True):
    return LEDGER.check(d, root=root, sha_exists=lambda s: sha_ok)


class SchemaAndIds(unittest.TestCase):
    def test_clean_ledger_has_no_violations(self):
        self.assertEqual(run(doc(task()))["violations"], [])

    def test_missing_field_is_named(self):
        t = task()
        del t["acceptance"]
        v = run(doc(t))["violations"]
        self.assertEqual([x["code"] for x in v], ["L1"])
        self.assertIn("acceptance", v[0]["message"])

    def test_typo_field_is_not_ignored(self):
        # `reviewr` would otherwise sit next to `reviewer` and look reviewed.
        v = run(doc(task(reviewr="B")))["violations"]
        self.assertEqual([x["code"] for x in v], ["L1"])

    def test_id_prefix_must_match_module(self):
        v = run(doc(task(task_id="CORE-002", module="BENCH")))["violations"]
        self.assertIn("L2", [x["code"] for x in v])

    def test_duplicate_id_is_rejected(self):
        v = run(doc(task(), task()))["violations"]
        self.assertIn("L3", [x["code"] for x in v])

    def test_status_and_priority_enums(self):
        v = run(doc(task(status="DONE"), task(task_id="CORE-002", priority="P9")))["violations"]
        self.assertEqual([x["code"] for x in v], ["L4", "L4"])


class Dependencies(unittest.TestCase):
    def test_missing_dependency_is_rejected(self):
        v = run(doc(task(dependency=["CORE-999"])))["violations"]
        self.assertEqual([x["code"] for x in v], ["L5"])

    def test_cycle_is_rejected(self):
        v = run(doc(task(task_id="CORE-001", dependency=["CORE-002"]),
                    task(task_id="CORE-002", dependency=["CORE-001"])))["violations"]
        self.assertIn("L5", [x["code"] for x in v])

    def test_verified_on_top_of_in_progress_is_rejected(self):
        # Section 7's "a later stage may not cover an earlier failure".
        v = run(doc(task(task_id="CORE-001", status="IN_PROGRESS"),
                    task(task_id="CORE-002", status="VERIFIED", dependency=["CORE-001"])))["violations"]
        self.assertEqual([x["code"] for x in v], ["L6"])

    def test_blocked_dependency_satisfies_a_ready_task(self):
        v = run(doc(task(task_id="CORE-001", status="BLOCKED"),
                    task(task_id="CORE-002", status="READY", dependency=["CORE-001"])))["violations"]
        self.assertEqual(v, [])


class Evidence(unittest.TestCase):
    def test_verified_needs_evidence(self):
        v = run(doc(task(evidence=[])))["violations"]
        self.assertEqual([x["code"] for x in v], ["L7"])

    def test_declared_evidence_must_exist(self):
        v = run(doc(task(evidence=["docs/NOT-A-FILE.md"])))["violations"]
        self.assertEqual([x["code"] for x in v], ["L7"])

    def test_pending_is_allowed_below_verified_only(self):
        ok = run(doc(task(status="READY", evidence=["pending:not yet"])))
        self.assertEqual(ok["violations"], [])
        bad = run(doc(task(status="VERIFIED", evidence=["pending:not yet"])))
        self.assertIn("L7", [x["code"] for x in bad["violations"]])

    def test_verified_on_external_evidence_alone_is_rejected(self):
        v = run(doc(task(evidence=["external:some-other-repo@main"])))["violations"]
        self.assertEqual([x["code"] for x in v], ["L9"])


class Accepted(unittest.TestCase):
    def accepted(self, **over):
        base = dict(status="ACCEPTED",
                    approval={"state": "approved", "by": "C", "at": "2026-12-08",
                              "how": "邮件确认", "ref": "thread:1"},
                    verified_at="2026-12-08")
        base.update(over)
        return task(**base)

    def test_full_accepted_task_passes(self):
        self.assertEqual(run(doc(self.accepted()))["violations"], [])

    def test_owner_cannot_review_own_task(self):
        v = run(doc(self.accepted(reviewer="A")))["violations"]
        self.assertEqual([x["code"] for x in v], ["L8"])

    def test_no_reviewer_is_rejected(self):
        v = run(doc(self.accepted(reviewer="UNASSIGNED")))["violations"]
        self.assertIn("L8", [x["code"] for x in v])

    def test_approval_must_be_approved_not_requested(self):
        v = run(doc(self.accepted(approval={"state": "requested", "by": "C",
                                            "at": "2026-12-08", "how": "h", "ref": "r"})))["violations"]
        self.assertIn("L8", [x["code"] for x in v])

    def test_approval_needs_who_and_when(self):
        v = run(doc(self.accepted(approval={"state": "approved", "by": "",
                                            "at": "", "how": "h", "ref": "r"})))["violations"]
        self.assertEqual(len([x for x in v if x["code"] == "L8"]), 2)

    def test_verified_at_is_required(self):
        v = run(doc(self.accepted(verified_at="")))["violations"]
        self.assertIn("L8", [x["code"] for x in v])

    def test_section11_field_cannot_be_empty(self):
        v = run(doc(self.accepted(risk="")))["violations"]
        self.assertIn("L8", [x["code"] for x in v])


class Baseline(unittest.TestCase):
    def test_unknown_commit_is_rejected(self):
        v = run(doc(task()), sha_ok=False)["violations"]
        self.assertEqual([x["code"] for x in v], ["L10"])

    def test_external_baseline_is_allowed(self):
        v = run(doc(task(baseline_sha="external:UIBC/vectors@main")))["violations"]
        self.assertEqual(v, [])


class ShippedLedger(unittest.TestCase):
    def test_the_repository_ledger_is_clean(self):
        report = run(LEDGER.load(ROOT / "governance" / "tasks.json"))
        self.assertEqual(report["violations"], [], report["violations"])

    def test_nothing_is_accepted_without_a_second_person(self):
        # Not a style rule: with one maintainer this must be zero, and if it ever
        # is not, somebody signed something without a reviewer existing.
        report = run(LEDGER.load(ROOT / "governance" / "tasks.json"))
        self.assertEqual(report["status"]["ACCEPTED"], 0)


if __name__ == "__main__":
    unittest.main()