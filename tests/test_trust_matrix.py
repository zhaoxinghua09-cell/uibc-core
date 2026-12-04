"""A missing interpreter must never be printed as green."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import trust_matrix as m  # noqa: E402


GREEN = {"ok": True, "line": "all steps agree",
         "steps": [{"step": n, "ok": True} for n in m.STEP_NAMES]}


class TestTheMatrix(unittest.TestCase):
    def build_with(self, available: dict, result=GREEN) -> dict:
        def fake_find(version, override):
            return "/usr/bin/python3." + version if version in available else None

        def fake_run(exe):
            return result if isinstance(result, dict) else result

        with mock.patch.object(m, "find_python", side_effect=fake_find), \
                mock.patch.object(m, "run_one", side_effect=lambda exe: fake_run(exe)):
            return m.build({})

    def test_a_missing_interpreter_is_not_run_and_not_green(self) -> None:
        doc = self.build_with({"3.12"})
        e313 = next(x for x in doc["environments"] if x["version"] == "3.13")
        self.assertFalse(e313["ran"])
        self.assertNotIn("ok", e313)
        self.assertEqual(doc["ran_count"], 1)
        self.assertTrue(doc["all_green"])
        page = m.render_md(doc)
        self.assertIn("not run", page)

    def test_one_red_version_makes_the_grid_red(self) -> None:
        red = {"ok": False, "line": "red: standing",
               "steps": [{"step": n, "ok": n != "standing"} for n in m.STEP_NAMES]}
        with mock.patch.object(m, "find_python",
                               side_effect=lambda v, o: "/x" if v in ("3.10", "3.12") else None), \
                mock.patch.object(m, "run_one", side_effect=lambda exe: red):
            doc = m.build({})
        self.assertFalse(doc["all_green"])
        self.assertIn("standing", m.render_md(doc))

    def test_nothing_installed_is_not_a_pass(self) -> None:
        doc = self.build_with({})
        self.assertEqual(doc["ran_count"], 0)
        self.assertFalse(doc["all_green"])
        self.assertNotIn("green on", doc["verdict"])

    def test_a_blocked_interpreter_is_not_counted_as_green_or_red(self) -> None:
        blocked = {"ok": False, "blocked": True, "line": "blocked: bundle (could not judge here)",
                   "steps": [{"step": n, "ok": False} for n in m.STEP_NAMES]}
        with mock.patch.object(m, "find_python",
                               side_effect=lambda v, o: "/x" if v in ("3.10", "3.13") else None), \
                mock.patch.object(m, "run_one", side_effect=lambda exe: blocked):
            doc = m.build({})
        self.assertFalse(doc["all_green"])
        self.assertEqual(doc["blocked_on"], ["3.10", "3.13"])
        self.assertNotIn("green on 4 of 4", doc["verdict"])
        page = m.render_md(doc)
        self.assertIn("blocked", page)

    def test_the_page_names_every_version_and_the_ci_limit(self) -> None:
        page = m.render_md(self.build_with({"3.10", "3.11", "3.12", "3.13"}))
        for v in m.VERSIONS:
            self.assertIn("Python %s" % v, page)
        self.assertIn("GitHub reports it green on 3.10, 3.11, 3.12, 3.13", page)
        self.assertIn("independent_party_runs stays 0", page)

    def test_the_reading_records_no_interpreter_path_or_timing(self) -> None:
        doc = json.loads((ROOT / "docs" / "trust-matrix.json").read_text(encoding="utf-8"))
        blob = json.dumps(doc)
        for forbidden in ("usr/bin", "/tmp", "seconds", "elapsed"):
            self.assertNotIn(forbidden, blob)
        ci = doc["ci_matrix"]
        self.assertTrue(ci["observed"])
        # The matrix must name the commit the reading was taken from, not a
        # constant typed here: follow docs/ci-observed.json, whichever dump it holds.
        reading = json.loads(
            (ROOT / "docs" / "ci-observed.json").read_text(encoding="utf-8")
        )
        self.assertEqual(ci["sha"], reading["sha"])
        self.assertEqual(
            ci["green_on"], sorted(reading["chain_green_on"], key=lambda v: int(v.split(".")[1]))
        )
        self.assertEqual(ci["green_on"], ["3.10", "3.11", "3.12", "3.13"])
        self.assertEqual(ci["red_on"], [])


if __name__ == "__main__":
    unittest.main()

    def test_a_blocked_grid_exits_three_and_a_red_one_exits_one(self) -> None:
        """3 is "could not judge", 1 is "they disagree"; a gate must not confuse them."""
        blocked = self.build_with({"3.10"}, result={"ok": False, "blocked": True, "line": "b",
                                                   "steps": []})
        self.assertEqual(m._rc(blocked), 3)
        red = self.build_with({"3.10"}, result={"ok": False, "blocked": False, "line": "r",
                                                "steps": [{"step": n, "ok": n != "standing"}
                                                          for n in m.STEP_NAMES]})
        self.assertEqual(m._rc(red), 1)
        ok = self.build_with({"3.10"})
        self.assertEqual(m._rc(ok), 0)

