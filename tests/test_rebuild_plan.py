"""`--plan` has to be safe to run at any moment, including in the middle of a mess.

It is the command a person reaches for when they do not know what to do next, which
means it will be run on a stale tree, a dirty tree, and a tree mid-reseal. If it wrote
anything, the command you run when confused would change the thing you are confused
about.
"""

import os
import subprocess
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TOOL = os.path.join(REPO, "tools", "rebuild.py")


def git_status():
    try:
        return subprocess.check_output(["git", "status", "--porcelain"], cwd=REPO,
                                       stderr=subprocess.DEVNULL).decode()
    except Exception:
        return None


class TestRebuildPlan(unittest.TestCase):
    plan = None
    status_before = None

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(TOOL):
            raise unittest.SkipTest("tools/rebuild.py is not in this tree")
        if not os.path.isdir(os.path.join(REPO, ".git")):
            # The plan reads HEAD and every step is a git-aware check; outside a checkout
            # there is no head to plan from, so the honest outcome is "not applicable".
            raise unittest.SkipTest("--plan needs a git work tree")
        # One run for four assertions: --plan walks the whole tree, and four legs of CI
        # do not need to pay for that four times.
        cls.status_before = git_status()
        cls.plan = subprocess.run([sys.executable, TOOL, "--plan"], cwd=REPO,
                                  capture_output=True, text=True, timeout=600)

    def run_plan(self):
        return self.plan

    def test_it_exits_zero_and_says_it_writes_nothing(self):
        r = self.run_plan()
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("nothing is written by this command", r.stdout)

    def test_it_prints_the_three_steps_in_order(self):
        r = self.run_plan()
        body = r.stdout
        first = body.find("--all")
        second = body.find("--all", first + 1)
        stable = body.find("--stable")
        self.assertGreater(first, -1)
        self.assertGreater(second, first, "--plan lost the second rebuild")
        self.assertGreater(stable, second, "--stable must come after the second --all")
        self.assertIn("tracked path moved", body)

    def test_it_reports_the_head_it_is_planning_from(self):
        r = self.run_plan()
        self.assertIn("head", r.stdout)

    def test_it_writes_nothing(self):
        if self.status_before is None:
            self.skipTest("not a git checkout")
        self.assertEqual(git_status(), self.status_before, "--plan changed the working tree")


if __name__ == "__main__":
    unittest.main()
