"""Tests for tools/ccs_v140_receipts_crossrun.py.

This one is dangerous to get wrong in a specific direction: a bug that made our
checks stricter would look like "we agree more", and a bug that made them laxer
would look like "they cheat". So the tests pin the two numbers that can only be
right one way:

- the 6 cases they call `valid` must all pass our three checks;
- the 60 they call `invalid` must split into an explicit caught list and an
  explicit admitted list, with the admitted ones attributed to a named group.

Plus the two loader bugs this round actually had: a 64-byte binary signature file
being `.strip()`ped out of recognition, and a gap count that silently included
cases we agreed on.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import ccs_v140_receipts_crossrun as v140  # noqa: E402


class TestManifestAndShape(unittest.TestCase):
    def test_their_manifest_pins_every_vendored_file(self) -> None:
        check = v140._manifest_check()
        self.assertTrue(check["clean"], check)
        self.assertEqual(check["pinned_total"], 513)
        self.assertEqual(check["missing"], [])

    def test_case_split_matches_their_own_labels(self) -> None:
        doc = v140.build()
        self.assertEqual(doc["cases_total"], 66)
        self.assertEqual(doc["expected_valid"], 6)
        self.assertEqual(doc["expected_invalid"], 60)


class TestPositivesPassCleanly(unittest.TestCase):
    def test_all_six_valid_cases_verify(self) -> None:
        doc = v140.build()
        positives = [c for c in doc["cases"] if c["expected_verdict"] == "valid"]
        self.assertEqual(len(positives), 6)
        for case in positives:
            self.assertEqual(case["our_verdict"], "valid", case["case"])
            for link in case["links"]:
                self.assertEqual(link["verdict"], "SIGNED_AND_CANONICAL", case["case"])
                self.assertTrue(link["jcs_matches_shipped_signing_input"], case["case"])
                self.assertTrue(link["signature_valid"], case["case"])
                self.assertTrue(link["receipt_key_bound_to_case_key"], case["case"])
        self.assertEqual(doc["positives_verified"], "6/6")


class TestNegativesAreSplitNotAveraged(unittest.TestCase):
    def test_caught_and_admitted_are_both_named(self) -> None:
        doc = v140.build()
        caught = doc["negatives_caught_cases"]
        admitted = doc["negatives_would_be_admitted"]
        self.assertEqual(len(caught) + len(admitted), doc["negatives_total"])
        self.assertEqual(len(caught), doc["negatives_caught"])
        self.assertIn("04-tampered-negative", caught)
        self.assertIn("07-structure-negatives/07a-missing-signature", caught)
        self.assertIn("09-identity-negatives/09c-malformed-public-key", caught)

    def test_every_admitted_negative_is_attributed_to_a_group(self) -> None:
        doc = v140.build()
        for case in doc["cases"]:
            if case["our_verdict"] == "valid" and case["expected_verdict"] == "invalid":
                self.assertTrue(case["decisive_gap"], case["case"])

    def test_gap_counts_cover_only_disagreements(self) -> None:
        doc = v140.build()
        self.assertNotIn("（未命名）", doc["gap_counts"])
        self.assertTrue(set(doc["gap_counts"]) <= {"structure", "timestamp", "hash",
                                                   "cross-field", "chain", "nonce"})
        self.assertEqual(sum(doc["gap_counts"].values()), 0)
        for case in doc["negatives_would_be_admitted"]:
            self.assertTrue(case, "an admitted negative carries a named group")
            self.assertGreaterEqual(len(json.dumps(case)), 8)


class TestSignatureLoaderHandlesBinary(unittest.TestCase):
    def test_a_sixty_four_byte_binary_signature_is_not_stripped_away(self) -> None:
        case = v140.CORPUS / "01-allow"
        row = v140._judge_link(case, "receipt.json")
        self.assertEqual(row["signature_source"], "signature file holds 64 raw bytes")
        self.assertTrue(row["signature_valid"])

    def test_a_missing_signature_is_named_as_such(self) -> None:
        case = v140.CORPUS / "07-structure-negatives" / "07a-missing-signature"
        row = v140._judge_link(case, "receipt.json")
        self.assertIn(row["verdict"], ("MISSING_SIGNATURE", "SIGNATURE_INVALID"))


class TestStructureTableLearnedFromTheirPositives(unittest.TestCase):
    """The field table is theirs, learned from the receipts they call valid."""

    def setUp(self) -> None:
        self.schema = v140._learn_schema()

    def test_two_shapes_exist_and_are_thirty_and_fifteen_fields(self) -> None:
        self.assertEqual([len(shape) for shape in self.schema["shapes"]], [15, 30])

    def test_every_positive_receipt_satisfies_the_table(self) -> None:
        for case_dir in v140._leaves():
            expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
            if expected.get("verdict") != "valid":
                continue
            for name in sorted(p.name for p in case_dir.iterdir() if v140.RECEIPT_RE.match(p.name)):
                receipt = json.loads((case_dir / name).read_text(encoding="utf-8"))
                self.assertEqual(v140._check_structure(receipt, self.schema), [], case_dir.name)

    def test_an_extra_field_is_reported_as_unknown(self) -> None:
        receipt = json.loads((v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        receipt["extra_scope"] = "self"
        violations = v140._check_structure(receipt, self.schema)
        self.assertTrue(any("extra_scope" in v for v in violations), violations)

    def test_a_missing_field_is_reported_as_missing(self) -> None:
        receipt = json.loads((v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        del receipt["rule_summary"]
        violations = v140._check_structure(receipt, self.schema)
        self.assertTrue(any("rule_summary" in v for v in violations), violations)

    def test_a_string_where_a_number_belongs_is_rejected(self) -> None:
        receipt = json.loads((v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        receipt["sequence"] = "1"
        violations = v140._check_structure(receipt, self.schema)
        self.assertTrue(any(v.startswith("sequence:") for v in violations), violations)

    def test_a_boolean_is_not_a_number(self) -> None:
        receipt = json.loads((v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        receipt["latency_us"] = True
        violations = v140._check_structure(receipt, self.schema)
        self.assertTrue(any(v.startswith("latency_us:") for v in violations), violations)

    def test_a_negative_number_is_rejected(self) -> None:
        receipt = json.loads((v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        receipt["sequence"] = -1
        violations = v140._check_structure(receipt, self.schema)
        self.assertTrue(any("negative" in v for v in violations), violations)


class TestTheCatchIsDecomposed(unittest.TestCase):
    def test_caught_negative_counts_add_up(self) -> None:
        doc = v140.build()
        self.assertEqual(sum(doc["caught_by_link_verdict"].values()), doc["negatives_caught"])
        self.assertEqual(doc["caught_by_link_verdict"].get("STRUCTURE_INVALID"), 37)
        self.assertEqual(doc["caught_by_link_verdict"].get("CHAIN_BROKEN"), 5)
        self.assertEqual(doc["caught_by_link_verdict"].get("CROSS_FIELD_INCONSISTENT"), 3)
        self.assertEqual(doc["caught_by_link_verdict"].get("TEMPORAL_INCONSISTENT"), 5)

    def test_no_positive_is_caught(self) -> None:
        doc = v140.build()
        self.assertEqual(doc["positives_verified"], "6/6")
        for case in doc["cases"]:
            if case["expected_verdict"] == "valid":
                self.assertEqual(case["our_verdict"], "valid", case["case"])

    def test_caught_number_is_pinned(self) -> None:
        doc = v140.build()
        self.assertEqual(doc["negatives_caught"], 60)
        self.assertEqual(doc["agreement"], "66/66")

    def test_no_negative_is_left_admitted(self) -> None:
        doc = v140.build()
        self.assertEqual(len(doc["negatives_would_be_admitted"]), 0)
        for case in doc["negatives_would_be_admitted"]:
            self.assertTrue(case, "an admitted negative must be named")


class TestFiveDeclaredDigestsAreRebuiltNotGuessed(unittest.TestCase):
    """Every formula was reverse-engineered and checked byte-for-byte on positives."""

    POSITIVES = ("01-allow", "02-deny-pre-admission", "03-chain-of-3",
                 "06-l2-behavior/06a-behavior-not-observed")

    def test_every_declared_digest_on_every_case_with_side_files(self) -> None:
        for name in self.POSITIVES:
            case_dir = v140.CORPUS / name
            for receipt_name in sorted(p.name for p in case_dir.iterdir() if v140.RECEIPT_RE.match(p.name)):
                receipt = json.loads((case_dir / receipt_name).read_text(encoding="utf-8"))
                check = v140._check_hashes(case_dir, receipt)
                self.assertEqual(check["mismatched"], [], (name, receipt_name, check))

    def test_args_digest_is_jcs_of_tool_args(self) -> None:
        case_dir = v140.CORPUS / "01-allow"
        receipt = json.loads((case_dir / "receipt.json").read_text(encoding="utf-8"))
        args = json.loads((case_dir / "tool-args.json").read_text(encoding="utf-8"))
        self.assertEqual(v140._jcs_sha256(args), receipt["args_digest"])

    def test_request_hash_is_tool_plus_call_id_plus_args(self) -> None:
        case_dir = v140.CORPUS / "01-allow"
        receipt = json.loads((case_dir / "receipt.json").read_text(encoding="utf-8"))
        args = json.loads((case_dir / "tool-args.json").read_text(encoding="utf-8"))
        rebuilt = {"tool": receipt["tool"], "tool_call_id": receipt["tool_call_id"], "args": args}
        self.assertEqual(v140._jcs_sha256(rebuilt), receipt["request_hash"])

    def test_params_hash_is_tool_plus_sorted_param_keys(self) -> None:
        case_dir = v140.CORPUS / "01-allow"
        receipt = json.loads((case_dir / "receipt.json").read_text(encoding="utf-8"))
        args = json.loads((case_dir / "tool-args.json").read_text(encoding="utf-8"))
        self.assertEqual(v140._jcs_sha256({"tool": receipt["tool"], "param_keys": sorted(args)}),
                         receipt["params_hash"])

    def test_response_hash_is_jcs_of_response_body(self) -> None:
        case_dir = v140.CORPUS / "02-deny-pre-admission"
        receipt = json.loads((case_dir / "receipt.json").read_text(encoding="utf-8"))
        body = json.loads((case_dir / "response-body.json").read_text(encoding="utf-8"))
        self.assertEqual(v140._jcs_sha256(body), receipt["response_hash"])

    def test_config_hash_needs_a_ttl_the_receipt_does_not_carry(self) -> None:
        case_dir = v140.CORPUS / "11-integrity-negatives" / "11c-config-hash-mismatch"
        receipt = json.loads((case_dir / "receipt.json").read_text(encoding="utf-8"))
        check = v140._check_hashes(case_dir, receipt)
        self.assertIn("config_hash", check["checked"])
        self.assertEqual(v140.CONFIG_TTL_SECONDS, 86400)

    def test_a_tampered_request_hash_is_caught(self) -> None:
        case_dir = v140.CORPUS / "11-integrity-negatives" / "11a-request-hash-mismatch"
        row = v140._judge_link(case_dir, "receipt.json")
        self.assertEqual(row["verdict"], "DECLARED_HASH_DISAGREES")
        self.assertEqual(row["hash_check"]["mismatched"], ["request_hash"])


class TestDigestCoverageIsCountedNotClaimed(unittest.TestCase):
    def test_coverage_splits_every_link(self) -> None:
        doc = v140.build()
        links = sum(len(c["links"]) for c in doc["cases"])
        self.assertEqual(sum(doc["digest_coverage_by_links"].values()), links)
        self.assertEqual(doc["digest_coverage_by_links"]["5"], 32)
        self.assertEqual(doc["digest_coverage_by_links"]["1"], 30)
        self.assertEqual(doc["digest_coverage_by_links"]["0"], 11)

    def test_underivable_never_counts_as_a_pass(self) -> None:
        doc = v140.build()
        for case in doc["cases"]:
            for link in case["links"]:
                self.assertFalse(set(link["hash_check"]["checked"]) & set(link["hash_check"]["input_underivable"]))

    def test_caught_number_and_agreement_are_pinned(self) -> None:
        doc = v140.build()
        self.assertEqual(doc["negatives_caught"], 60)
        self.assertEqual(doc["agreement"], "66/66")
        # 09a moved from the hash family to the fingerprint family in round 113:
        # its fault is a false `public_key_fingerprint`, and config_hash only
        # disagrees because the fingerprint lives inside that envelope. The
        # verdict is unchanged; the count moves by one and the reason gets right.
        self.assertEqual(doc["caught_by_link_verdict"]["DECLARED_HASH_DISAGREES"], 4)
        self.assertEqual(doc["caught_by_link_verdict"]["RECEIPT_KEY_NOT_BOUND"], 2)
        self.assertEqual(doc["caught_by_link_verdict"]["DUPLICATE_NONCE"], 1)


class TestNumberedSideFilesFollowTheirReceipt(unittest.TestCase):
    def test_second_receipt_of_a_chain_reads_second_side_files(self) -> None:
        case_dir = v140.CORPUS / "03-chain-of-3"
        receipt = json.loads((case_dir / "receipt-2.json").read_text(encoding="utf-8"))
        check = v140._check_hashes(case_dir, receipt, "-2")
        self.assertEqual(check["mismatched"], [])
        self.assertEqual(sorted(check["checked"]), sorted(v140.DIGEST_INPUTS))

    def test_the_neighbouring_receipts_files_would_check_the_wrong_request(self) -> None:
        case_dir = v140.CORPUS / "03-chain-of-3"
        receipt = json.loads((case_dir / "receipt-2.json").read_text(encoding="utf-8"))
        check = v140._check_hashes(case_dir, receipt, "-1")
        self.assertEqual(sorted(check["mismatched"]), ["args_digest", "params_hash", "request_hash", "response_hash"],
                         "receipt-1's side files must not validate receipt-2")


class TestTemporalRelationsAreArithmeticNotClockReads(unittest.TestCase):
    def test_iso_and_epoch_parse_to_the_same_instant(self) -> None:
        self.assertEqual(v140._instant("1970-01-01T00:00:00Z"), 0.0)
        self.assertEqual(v140._instant("2025-06-15T12:00:00Z"), v140._instant(1749988800.0))
        self.assertEqual(v140._instant(1750003200.0), 1750003200.0)

    def test_month_thirteen_is_not_an_instant(self) -> None:
        self.assertIsNone(v140._instant("2025-13-01T00:00:00Z"))

    def test_the_thirty_second_and_a_microsecond_boundary_is_caught(self) -> None:
        row = v140._judge_link(v140.CORPUS / "08-temporal-negatives" / "08d-clock-skew-boundary", "receipt.json")
        self.assertEqual(row["verdict"], "TEMPORAL_INCONSISTENT")
        self.assertTrue(any("30.000001" in v for v in row["temporal_violations"]))

    def test_each_temporal_negative_is_caught_by_the_right_relation(self) -> None:
        expected = {
            "08a-expired": "expires_at is before issued_at",
            "08c-issued-after-timestamp": "issued_at is after timestamp",
            "08e-verified-after-expiry": "beyond max_clock_skew",
        }
        for name, needle in expected.items():
            row = v140._judge_link(v140.CORPUS / "08-temporal-negatives" / name, "receipt.json")
            self.assertEqual(row["verdict"], "TEMPORAL_INCONSISTENT", name)
            self.assertTrue(any(needle in v for v in row["temporal_violations"]), (name, row["temporal_violations"]))

    def test_no_instant_is_read_from_this_machines_clock(self) -> None:
        case_dir = v140.CORPUS / "08-temporal-negatives" / "08b-future-timestamp"
        receipt = json.loads((case_dir / "receipt.json").read_text(encoding="utf-8"))
        first = v140._check_temporal(receipt)
        self.assertEqual(first, v140._check_temporal(receipt))

    def test_an_iso_string_is_accepted_for_a_time_field(self) -> None:
        receipt = json.loads((v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        receipt["issued_at"] = "2025-06-15T12:00:00Z"
        self.assertEqual(v140._check_structure(receipt, v140._learn_schema()), [])

class TestThreeStringRulesTheyStateInOneSentence(unittest.TestCase):
    def test_es256_declared_over_an_ed25519_signature_is_refused(self) -> None:
        row = v140._judge_link(v140.CORPUS / "09-identity-negatives" / "09b-wrong-algorithm", "receipt.json")
        self.assertEqual(row["verdict"], "REFUSED_UNTRUSTED_ALGORITHM")
        self.assertTrue(row["signature_valid"], "the bytes are still a valid Ed25519 signature")

    def test_an_empty_nonce_is_malformed(self) -> None:
        row = v140._judge_link(v140.CORPUS / "12-nonce-negatives" / "12b-empty-nonce", "receipt.json")
        self.assertEqual(row["verdict"], "MALFORMED_NONCE")

    def test_one_nonce_twice_in_a_case_is_a_replay(self) -> None:
        doc = v140.build()
        case = next(c for c in doc["cases"] if c["case"] == "12-nonce-negatives/12a-nonce-replay")
        self.assertEqual(case["our_verdict"], "invalid")
        self.assertEqual(case["links"][0]["duplicate_nonce_of"], "receipt-1.json")

    def test_the_allowlist_is_one_word_and_is_named_as_a_limit(self) -> None:
        self.assertEqual(v140.ALGORITHM_ALLOWLIST, ("Ed25519",))
        receipt = json.loads((v140.CORPUS / "01-allow" / "receipt.json").read_text(encoding="utf-8"))
        receipt["signing_algorithm"] = "Ed448"
        self.assertEqual(v140._check_declared_rules(receipt)[1], "REFUSED_UNTRUSTED_ALGORITHM")

    def test_no_valid_case_carries_two_equal_nonces(self) -> None:
        doc = v140.build()
        for case in doc["cases"]:
            if case["expected_verdict"] == "valid":
                nonces = [link["nonce"] for link in case["links"]]
                self.assertEqual(len(nonces), len(set(nonces)), case["case"])

class TestChainRelationsComeFromTheirOwnChainFile(unittest.TestCase):
    def test_the_sequence_gap_is_what_fires_on_10a(self) -> None:
        doc = v140.build()
        case = next(c for c in doc["cases"] if c["case"].endswith("10a-sequence-gap"))
        self.assertIn("sequence gap: 0 then 2", case["chain_check"]["violations"])

    def test_their_prev_digest_agrees_with_the_receipt_before_it(self) -> None:
        doc = v140.build()
        case = next(c for c in doc["cases"] if c["case"].endswith("10b-prev-hash-mismatch"))
        agrees = case["chain_check"]["prev_digests_agree"]
        self.assertTrue(agrees and agrees[0]["match"], "10b's prev digest anchors to receipt-1")

    def test_the_unanchored_case_is_caught_by_its_digest(self) -> None:
        doc = v140.build()
        case = next(c for c in doc["cases"] if c["case"].endswith("10e-prev-hash-unanchored"))
        self.assertTrue(any("prev digest" in v for v in case["chain_check"]["violations"]))

    def test_an_empty_chain_has_no_predecessor(self) -> None:
        doc = v140.build()
        case = next(c for c in doc["cases"] if c["case"].endswith("10d-empty-chain"))
        self.assertTrue(any("no predecessor" in v for v in case["chain_check"]["violations"]))

    def test_the_trace_id_difference_is_recorded_even_when_sequence_fires_first(self) -> None:
        doc = v140.build()
        case = next(c for c in doc["cases"] if c["case"].endswith("10c-trace-id-mismatch"))
        self.assertIn("trace_id differ: conformance-v1.4.0-trace, different-trace-id",
                      case["chain_check"]["violations"])

    def test_no_positive_ships_a_chain_file(self) -> None:
        doc = v140.build()
        self.assertEqual(doc["chain_cases"], 6)
        self.assertFalse(doc["chain_rule_validated_by_a_positive"])


class TestCrossFieldRulesAreNamedWithTheirEvidence(unittest.TestCase):
    def test_a_deny_without_a_block_envelope_is_rejected(self) -> None:
        row = v140._judge_link(v140.CORPUS / "05-cross-field-semantic" / "05d-verdict-response-inconsistency", "receipt.json")
        self.assertEqual(row["verdict"], "CROSS_FIELD_INCONSISTENT")

    def test_the_positive_deny_case_does_carry_one(self) -> None:
        row = v140._judge_link(v140.CORPUS / "02-deny-pre-admission", "receipt.json")
        self.assertEqual(row["cross_field_violations"], [])

    def test_linked_l1_digest_matches_its_receipt_on_all_three_positives(self) -> None:
        for name in ("06a-behavior-not-observed", "06b-behavior-observed-allowed", "06c-behavior-observed-rejected"):
            row = v140._judge_link(v140.CORPUS / "06-l2-behavior" / name, "receipt.json")
            self.assertEqual(row["cross_field_violations"], [], name)

    def test_a_wrong_l1_digest_is_rejected(self) -> None:
        row = v140._judge_link(v140.CORPUS / "06-l2-behavior" / "06d-behavior-wrong-l1-digest", "receipt.json")
        self.assertEqual(row["verdict"], "CROSS_FIELD_INCONSISTENT")

    def test_the_sandbox_rule_is_recorded_as_having_no_positive(self) -> None:
        doc = v140.build()
        self.assertIn("sandbox-flag-vs-environment", doc["cross_field_rules_without_a_positive"])
        self.assertEqual(len(doc["cross_field_rules_with_a_positive"]), 2)

    def test_reason_families_are_measured_only_where_they_named_one(self) -> None:
        doc = v140.build()
        self.assertEqual(doc["reason_family_compared"], 5)
        self.assertEqual(doc["reason_family_agrees"], 5)
        self.assertEqual(doc["reason_family_differs"], [])


class TestCommittedArtifactsAreRebuilds(unittest.TestCase):
    def test_json_and_markdown_equal_a_fresh_build(self) -> None:
        doc = v140.build()
        fresh_json = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        self.assertEqual((ROOT / "docs" / "ccs-v140-receipts-crossrun.json").read_text(encoding="utf-8"), fresh_json)
        self.assertEqual((ROOT / "docs" / "CCS-V140-RECEIPTS.md").read_text(encoding="utf-8"), v140.render_md(doc))

    def test_check_mode_is_green(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "ccs_v140_receipts_crossrun.py"), "--check"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("MANIFEST OK (513/513)", proc.stdout)


if __name__ == "__main__":
    unittest.main()
