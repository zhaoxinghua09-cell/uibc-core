"""The formula has to hold on the files, not on the boolean somebody stored."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import standing_formula as formula  # noqa: E402


def _receipt(name: str, attestation: str = "self-declared") -> dict:
    return {"schema": "uibc-outsider-receipt/1", "case": "01-allow",
            "runner": {"name": name, "attestation": attestation, "run_at_utc": "2026-12-05T00:00:00Z"},
            "result": {"verdict": "valid"}, "agrees_with_expected": True}


class TestTheFormula(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.runs = self.tmp / "runs"
        self.runs.mkdir()
        (self.runs / "PROVIDER-EVENTS.json").write_text(json.dumps(
            {"pull_requests": {"9101": {"created_at": "2026-12-04T00:00:00Z",
                                        "updated_at": "2027-01-01T00:00:00Z",
                                        "merged_at": None}}}), encoding="utf-8")
        (self.runs / "ARRIVALS.json").write_text(json.dumps({"arrivals": {
            "inside.json": {"arrived_utc": "2026-12-05T01:00:00Z",
                            "run_at_utc": "2026-12-05T00:00:00Z", "commit": "t", "pr": 9101},
            "mail.json": {"arrived_utc": "2026-12-05T01:00:00Z",
                          "run_at_utc": "2026-12-05T00:00:00Z", "commit": "t"},
        }}), encoding="utf-8")
        (self.runs / "inside.json").write_text(json.dumps(_receipt("A")), encoding="utf-8")
        (self.runs / "mail.json").write_text(json.dumps(_receipt("B")), encoding="utf-8")
        (self.runs / "ours.json").write_text(json.dumps(
            _receipt("us", "same_operator_dry_run")), encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_formula_keeps_a_mail_receipt_uncounted(self) -> None:
        with mock.patch.object(formula, "RUNS", self.runs):
            rows = {r["file"]: r for r in formula.recompute()}
        self.assertTrue(rows["inside.json"]["counted"])
        self.assertFalse(rows["mail.json"]["counted"])
        self.assertFalse(rows["ours.json"]["accepted"])

    def test_a_hand_flipped_boolean_is_a_mismatch(self) -> None:
        claimed = {"accepted": [
            {"file": "inside.json", "counted_as_independent": True},
            {"file": "mail.json", "counted_as_independent": True},   # flipped
        ]}
        slot_path = self.tmp / "slot.json"
        slot_path.write_text(json.dumps(claimed), encoding="utf-8")
        with mock.patch.object(formula, "RUNS", self.runs), \
                mock.patch.object(formula, "SLOT", slot_path):
            doc = formula.build()
        self.assertEqual([m["file"] for m in doc["mismatches"]], ["mail.json"])
        self.assertEqual(doc["counted"], 1)
        self.assertEqual(doc["claimed_counted"], 2)

    def test_the_probe_catches_the_flip(self) -> None:
        doc = formula.build()
        self.assertTrue(doc["probe"]["caught"])
        self.assertEqual(doc["probe"]["recomputed"], False)

    def test_committed_reading_equals_a_fresh_build(self) -> None:
        fresh = json.dumps(formula.build(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        self.assertEqual((ROOT / "docs" / "standing-formula.json").read_text(encoding="utf-8"), fresh)

    def test_committed_page_equals_a_fresh_render(self) -> None:
        doc = formula.build()
        self.assertEqual((ROOT / "docs" / "STANDING-FORMULA.md").read_text(encoding="utf-8"),
                         formula.render_md(doc))

    def test_the_page_states_the_formula(self) -> None:
        page = (ROOT / "docs" / "STANDING-FORMULA.md").read_text(encoding="utf-8")
        self.assertIn("counted = accepted", page)
        self.assertIn("bracketed", page)


if __name__ == "__main__":
    unittest.main()
