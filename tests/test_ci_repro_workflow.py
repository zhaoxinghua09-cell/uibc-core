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

    def test_the_shipped_workflow_holds_up(self) -> None:
        w.WORKFLOW = self.saved
        try:
            self.assertEqual(w.check(), [])
        finally:
            w.WORKFLOW = self.path

    def test_a_fetch_without_the_gate_is_refused(self) -> None:
        self._edit("        if: steps.gate.outputs.configured == 'true'\n        env:\n          GH_TOKEN",
                   "        env:\n          GH_TOKEN")
        self.assertTrue(any("without the gate" in p for p in self.check()))

    def test_a_job_that_can_write_back_is_refused(self) -> None:
        self._edit("    steps:\n",
                   "    steps:\n      - run: git push origin HEAD\n")
        self.assertTrue(any("write back" in p for p in self.check()))

    def test_printing_the_token_is_refused(self) -> None:
        self._edit("          pwsh -NoProfile",
                   "          echo \"$GH_TOKEN\"\n          pwsh -NoProfile")

    def test_the_refusal_does_not_quote_the_leak(self) -> None:
        # A checker that answers "you leaked X" by printing X has not helped.
        self._edit("          pwsh -NoProfile",
                   "          echo \"$GH_TOKEN\"\n          pwsh -NoProfile")
        joined = " ".join(self.check())
        self.assertNotIn("$GH_TOKEN", joined)
        self.assertNotIn("GH_TOKEN=", joined)
        self.assertTrue(any("print the token" in p for p in self.check()))

    def test_a_second_secret_is_refused(self) -> None:
        self._edit("          TOKEN: ${{ secrets.UIBC_READ_TOKEN }}",
                   "          TOKEN: ${{ secrets.UIBC_READ_TOKEN }}\n          OTHER: ${{ secrets.SOMETHING_ELSE }}")
        self.assertTrue(any("other secret" in p for p in self.check()))

    def test_an_absent_secret_must_say_so(self) -> None:
        self._edit('            echo "### NOT CONFIGURED" >> "$GITHUB_STEP_SUMMARY"\n', "")
        problems = self.check()
        self.assertTrue(problems, "removing the NOT CONFIGURED line should be caught")


if __name__ == "__main__":
    unittest.main()
