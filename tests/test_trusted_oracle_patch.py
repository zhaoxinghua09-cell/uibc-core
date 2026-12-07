"""The base-side fix is a patch, not a promise.

`trusted-verify` is red on this branch and the reason is structural: the oracle is
the base tree, the base carries 0.5.8, and three cases declare they need 0.5.9, so
the base verifier judges them by a rule they say does not apply. The fix belongs to
the base, in its own pull request - the branch that benefits from a verdict must not
also write the ruler.

The proposal lived in prose, which meant "we have a plan" was unfalsifiable. It is
now a patch file with one property this test can check: it still applies to the
workflow it names. If someone edits `trusted-verify.yml`, the proposal stops
applying and this goes red - which is the moment to rewrite the proposal instead of
pretending it is ready.
"""

import os
import shutil
import subprocess
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PATCH = os.path.join(REPO, "docs", "proposals", "trusted-oracle-min-verifier.patch")
TARGET = ".github/workflows/trusted-verify.yml"


def _git(*args):
    return subprocess.run(["git"] + list(args), cwd=REPO, capture_output=True, text=True)


@unittest.skipUnless(shutil.which("git") and os.path.isdir(os.path.join(REPO, ".git")),
                     "patch application needs git and a work tree (absent in the sdist)")
class TestTheProposalApplies(unittest.TestCase):
    def test_the_patch_is_present_and_names_only_the_oracle_workflow(self):
        self.assertTrue(os.path.exists(PATCH), "the proposal patch is gone")
        text = open(PATCH, encoding="utf-8").read()
        files = [l.split(" b/")[-1].strip() for l in text.splitlines() if l.startswith("diff --git ")]
        self.assertEqual(files, [TARGET], files)

    def test_it_still_applies_to_the_workflow_it_names(self):
        out = _git("apply", "--check", PATCH)
        self.assertEqual(out.returncode, 0, "the proposal no longer applies:\n" + out.stderr)

    def test_it_is_a_proposal_and_has_not_been_applied_here(self):
        """Applying it on this branch would be grading ourselves with our own ruler."""
        out = _git("diff", "--quiet", "--", TARGET)
        self.assertEqual(out.returncode, 0, "trusted-verify.yml differs from HEAD: the proposal was applied")

    def test_the_patch_carries_the_three_things_the_proposal_promises(self):
        text = open(PATCH, encoding="utf-8").read()
        self.assertIn("min_verifier_version", text)
        self.assertIn("CANNOT JUDGE", text)
        self.assertIn("sys.exit(3)", text)


    def test_the_patch_explains_its_own_failure(self):
        """A red job that nobody can read is a red job that gets ignored.

        The annotation step lives in the patch, not in the workflow: editing the door
        that grades this branch is exactly the move this branch refuses. So the test
        guards the patch's ability to explain itself, and nothing else.
        """
        body = open(PATCH, encoding="utf-8").read()
        self.assertIn("how to read a CANNOT JUDGE", body)
        self.assertIn("if: failure()", body)
        self.assertIn("CANNOT JUDGE    the case declares a newer verifier than the base carries", body)



if __name__ == "__main__":
    unittest.main()