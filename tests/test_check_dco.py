"""The DCO checker must fail on what it claims to catch, and pass on what it should.

Two controls, because a linter that always exits 0 looks identical to a
repository where everything is signed:

  * a commit with no trailer, by a human, must be reported and exit 1
  * a commit with a trailer matching its author must exit 0

The tool is run as a subprocess in a throwaway git repository so that it reads
real commit objects, not a fixture dict.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "check_dco.py"


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)


class TestDcoChecker(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="uibc-dco-"))
        git(self.tmp, "init", "-q")
        git(self.tmp, "config", "user.name", "Test Author")
        git(self.tmp, "config", "user.email", "author@example.org")

    def commit(self, message: str, sign: bool):
        args = ["commit", "-q", "--allow-empty", "-m", message]
        if sign:
            args.append("-s")
        out = git(self.tmp, *args)
        self.assertEqual(out.returncode, 0, out.stderr)

    def run_tool(self):
        return subprocess.run(
            [sys.executable, str(TOOL), "--all"],
            cwd=str(self.tmp), capture_output=True, text=True,
        )

    def test_unsigned_commit_is_refused(self):
        self.commit("no trailer here", sign=False)
        proc = self.run_tool()
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("UNSIGNED", proc.stdout)

    def test_signed_commit_passes(self):
        self.commit("properly signed", sign=True)
        proc = self.run_tool()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("1 signed", proc.stdout)

    def test_signoff_must_match_the_author(self):
        """A sign-off naming someone else does not authorise this commit."""
        self.commit("signed by the wrong person", sign=False)
        body = "Signed-off-by: Somebody Else <else@example.org>\n"
        amend = subprocess.run(
            ["git", "commit", "--amend", "--allow-empty", "-q", "-m", "signed by the wrong person", "-m", body],
            cwd=str(self.tmp), capture_output=True, text=True,
        )
        self.assertEqual(amend.returncode, 0, amend.stderr)
        proc = self.run_tool()
        self.assertEqual(proc.returncode, 1, proc.stdout)

    def test_bot_commits_are_exempt(self):
        out = git(self.tmp, "-c", "user.name=dependabot[bot]",
                  "-c", "user.email=49699333+dependabot[bot]@users.noreply.github.com",
                  "commit", "-q", "--allow-empty", "-m", "bump")
        self.assertEqual(out.returncode, 0, out.stderr)
        proc = self.run_tool()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("1 bot-exempt", proc.stdout)


if __name__ == "__main__":
    unittest.main()