"""The page version gate, and whether it can fail.

COMPATIBILITY.md carried `0.4.33` next to `0.5.8` for two versions: every
machine-readable source agreed with itself and green CI said nothing about the
number a reader is most likely to cite. `tools/version_gate.py` now reads that
row. These cases are the part that matters -- a checker nobody has seen fail is
indistinguishable from a checker that cannot.
"""

import os
import pathlib
import sys
import tempfile
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (_REPO, os.path.join(_REPO, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import version_gate as vg  # noqa: E402

_ROW = "| 1 | uibc-core (Python, stdlib only) | `x/uibc-core` | `{v}` + Unreleased |\n"


class TestDocVersionGate(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="docver-"))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _page(self, version):
        (self.tmp / "COMPATIBILITY.md").write_text(
            "# Compatibility\n\n| # | Implementation |\n|---|---|\n" + _ROW.format(v=version),
            encoding="utf-8",
        )

    def test_a_page_that_agrees_with_pyproject_passes(self):
        self._page("0.5.8")
        self.assertEqual(vg.doc_version_problems("0.5.8", self.tmp), [])

    def test_a_page_that_names_an_older_version_fails(self):
        self._page("0.4.33")
        bad = vg.doc_version_problems("0.5.8", self.tmp)
        self.assertEqual(len(bad), 1)
        self.assertIn("0.4.33", bad[0])

    def test_a_reformatted_table_is_a_failure_not_a_skip(self):
        """The dangerous day is the one where the row stops matching the pattern."""
        (self.tmp / "COMPATIBILITY.md").write_text(
            "# Compatibility\n\n| Implementation | Version |\n|---|---|\n| uibc-core | 0.5.8 |\n",
            encoding="utf-8",
        )
        bad = vg.doc_version_problems("0.5.8", self.tmp)
        self.assertEqual(len(bad), 1, bad)
        self.assertIn("no version claim", bad[0])

    def test_a_missing_page_is_a_failure_too(self):
        bad = vg.doc_version_problems("0.5.8", self.tmp)
        self.assertEqual(len(bad), 1, bad)
        self.assertIn("missing", bad[0])

    def test_the_real_repository_page_is_in_agreement(self):
        pv, src = vg.pyproject_version()
        if src.startswith("attr:"):
            self.skipTest("the version is not a literal in pyproject")
        self.assertEqual(vg.doc_version_problems(pv), [])
