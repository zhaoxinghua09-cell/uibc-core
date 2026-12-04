"""A seal that survives a byte change is decoration."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import seal_own_artifact as s  # noqa: E402


class TestSealOwnArtifact(unittest.TestCase):
    def test_pass_then_fail_holds(self) -> None:
        self.assertTrue(s.expectations(0, "PASS", 1, "FAIL")["holds"])

    def test_tampered_but_still_passing_does_not_hold(self) -> None:
        v = s.expectations(0, "PASS", 0, "PASS")
        self.assertFalse(v["holds"])
        self.assertIn("decoration", v["reason"])

    def test_nonzero_exit_without_fail_report_does_not_hold(self) -> None:
        self.assertFalse(s.expectations(0, "PASS", 1, "PASS")["holds"])

    def test_clean_run_that_fails_does_not_hold(self) -> None:
        v = s.expectations(1, "FAIL", 1, "FAIL")
        self.assertFalse(v["holds"])
        self.assertIn("untouched", v["reason"])

    def test_page_names_the_limit(self) -> None:
        page = s.render({"holds": True, "reason": "ok", "artefact": "w.whl", "bytes": 1,
                         "clean": {"exit": 0, "result": "PASS"},
                         "tampered": {"exit": 1, "result": "FAIL"}, "failing_checks": []})
        self.assertIn("does not establish that a stranger can verify it", page)


if __name__ == "__main__":
    unittest.main()
