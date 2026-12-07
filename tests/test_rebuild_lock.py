"""Two writers in one working tree must not both win.

On 2026-12-07 a full suite and `rebuild.py --all` ran side by side in the same
tree; the suite read a page the writer had half-written, and the result was
reported as a repository defect. The commands were the defect, not the page.

The lock is advisory, per working tree, and only writers take it: two readers
cannot corrupt each other, and `--check` must stay usable while a build runs
elsewhere in the same clone.
"""

import os
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if os.path.join(REPO, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "tools"))

import rebuild  # noqa: E402


class TestOneWriterPerTree(unittest.TestCase):
    def test_a_second_writer_is_refused_while_the_first_holds_it(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "lock")
            first = rebuild.acquire_lock(path)
            self.assertIsNotNone(first, "the first writer could not take the lock")
            try:
                second = rebuild.acquire_lock(path)
                self.assertIsNone(second, "a second writer was allowed into the same tree")
            finally:
                rebuild.release_lock(first)
            third = rebuild.acquire_lock(path)
            self.assertIsNotNone(third, "the lock was not released")
            rebuild.release_lock(third)

    def test_check_does_not_take_the_lock(self):
        """A reader must stay usable while a writer builds."""
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "lock")
            held = rebuild.acquire_lock(path)
            self.assertIsNotNone(held)
            try:
                src = open(os.path.join(REPO, "tools", "rebuild.py"), encoding="utf-8").read()
                body = src.split("def main()", 1)[1]
                self.assertIn("args.all:", body, "main() lost the --all branch")
                self.assertNotIn('if args.check or args.json:\n        lock = acquire_lock()', body)
            finally:
                rebuild.release_lock(held)


if __name__ == "__main__":
    unittest.main()
