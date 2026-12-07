"""A rule written in a document gets skipped; the same rule printed at the failure does not.

The receipt counts paths from HEAD, so adding one tracked path leaves the next stamp
a pass short. That sentence existed in docs/REBUILD-ORDER.md and three rounds still
shipped a stale receipt. `rebuild.py` now appends it to the receipt failure line, and
this file pins the two cases and the one that must stay silent.
"""

import os
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if os.path.join(REPO, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "tools"))

import rebuild  # noqa: E402


class TestTheHintNamesTheNextStep(unittest.TestCase):
    def test_a_moved_path_says_one_extra_pass(self):
        hint = rebuild.receipt_hint("FAIL file count moved: receipt 3796, tree 3801")
        self.assertIn("one extra", hint)
        self.assertIn("HEAD", hint)

    def test_a_lagging_commit_says_commit_then_stamp(self):
        hint = rebuild.receipt_hint("commit: receipt describes 11fbb3ca (HEAD 185f2ab1, 1 commit(s) behind)")
        self.assertIn("commit the documents", hint)

    def test_a_fresh_receipt_gets_no_hint(self):
        self.assertEqual(rebuild.receipt_hint("OUTSIDER OK"), "")
        self.assertEqual(rebuild.receipt_hint(""), "")


if __name__ == "__main__":
    unittest.main()
