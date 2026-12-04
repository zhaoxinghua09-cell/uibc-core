"""A publish plan that cannot see its own gaps is a press release."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import publish_plan as pp  # noqa: E402


def dist_with(*names: str) -> Path:
    d = Path(tempfile.mkdtemp())
    for n in names:
        (d / n).write_bytes(b"x")
    return d


class TestPublishPlan(unittest.TestCase):
    def test_ready_when_both_files_match_the_version(self) -> None:
        p = pp.plan(dist_with("uibc_core-0.5.9-py3-none-any.whl", "uibc_core-0.5.9.tar.gz"), "v0.5.9", "0.5.9")
        self.assertTrue(p["ready"])
        self.assertEqual(p["blockers"], [])

    def test_missing_wheel_blocks(self) -> None:
        p = pp.plan(dist_with("uibc_core-0.5.9.tar.gz"), "v0.5.9", "0.5.9")
        self.assertFalse(p["ready"])
        self.assertIn("no wheel in the dist directory", p["blockers"])

    def test_version_disagreement_blocks(self) -> None:
        p = pp.plan(dist_with("uibc_core-0.5.8-py3-none-any.whl", "uibc_core-0.5.8.tar.gz"), "v0.5.8", "0.5.9")
        self.assertFalse(p["ready"])
        self.assertTrue(any("does not carry version" in b for b in p["blockers"]))

    def test_tag_must_match_the_version(self) -> None:
        p = pp.plan(dist_with("uibc_core-0.5.9-py3-none-any.whl", "uibc_core-0.5.9.tar.gz"), "v0.6.0", "0.5.9")
        self.assertIn("tag v0.6.0 is not v0.5.9", p["blockers"])

    def test_the_page_says_a_person_decides(self) -> None:
        page = pp.render(pp.plan(dist_with("uibc_core-0.5.9-py3-none-any.whl", "uibc_core-0.5.9.tar.gz"), "v0.5.9", "0.5.9"))
        self.assertIn("irreversible and public", page)
        self.assertIn("Would miss", page)

    def test_the_step_after_publishing_re_checks_the_page(self) -> None:
        p = pp.plan(dist_with("uibc_core-0.5.9-py3-none-any.whl", "uibc_core-0.5.9.tar.gz"), "v0.5.9", "0.5.9")
        self.assertTrue(any("--check" in s and "must say installable" in s for s in p["steps"]))


if __name__ == "__main__":
    unittest.main()
