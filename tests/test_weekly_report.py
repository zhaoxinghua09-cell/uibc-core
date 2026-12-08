"""The report must say "not recorded" rather than invent a row.

Section 10 asks for external adoption and commercial opportunity in the weekly
report. Neither is derivable from a repository, and the temptation is to render
an empty bullet or a sentence that sounds like a number. Both read as "nothing to
report"; `未登记` reads as "nobody has recorded this", which is the difference
between a gap and a zero.
"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("weekly_report", ROOT / "tools" / "weekly_report.py")


def load():
    mod = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(mod)
    return mod


REPORT = load()


def task(tid, status="VERIFIED", priority="P1", **over):
    base = {"task_id": tid, "task": "t", "status": status, "priority": priority,
            "owner": "A", "reviewer": "UNASSIGNED",
            "approval": {"state": "none", "by": "", "at": "", "how": "", "ref": ""}}
    base.update(over)
    return base


class Sections(unittest.TestCase):
    def build(self, tasks, checks=None):
        return REPORT.build(tasks, [], checks, "2026-12-01", "2026-12-08")

    def test_unrecorded_sections_say_so(self):
        text = REPORT.render(self.build([task("CORE-001")]))
        self.assertIn("外部采用证据：未登记", text)
        self.assertIn("商业机会：未登记", text)

    def test_ci_is_not_assumed_green(self):
        text = REPORT.render(self.build([task("CORE-001")]))
        self.assertIn("未取", text)
        self.assertNotIn("success=0 skipped=0", text)

    def test_ci_counts_come_from_the_payload(self):
        checks = {"check_runs": [
            {"name": "a", "conclusion": "success"},
            {"name": "b", "conclusion": "skipped"},
            {"name": "c", "conclusion": "failure"},
            {"name": "d", "conclusion": None},
        ]}
        ck = REPORT.check_counts(checks)
        self.assertEqual((ck["success"], ck["skipped"], ck["failed"], ck["other"]), (1, 1, 1, 1))
        self.assertEqual(ck["failed_names"], ["c"])

    def test_accepted_zero_is_stated_plainly(self):
        text = REPORT.render(self.build([task("CORE-001")]))
        self.assertIn("没有第二个人签署过任何任务", text)


class Priorities(unittest.TestCase):
    def test_five_at_most_and_p0_first(self):
        tasks = [task(f"CORE-00{i}", status="READY", priority="P1") for i in range(1, 6)]
        tasks.append(task("CORE-009", status="BLOCKED", priority="P0"))
        picked = REPORT.top_five(tasks)
        self.assertEqual(len(picked), 5)
        self.assertEqual(picked[0]["task_id"], "CORE-009")

    def test_accepted_tasks_are_not_next_week_work(self):
        picked = REPORT.top_five([task("CORE-001", status="ACCEPTED")])
        self.assertEqual(picked, [])


class Independence(unittest.TestCase):
    def test_only_a_second_person_counts_as_independent_verification(self):
        approved_by_owner = task("CORE-001", approval={"state": "approved", "by": "A",
                                                       "at": "d", "how": "h", "ref": "r"})
        approved_by_other = task("CORE-002", approval={"state": "approved", "by": "B",
                                                       "at": "d", "how": "h", "ref": "r"})
        report = REPORT.build([approved_by_owner, approved_by_other], [], None,
                              "2026-12-01", "2026-12-08")
        self.assertEqual(report["independent"], ["CORE-002"])


if __name__ == "__main__":
    unittest.main()