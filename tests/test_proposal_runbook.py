"""A proposal without a runbook is an intention.

`docs/proposals/` holds a patch that must not be applied on this branch. The risk of a
directory like that is that it rots into a graveyard: a file nobody can turn into a
pull request, kept because deleting it would look like abandoning the idea.

So the runbook is checked like the patch is: it has to name the patch, say where the
branch is cut from, name what the reviewer must be given, and say what happens when it
is refused. A refusal path is the part that gets dropped first, and it is the part that
keeps the proposal from being quietly rewritten into the PR that benefits from it.
"""

import os
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RUNBOOK = os.path.join(REPO, "docs", "proposals", "README.md")
COST = os.path.join(REPO, "docs", "ANCHOR-REPLACEMENT-COST.md")


class TestTheProposalHasARunbook(unittest.TestCase):
    def setUp(self):
        if not os.path.exists(RUNBOOK):
            self.skipTest("docs/proposals is not in this tree (sdist)")
        with open(RUNBOOK, encoding="utf-8") as fh:
            self.text = fh.read()

    def test_it_names_the_patch_and_the_branch_it_is_cut_from(self):
        self.assertIn("trusted-oracle-min-verifier.patch", self.text)
        self.assertIn("Cut from `main`", self.text)

    def test_it_says_what_the_reviewer_must_be_given(self):
        for phrase in ("before/after", "CANNOT JUDGE", "must never exit 0"):
            self.assertIn(phrase, self.text, "the runbook no longer requires %r" % phrase)

    def test_it_has_a_refusal_path(self):
        self.assertIn("If it is rejected", self.text)
        self.assertIn("Withdraw the patch", self.text)

    def test_it_states_that_nothing_here_is_applied_or_reviewed(self):
        self.assertIn("not applied", self.text)
        self.assertIn("reviewed by anyone", self.text)


class TestTheAnchorCostPageHasNoRecommendation(unittest.TestCase):
    """The page exists to price a merge, not to argue for one."""

    def setUp(self):
        if not os.path.exists(COST):
            self.skipTest("the cost page is not in this tree (sdist)")
        with open(COST, encoding="utf-8") as fh:
            self.text = fh.read()

    def test_it_carries_the_block_height_and_the_window(self):
        self.assertIn("979087", self.text)
        self.assertIn("pending_calendar", self.text)

    def test_it_states_a_cost_and_refuses_to_rank_the_options(self):
        self.assertIn("not a recommendation", self.text)
        self.assertIn("not ranked on this page", self.text)

    def test_it_names_the_four_costs(self):
        for phrase in ("binary conflict", "re-anchor window", "re-taken", "authoritative"):
            self.assertIn(phrase, self.text, "the cost page no longer names %r" % phrase)


if __name__ == "__main__":
    unittest.main()
