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

    def run_tool(self, *flags: str):
        return subprocess.run(
            [sys.executable, str(TOOL), *(flags or ("--all",))],
            cwd=str(self.tmp), capture_output=True, text=True,
        )

    def head(self) -> str:
        return git(self.tmp, "rev-parse", "HEAD").stdout.strip()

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


class TestCommitFlag(unittest.TestCase):
    """`--commit SHA` judges that commit and nothing behind it.

    This is the fallback the workflow uses when an event carries no usable base
    (a first push whose `before` is forty zeros, or a manual dispatch). If it
    walked the ancestry instead, one old unsigned commit would hold the gate red
    forever and the failure would not name the commit that landed.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="uibc-dco-commit-"))
        git(self.tmp, "init", "-q")
        git(self.tmp, "config", "user.name", "Test Author")
        git(self.tmp, "config", "user.email", "author@example.org")

    def commit(self, message: str, sign: bool) -> str:
        args = ["commit", "-q", "--allow-empty", "-m", message]
        if sign:
            args.append("-s")
        out = git(self.tmp, *args)
        self.assertEqual(out.returncode, 0, out.stderr)
        return git(self.tmp, "rev-parse", "HEAD").stdout.strip()

    def run_tool(self, *flags: str):
        return subprocess.run(
            [sys.executable, str(TOOL), *flags],
            cwd=str(self.tmp), capture_output=True, text=True,
        )

    def test_an_unsigned_commit_on_top_of_unsigned_history_still_passes(self):
        """The point of --commit: the ancestors are not judged."""
        self.commit("old and unsigned", sign=False)
        sha = self.commit("new and signed", sign=True)
        proc = self.run_tool("--commit", sha)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("1 commit(s) checked", proc.stdout)
        self.assertIn("1 signed", proc.stdout)

    def test_the_one_commit_it_judges_is_refused_when_unsigned(self):
        sha = self.commit("landed without a trailer", sign=False)
        proc = self.run_tool("--commit", sha)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("1 commit(s) checked", proc.stdout)
        self.assertIn(sha[:7], proc.stdout)

    def test_all_would_have_failed_that_same_history(self):
        """The negative control for the fallback: --all reads the ancestors.

        Same two commits, two questions: the one that landed passes under
        `--commit`, and the history under `--all` fails on the old one.
        """
        self.commit("old and unsigned", sign=False)
        sha = self.commit("new and signed", sign=True)
        self.assertEqual(self.run_tool("--commit", sha).returncode, 0)
        proc = self.run_tool("--all")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("1 unsigned", proc.stdout)


class TestTheWorkflowUsesThatFallback(unittest.TestCase):
    """A disposition only counts where it lands: in the workflow file."""

    WORKFLOW = ROOT / ".github" / "workflows" / "dco.yml"

    def setUp(self):
        # A source distribution ships no .github/workflows, so there is no file
        # here to guard. Skipping is not the same as passing: the guard ran in
        # the tree that has the file, which is where it is meant to run.
        if not self.WORKFLOW.is_file():
            self.skipTest("no .github/workflows in this tree (sdist), nothing to guard")

    def test_zero_base_branch_names_one_commit(self):
        text = self.WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('--commit "$HEAD_SHA"', text)
        self.assertIn("judging the commit that landed", text)

    def test_zero_base_branch_does_not_walk_the_history(self):
        text = self.WORKFLOW.read_text(encoding="utf-8")
        run_block = text.split("BASE_SHA:", 1)[1]
        # The command, not the word: the comment is allowed to name --all to say
        # why it is not used.
        self.assertNotIn("check_dco.py --all", run_block)
        # The reason, not just the fix: --all measured 1066 unsigned here.
        self.assertIn("1066 unsigned", run_block)


if __name__ == "__main__":
    unittest.main()