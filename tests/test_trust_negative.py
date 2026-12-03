"""A planted failure has to be caught, and only it."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import trust_negative as n  # noqa: E402


def row(version: str, failed: list[str], ran: bool = True) -> dict:
    return {"version": version, "ran": ran,
            "caught": bool(failed) if ran else None, "failed": failed,
            "expected": "channels",
            "caught_the_planted_step": "channels" in failed,
            "only_the_planted_step": failed == ["channels"]}


class TestThePlantedFailure(unittest.TestCase):
    def build_with(self, rows: dict) -> dict:
        mapping = {v: row(v, f) for v, f in rows.items()}

        def fake_find(version, override):
            return "/usr/bin/python3." + version if version in mapping else None

        with mock.patch.object(n, "find_python", side_effect=fake_find), \
                mock.patch.object(n, "control_run", return_value=[]), \
                mock.patch.object(n, "run_one", side_effect=lambda exe: {
                    "caught": mapping[exe.split("python3.")[-1]]["caught"],
                    "failed": mapping[exe.split("python3.")[-1]]["failed"],
                    "pass_after_break": False}):
            return n.build({})

    def test_a_caught_failure_is_a_pass(self) -> None:
        doc = self.build_with({"3.12": ["channels"]})
        self.assertTrue(doc["all_caught"])
        self.assertEqual(doc["verdict"], "caught on 1 of 4 versions here")

    def test_a_missed_failure_is_red(self) -> None:
        doc = self.build_with({"3.12": []})
        self.assertFalse(doc["all_caught"])
        self.assertIn("3.12", doc["verdict"])

    def test_collateral_reds_do_not_count_as_a_clean_catch(self) -> None:
        doc = self.build_with({"3.12": ["channels", "standing"]})
        self.assertFalse(doc["all_caught"])
        page = n.render_md(doc)
        self.assertIn("| no |", page)

    def test_collateral_reds_are_named_in_the_verdict(self) -> None:
        doc = self.build_with({"3.12": ["bundle", "channels"]})
        self.assertFalse(doc["all_caught"])
        self.assertIn("other steps also red on 3.12", doc["verdict"])

    def test_the_ci_interpreter_is_found_by_its_own_version(self) -> None:
        # setup-python puts `python` on PATH, not `python3.<x>`; run 47114958311
        # printed "not caught on " with an empty list because of exactly that.
        here = "%d.%d" % (sys.version_info[0], sys.version_info[1])
        with mock.patch.object(n.shutil, "which", return_value=None):
            self.assertEqual(n.find_python(here, {}), sys.executable)

    def test_a_missing_interpreter_is_not_run(self) -> None:
        doc = self.build_with({"3.12": ["channels"]})
        e = next(x for x in doc["environments"] if x["version"] == "3.13")
        self.assertFalse(e["ran"])
        self.assertIn("not installed", n.render_md(doc))

    def test_the_plant_is_a_number_not_a_deleted_file(self) -> None:
        self.assertIn("mail-channel.json", n.PLANT["what"])
        self.assertEqual(n.PLANT["must_be_caught_by"], "channels")

    def test_the_reading_says_what_it_does_not_show(self) -> None:
        doc = json.loads((ROOT / "docs" / "trust-negative.json").read_text(encoding="utf-8"))
        self.assertIn("broken *claim*", doc["limit"])
        self.assertNotIn("seconds", json.dumps(doc))

    def test_a_host_that_is_already_red_is_not_counted_as_a_version(self) -> None:
        # macOS: 3.11 and 3.12 sat on PATH but the unbroken chain was red there for
        # missing libraries, which read as "caught but other steps also red" - a hole.
        with mock.patch.object(n, "control_run", return_value=["channels", "trusted"]), \
                mock.patch.object(n, "run_one", return_value={"caught": True,
                                                              "failed": ["channels"]}):
            doc = n.build({"3.13": sys.executable})
        row = [r for r in doc["environments"] if r["version"] == "3.13"][0]
        self.assertFalse(row["ran"])
        self.assertEqual(row["control_failed"], ["channels", "trusted"])
        self.assertIn("already red before the plant", row["why_not"])
        self.assertEqual(doc["ran_count"], 0)
        self.assertFalse(doc["all_caught"])


if __name__ == "__main__":
    unittest.main()
