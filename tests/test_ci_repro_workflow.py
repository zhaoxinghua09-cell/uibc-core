"""The workflow gate must itself be refusable: break the workflow on purpose, expect FAIL."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import ci_repro_workflow_check as w  # noqa: E402


class TestTheWorkflow(unittest.TestCase):
    def setUp(self) -> None:
        if not w.WORKFLOW.is_file():
            # An sdist carries the tests but not .github; that is not a failure.
            self.skipTest("the workflow is not shipped in this packaging")
        self.tmp = Path(tempfile.mkdtemp())
        self.path = self.tmp / "ci-fetch-repro.yml"
        shutil.copy(w.WORKFLOW, self.path)
        self.saved = w.WORKFLOW
        w.WORKFLOW = self.path

    def tearDown(self) -> None:
        w.WORKFLOW = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _edit(self, old: str, new: str) -> None:
        text = self.path.read_text(encoding="utf-8")
        self.assertIn(old, text, "the workflow changed shape; update this test")
        self.path.write_text(text.replace(old, new), encoding="utf-8")

    def check(self) -> list:
        return w.check()

    def says(self) -> str:
        """The complaints as a terminal would show them, not just their keys."""
        return " ".join(w.EXPLAIN.get(p, "") for p in w.check())

    def codes(self) -> list:
        return w.check()

    def test_the_verdict_is_the_same_without_a_yaml_parser(self) -> None:
        # CI may not have PyYAML; the answer must not depend on that.
        saved_load = w.load
        try:
            w.load = lambda: (w.WORKFLOW.read_text(encoding="utf-8"), None)
            self.assertEqual(w.check(), [])
        finally:
            w.load = saved_load

    def test_every_complaint_is_one_of_the_known_sentences(self) -> None:
        self._edit("          pwsh -NoProfile",
                   "          echo \"$GH_TOKEN\"\n          pwsh -NoProfile")
        for code in self.codes():
            self.assertIn(code, w.EXPLAIN, "an unexplained complaint code reached the caller")

    def test_the_output_names_no_secret(self) -> None:
        # Not just the value: the checker must not echo secret names either.
        self._edit("          TOKEN: ${{ secrets.UIBC_READ_TOKEN }}",
                   "          TOKEN: ${{ secrets.UIBC_READ_TOKEN }}\n          OTHER: ${{ secrets.SOMETHING_ELSE }}")
        self.assertNotIn("secrets.", self.says())

    def test_the_shipped_workflow_holds_up(self) -> None:
        w.WORKFLOW = self.saved
        try:
            self.assertEqual(w.check(), [])
        finally:
            w.WORKFLOW = self.path

    def test_a_fetch_without_the_gate_is_refused(self) -> None:
        self._edit("        if: steps.gate.outputs.configured == 'true'\n        env:\n          GH_TOKEN",
                   "        env:\n          GH_TOKEN")
        self.assertIn("without the gate", self.says())

    def test_a_job_that_can_write_back_is_refused(self) -> None:
        self._edit("    steps:\n",
                   "    steps:\n      - run: git push origin HEAD\n")
        self.assertIn("write back", self.says())

    def test_printing_the_token_is_refused(self) -> None:
        self._edit("          pwsh -NoProfile",
                   "          echo \"$GH_TOKEN\"\n          pwsh -NoProfile")

    def test_the_refusal_does_not_quote_the_leak(self) -> None:
        # A checker that answers "you leaked X" by printing X has not helped.
        self._edit("          pwsh -NoProfile",
                   "          echo \"$GH_TOKEN\"\n          pwsh -NoProfile")
        joined = self.says()
        self.assertNotIn("$GH_TOKEN", joined)
        self.assertNotIn("GH_TOKEN=", joined)
        self.assertIn("print the token", joined)

    def test_a_second_secret_is_refused(self) -> None:
        self._edit("          TOKEN: ${{ secrets.UIBC_READ_TOKEN }}",
                   "          TOKEN: ${{ secrets.UIBC_READ_TOKEN }}\n          OTHER: ${{ secrets.SOMETHING_ELSE }}")
        self.assertIn("other secret", self.says())

    def test_an_absent_secret_must_say_so(self) -> None:
        self._edit('            echo "### NOT CONFIGURED" >> "$GITHUB_STEP_SUMMARY"\n', "")
        self.assertIn("says nothing", self.says())


if __name__ == "__main__":
    unittest.main()
