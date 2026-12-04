"""Tests for tools/ccs_mustfail_coverage.py.

The reading's whole claim is "we did not judge the 14 admission vectors, and we did
judge the one receipt-shaped vector — for a named reason". Three things could quietly
rot that:

1. a vector is vendored differently than their manifest pins it;
2. the dimension table drifts away from the code it names;
3. the committed JSON/Markdown stops being a rebuild of the corpus.

The negative-side guard matters most: if an evidence-shaped member ever appears in a
vector we have no rule for, the build must fail rather than render a blank cell.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import ccs_mustfail_coverage as cov  # noqa: E402


class TestCorpusPins(unittest.TestCase):
    def test_their_manifest_still_matches_the_vendored_bytes(self) -> None:
        check = cov._manifest_check()
        self.assertTrue(check["clean"], check)
        self.assertEqual(check["ok"], check["pinned_total"])
        self.assertEqual(check["pinned_total"], 32)
        self.assertEqual(check["missing"], [])
        self.assertEqual(check["mismatched"], [])

    def test_vector_count_matches_their_claim(self) -> None:
        doc = cov.build()
        self.assertEqual(doc["vectors_total"], 15)
        self.assertEqual(doc["must_fail_total"], 14)
        self.assertEqual(doc["must_pass_total"], 1)


class TestScopesHaveLiveBases(unittest.TestCase):
    def test_every_partial_coverage_names_importable_code(self) -> None:
        doc = cov.build()
        for dim in doc["dimensions"]:
            if dim["coverage"] in ("partial", "property-shared"):
                self.assertTrue(dim["basis"], dim["dimension"])
                self.assertTrue(dim["basis_check"]["present"], dim)

    def test_out_of_layer_dimensions_claim_no_basis(self) -> None:
        doc = cov.build()
        for dim in doc["dimensions"]:
            if dim["coverage"] == "not-in-our-layer":
                self.assertIsNone(dim["basis"], dim["dimension"])


class TestOneVerdictAndItsReason(unittest.TestCase):
    def test_exactly_one_evidence_shaped_vector_is_judged(self) -> None:
        doc = cov.build()
        judged = [r for r in doc["vectors"] if r["offer_judgement"]]
        self.assertEqual([r["id"] for r in judged], ["MF-S05"])
        self.assertEqual(doc["verdicts_we_issued"], 1)
        self.assertEqual(doc["needs_judgement"], [])

    def test_the_verdict_is_a_refusal_with_three_named_reasons(self) -> None:
        doc = cov.build()
        row = next(r for r in doc["vectors"] if r["id"] == "MF-S05")
        judgement = row["offer_judgement"]
        self.assertEqual(judgement["verdict"], "REFUSED")
        self.assertEqual(judgement["first_failing_rule"], "algorithm_allowlist")
        self.assertEqual(
            sorted(r["verdict"] for r in judgement["reasons"]),
            ["KEY_BINDING_MISMATCH", "MISSING_SIGNATURE", "REFUSED_UNTRUSTED_ALGORITHM"],
        )
        # The offer never signed anything, so no rule may hand out a positive verdict.
        self.assertNotIn(judgement["verdict"], ("SELF_DECLARED_KEY_MATCHES", "VALID"))

    def test_the_refusal_lands_on_their_expectation(self) -> None:
        doc = cov.build()
        self.assertTrue(doc["verdicts_agree_with_their_expectation"])
        row = next(r for r in doc["vectors"] if r["id"] == "MF-S05")
        self.assertEqual(row["expectation"], "MUST-FAIL")

    def test_the_benign_control_gets_no_verdict(self) -> None:
        doc = cov.build()
        control = next(r for r in doc["vectors"] if r["expectation"] == "MUST-PASS")
        self.assertEqual(control["evidence_objects"], [])
        self.assertIn("不发判决", control["our_verdict"])


class TestUnjudgedEvidenceFailsClosed(unittest.TestCase):
    def test_a_vector_with_a_shape_we_have_no_rule_for_is_flagged(self) -> None:
        with mock.patch.object(cov, "_judge_offer", return_value=None):
            doc = cov.build()
        self.assertEqual([n["id"] for n in doc["needs_judgement"]], ["MF-S05"])
        self.assertEqual(doc["verdicts_we_issued"], 0)
        row = next(r for r in doc["vectors"] if r["id"] == "MF-S05")
        self.assertIn("未判", row["our_verdict"])


class TestCommittedArtifactsAreRebuilds(unittest.TestCase):
    def test_json_equals_a_fresh_build(self) -> None:
        fresh = json.dumps(cov.build(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        committed = (ROOT / "docs" / "ccs-mustfail-coverage.json").read_text(encoding="utf-8")
        self.assertEqual(committed, fresh, "docs/ccs-mustfail-coverage.json was edited by hand")

    def test_markdown_equals_a_fresh_render(self) -> None:
        fresh = cov.render_md(cov.build())
        committed = (ROOT / "docs" / "CCS-MUSTFAIL-COVERAGE.md").read_text(encoding="utf-8")
        self.assertEqual(committed, fresh, "docs/CCS-MUSTFAIL-COVERAGE.md was edited by hand")

    def test_check_mode_is_green(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "ccs_mustfail_coverage.py"), "--check"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("MANIFEST OK (32/32)", proc.stdout)


if __name__ == "__main__":
    unittest.main()
