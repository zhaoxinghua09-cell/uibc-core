"""One command is only useful if a red step makes it red."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import trust_check as trust  # noqa: E402


class TestTheChain(unittest.TestCase):
    def test_the_steps_run_in_dependency_order(self) -> None:
        names = [name for name, _ in trust.STEPS]
        self.assertEqual(names, ["bundle", "arrivals", "third_clock", "slot", "loop",
                                 "formula", "channels", "standing"])

    def test_one_red_step_makes_the_verdict_red(self) -> None:
        rows = [{"step": name, "ok": True, "line": "ok", "why_not": ""} for name, _ in trust.STEPS]
        rows[3]["ok"] = False
        with mock.patch.object(trust, "run_step", side_effect=lambda n, s: rows[[x[0] for x in trust.STEPS].index(n)]):
            doc = trust.run_all()
        self.assertFalse(doc["pass"])
        self.assertEqual(doc["failed"], ["slot"])
        self.assertIn("slot", doc["verdict"])

    def test_a_green_run_says_all_steps_agree(self) -> None:
        rows = [{"step": name, "ok": True, "line": "ok", "why_not": ""} for name, _ in trust.STEPS]
        with mock.patch.object(trust, "run_step", side_effect=lambda n, s: rows[[x[0] for x in trust.STEPS].index(n)]):
            doc = trust.run_all()
        self.assertTrue(doc["pass"])
        self.assertEqual(doc["verdict"], "all steps agree")

    def test_the_reading_stores_no_timing(self) -> None:
        reading = (ROOT / "docs" / "trust-check.json").read_text(encoding="utf-8")
        for forbidden in ("seconds", "elapsed", "duration", "2026-"):
            self.assertNotIn(forbidden, reading)

    def test_the_page_shows_every_step_and_one_verdict(self) -> None:
        page = (ROOT / "docs" / "TRUST-CHECK.md").read_text(encoding="utf-8")
        for name, _ in trust.STEPS:
            self.assertIn("| %s |" % name, page)
        self.assertIn("Verdict:", page)
        self.assertIn("python tools/trust_check.py --all", page)

    def test_a_step_that_exits_three_is_blocked_not_red(self) -> None:
        """A missing library is "cannot judge here", not "the files disagree"."""
        rows = [{"step": name, "ok": True, "blocked": False, "line": "ok", "why_not": ""}
                for name, _ in trust.STEPS]
        rows[0]["ok"] = False
        rows[0]["blocked"] = True
        with mock.patch.object(trust, "run_step",
                               side_effect=lambda n, s: rows[[x[0] for x in trust.STEPS].index(n)]):
            doc = trust.run_all()
        self.assertFalse(doc["pass"])
        self.assertEqual(doc["failed"], [])
        self.assertEqual(doc["blocked"], ["bundle"])
        self.assertIn("blocked", doc["verdict"])
        self.assertIn("blocked", trust.render_md(doc))

    def test_the_reading_lists_the_steps_that_ran(self) -> None:
        doc = json.loads((ROOT / "docs" / "trust-check.json").read_text(encoding="utf-8"))
        self.assertEqual([r["step"] for r in doc["steps"]], [n for n, _ in trust.STEPS])
        self.assertTrue(doc["pass"])


if __name__ == "__main__":
    unittest.main()
