"""Tests for tools/ccs_v140_mutation.py.

The dangerous direction here is the opposite of the crossrun one: a check that is
too strict looks like diligence. So the tests pin the two things that a stricter
rule would break without any loud failure:

- every signature-neutral mutation is still admitted (0 false positives), and the
  tool itself refuses to score a family whose JCS bytes moved;
- a body edit is rejected for the reason it was rejected, including the case
  where the shipped signing input was rewritten too - there the signature alone
  has to hold the line, because the JCS comparison now agrees.

Plus the false positive this round actually found: `sequence: 0.0` was rejected
as `float not in int` on a receipt whose signature still verified.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import ccs_v140_mutation as mut  # noqa: E402
import ccs_v140_receipts_crossrun as v140  # noqa: E402
from uibc_core.canonical import canonicalize  # noqa: E402


class TestNeutralMutations(unittest.TestCase):
    def test_every_neutral_mutation_is_admitted(self) -> None:
        doc = mut.build()
        neutral = doc["signature_neutral"]
        self.assertEqual(neutral["receipts_applied"], 48)
        self.assertEqual(neutral["false_positives"], 0)
        for fam in neutral["families"]:
            self.assertEqual(fam["fell_out"], [], fam["family"])
            self.assertEqual(fam["not_jcs_neutral_so_not_scored"], [], fam["family"])


class TestNumberSpelling(unittest.TestCase):
    def test_int_and_float_spellings_are_one_number_class(self) -> None:
        schema = v140._learn_schema()
        receipt = json.loads(
            (v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        self.assertEqual(v140._check_structure(receipt, schema), [])
        as_float = dict(receipt)
        as_float["sequence"] = float(receipt["sequence"])
        self.assertEqual(canonicalize(as_float), canonicalize(receipt))
        self.assertEqual(v140._check_structure(as_float, schema), [])

    def test_a_string_number_is_still_rejected(self) -> None:
        schema = v140._learn_schema()
        receipt = json.loads(
            (v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        receipt["sequence"] = str(receipt["sequence"])
        self.assertTrue(v140._check_structure(receipt, schema))

    def test_a_bool_is_still_rejected(self) -> None:
        schema = v140._learn_schema()
        receipt = json.loads(
            (v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        receipt["timestamp"] = True
        self.assertTrue(v140._check_structure(receipt, schema))


class TestAttribution(unittest.TestCase):
    def test_unknown_field_is_caught_by_the_field_set_not_by_the_signature(self) -> None:
        doc = mut.build()
        fam = {f["family"]: f for f in doc["attribution"]}["unknown_top_level_field"]
        self.assertEqual(fam["receipts_applied"], 8)
        self.assertEqual(fam["rejected_with_the_expected_reason"], 8)
        self.assertEqual(fam["admitted"], [])

    def test_a_body_edit_with_a_stale_signing_input_is_named_jcs_mismatch(self) -> None:
        doc = mut.build()
        fam = {f["family"]: f for f in doc["attribution"]}["latency_bumped_signing_input_stale"]
        self.assertEqual(fam["expected_verdict"], "JCS_MISMATCH")
        self.assertEqual(fam["rejected_with_a_different_reason"], [])
        self.assertEqual(fam["admitted"], [])

    def test_a_body_edit_with_the_signing_input_rewritten_is_caught_by_the_signature(self) -> None:
        doc = mut.build()
        fam = {f["family"]: f for f in doc["attribution"]}["latency_bumped_signing_input_rewritten"]
        self.assertEqual(fam["expected_verdict"], "SIGNATURE_INVALID")
        self.assertEqual(fam["rejected_with_the_expected_reason"], 5)
        self.assertEqual(fam["admitted"], [])
        self.assertEqual(len(fam["skipped_because_the_field_was_absent"]), 3)

    def test_the_readings_on_disk_match_a_fresh_run(self) -> None:
        doc = mut.build()
        self.assertEqual(json.loads(mut.JSON_OUT.read_text(encoding="utf-8")), doc)
        self.assertEqual(mut.MD_OUT.read_text(encoding="utf-8"), mut.render_md(doc))


if __name__ == "__main__":
    unittest.main()
