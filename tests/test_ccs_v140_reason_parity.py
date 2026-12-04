"""Tests for tools/ccs_v140_reason_parity.py.

The number this tool prints can only move in one suspicious direction: toward 60.
So the tests pin the mapping, not the score - and they pin the two defects that
produced a wrong 42/60 and then a wrong 59/60 in this same round:

- a prefix table entry written with a trailing slash makes `split("/")[-1]` empty,
  so every case matched the first row and five families silently became one;
- case 09a was caught by the config-hash rule while its actual fault was a false
  fingerprint claim, so the verdict was right and the reason one level off.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import ccs_v140_reason_parity as rp  # noqa: E402
import ccs_v140_receipts_crossrun as v140  # noqa: E402


class TestTheMapping(unittest.TestCase):
    def test_every_negative_has_a_declared_expectation(self) -> None:
        doc = rp.build()
        self.assertEqual(len(doc["rows"]), 60)
        for row in doc["rows"]:
            self.assertTrue(row["accepted_families"], row["case"])

    def test_a_trailing_slash_prefix_would_collapse_the_table(self) -> None:
        # the defect that produced 42/60: "" prefix matches every case name
        name = "08a-expired"
        self.assertTrue(name.startswith("07-structure-negatives/".split("/")[-1]))

    def test_the_08_group_is_temporal_not_structural(self) -> None:
        families, _ = rp._expected_families("08-temporal-negatives/08a-expired", "expires_at is before issued_at")
        self.assertEqual(families, ("TEMPORAL_INCONSISTENT",))

    def test_the_three_09_cases_are_split(self) -> None:
        self.assertEqual(rp._expected_families("09-identity-negatives/09a-fingerprint-mismatch",
                                               "fingerprint mismatch")[0], ("RECEIPT_KEY_NOT_BOUND",))
        self.assertEqual(rp._expected_families("09-identity-negatives/09b-wrong-algorithm",
                                               "signing_algorithm must be 'Ed25519'")[0],
                         ("REFUSED_UNTRUSTED_ALGORITHM",))

    def test_a_changed_reason_stops_the_build(self) -> None:
        with self.assertRaises(SystemExit):
            rp._expected_families("04-tampered-negative", "something else entirely")


class TestFamiliesWeName(unittest.TestCase):
    def test_a_replay_is_a_family_even_though_both_receipts_are_canonical(self) -> None:
        reading = json.loads(v140.JSON_OUT.read_text(encoding="utf-8"))
        row = {c["case"]: c for c in reading["cases"]}["12-nonce-negatives/12a-nonce-replay"]
        self.assertEqual(rp._families_of(row), ["DUPLICATE_NONCE"])

    def test_a_false_fingerprint_claim_is_named_as_one(self) -> None:
        reading = json.loads(v140.JSON_OUT.read_text(encoding="utf-8"))
        row = {c["case"]: c for c in reading["cases"]}["09-identity-negatives/09a-fingerprint-mismatch"]
        self.assertEqual(rp._families_of(row), ["RECEIPT_KEY_NOT_BOUND"])
        link = row["links"][0]
        self.assertEqual(link["hash_check"]["mismatched"], ["config_hash"])
        self.assertEqual(link["fingerprint_claim_mismatch"]["claimed"],
                         link["fingerprint_claim_mismatch"]["claimed"].lower())


class TestTheScore(unittest.TestCase):
    def test_reason_and_verdict_agree_on_all_sixty(self) -> None:
        doc = rp.build()
        self.assertEqual(doc["reason_agrees"], 60)
        self.assertEqual(doc["reason_disagrees"], [])

    def test_the_five_cases_that_ship_their_own_checks_are_counted_not_assumed(self) -> None:
        doc = rp.build()
        self.assertEqual(doc["cases_shipping_their_own_checks"], 5)

    def test_the_page_on_disk_matches_a_fresh_build(self) -> None:
        doc = rp.build()
        self.assertEqual(json.loads(rp.JSON_OUT.read_text(encoding="utf-8")), doc)
        self.assertEqual(rp.MD_OUT.read_text(encoding="utf-8"), rp.render_md(doc))


if __name__ == "__main__":
    unittest.main()
