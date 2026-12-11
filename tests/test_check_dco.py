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
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace")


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
            cwd=str(self.tmp), capture_output=True, text=True, encoding="utf-8", errors="replace",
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
            cwd=str(self.tmp), capture_output=True, text=True, encoding="utf-8", errors="replace",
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
            cwd=str(self.tmp), capture_output=True, text=True, encoding="utf-8", errors="replace",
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

    def test_only_the_push_branch_allows_platform_commits(self):
        """The exemption must not be reachable from a pull request.

        The push branch judges the object main actually received, which may be
        the squash commit GitHub wrote. The pull_request branch does not pass
        the flag, so a proposal cannot earn it by setting a committer field.
        """
        import re
        text = self.WORKFLOW.read_text(encoding="utf-8")
        run_lines = [ln.strip() for ln in text.splitlines()
                     if ln.strip().startswith("python") and "check_dco.py" in ln]
        self.assertTrue(run_lines, text)
        for line in run_lines:
            # every judge invocation in this workflow is a push-path invocation,
            # and none of them is the audit-only --all
            self.assertIn("--allow-platform", line, line)
            self.assertIsNone(re.search(r"--all(?![-\w])", line), line)

    def test_zero_base_branch_names_one_commit(self):
        text = self.WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('--commit "$HEAD_SHA"', text)
        self.assertIn("judging the commit that landed", text)

    def test_zero_base_branch_does_not_walk_the_history(self):
        text = self.WORKFLOW.read_text(encoding="utf-8")
        run_block = text.split("BASE_SHA:", 1)[1]
        # The command, not the word: the comment is allowed to name --all to say
        # why it is not used, and --allow-platform must not match as a prefix.
        import re
        self.assertIsNone(re.search(r"check_dco\.py\s+--all\b", run_block))
        # The reason, not just the fix: --all measured 1066 unsigned here.
        self.assertIn("1066 unsigned", run_block)


class TestPlatformCommits(unittest.TestCase):
    """A squash commit GitHub writes is not a person's statement.

    Measured on 2026-12-11: the merge commit for #864 had committer
    `GitHub <noreply@github.com>` and no trailer, and the push gate judged main
    red on the very check that had just been made required. The exemption is a
    caller-supplied flag so that a pull request -- which never passes it -- still
    refuses an unsigned proposal whose author merely set a committer field.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="uibc-dco-platform-"))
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

    def commit_by_github(self, message: str, sign: bool) -> str:
        args = ["commit", "-q", "--allow-empty", "-m", message]
        if sign:
            # The trailer names the author; the committer stays GitHub, which
            # is what a merge produces when the merger's identity is recorded
            # in the message rather than in the committer field.
            args += ["-m", "Signed-off-by: Test Author <author@example.org>"]
        env = {"GIT_COMMITTER_NAME": "GitHub", "GIT_COMMITTER_EMAIL": "noreply@github.com"}
        import os
        full = dict(os.environ, **env)
        out = subprocess.run(["git", *args], cwd=str(self.tmp), capture_output=True,
                             text=True, encoding="utf-8", errors="replace", env=full)
        self.assertEqual(out.returncode, 0, out.stderr)
        return git(self.tmp, "rev-parse", "HEAD").stdout.strip()

    def run_tool(self, *flags: str):
        return subprocess.run(
            [sys.executable, str(TOOL), *flags],
            cwd=str(self.tmp), capture_output=True, text=True, encoding="utf-8", errors="replace",
        )

    def test_the_commit_github_wrote_passes_when_the_caller_says_so(self):
        base = self.commit("first signed", sign=True)
        sha = self.commit_by_github("squashed on merge", sign=False)
        proc = self.run_tool("--allow-platform", f"{base}..{sha}")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("1 platform-exempt", proc.stdout)
        self.assertIn("committed by GitHub on merge, not by a person", proc.stdout)

    def test_the_same_commit_is_refused_without_the_flag(self):
        """A pull request is judged as a range and cannot borrow the exemption."""
        base = self.commit("first signed", sign=True)
        sha = self.commit_by_github("squashed on merge", sign=False)
        proc = self.run_tool(f"{base}..{sha}")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("UNSIGNED", proc.stdout)
        self.assertIn("0 platform-exempt", proc.stdout)

    def test_the_flag_does_not_excuse_a_person(self):
        """The exemption is about who wrote the object, not about asking nicely."""
        base = self.commit("first signed", sign=True)
        sha = self.commit("a person, unsigned", sign=False)
        proc = self.run_tool("--allow-platform", f"{base}..{sha}")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("0 platform-exempt", proc.stdout)

    def test_a_signed_platform_commit_counts_as_signed(self):
        """Signing it beats excusing it: the trailer is checked first."""
        base = self.commit("first signed", sign=True)
        sha = self.commit_by_github("squashed with a trailer", sign=True)
        proc = self.run_tool("--allow-platform", f"{base}..{sha}")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("1 signed", proc.stdout)
        self.assertIn("0 platform-exempt", proc.stdout)

if __name__ == "__main__":
    unittest.main()
