"""The report is a reading, and a reading that writes is no longer a reading.

Two things are checked here that a unit test of `collect()` would miss: that the tool
runs to completion on the real tree, and that running it leaves the working tree exactly
as it was. The second is the one that matters - a "report only" tool that touches a file
is a tool whose output cannot be trusted to describe the state before it ran.
"""

import json
import os
import subprocess
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TOOL = os.path.join(REPO, "tools", "absence_report.py")


def git_status():
    try:
        out = subprocess.check_output(["git", "status", "--porcelain"], cwd=REPO,
                                      stderr=subprocess.DEVNULL)
    except Exception:
        return None
    return out.decode()


class TestAbsenceReport(unittest.TestCase):
    human = None
    machine = None
    status_before = None

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(TOOL):
            raise unittest.SkipTest("tools/absence_report.py is not in this tree")
        cls.status_before = git_status()
        cls.human = subprocess.run([sys.executable, TOOL], cwd=REPO,
                                   capture_output=True, text=True, timeout=300)
        cls.machine = subprocess.run([sys.executable, TOOL, "--json"], cwd=REPO,
                                     capture_output=True, text=True, timeout=300)

    def run_tool(self, *args):
        return self.machine if args and args[0] == "--json" else self.human

    def test_it_runs_and_prints_counts(self):
        r = self.run_tool()
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("ABSENCE REPORT", r.stdout)
        for phrase in ("admissions found", "pages carrying them", "cited in the limits section"):
            self.assertIn(phrase, r.stdout)

    def test_it_finds_admissions_across_pages(self):
        """The count is the claim, not one particular filename.

        The first version asserted that `README.md` was among the pages. It passed in the
        checkout and failed in the sdist, which does not ship the root README - the same
        shape of mistake as the module that read `.github/` from an archive that has no
        `.github`. What the tool promises is coverage of whatever pages exist here.
        """
        doc = json.loads(self.run_tool("--json").stdout)
        self.assertGreater(doc["admissions"], 20)
        self.assertGreaterEqual(doc["pages_with_admissions"], 10)
        # When the README is present it must be among them: it has the most readers and is
        # the page most likely to hide a limitation behind optimistic prose.
        if os.path.exists(os.path.join(REPO, "README.md")):
            self.assertIn("README.md", doc["by_page"])

    def test_it_writes_nothing(self):
        if self.status_before is None:
            self.skipTest("not a git checkout")
        self.assertEqual(git_status(), self.status_before, "the report changed the working tree")

    def test_a_bare_cannot_is_not_an_admission(self):
        # The pattern is deliberately narrow: "cannot" appears in every paragraph that
        # explains a verification step, and counting those produced a report nobody read.
        sys.path.insert(0, os.path.join(REPO, "tools"))
        try:
            import absence_report as ar
        finally:
            sys.path.pop(0)
        self.assertIsNone(ar.ADMIT.search("The verifier cannot open the file and exits 2."))
        self.assertIsNotNone(ar.ADMIT.search("This is not covered by the evidence root."))


if __name__ == "__main__":
    unittest.main()
