"""The peer's refusal-reason-priority corpus, judged through our reader.

Gated by ``UIBC_REFUSAL_REASON_CORPUS``, which points at a local copy of
``corpora/vectors-refusal-reason-priority`` (``MANIFEST.json`` plus ``cases/*/record.json``).
Without it these tests skip: the corpus belongs to its publisher, and the bytes are checked
by digest rather than vendored here.

The corpus is unusual in one way that matters: its records were filed by the author of the
Internet-Draft whose vocabulary it tests, and each member names the sentence it rests on.
So a disagreement here would not be a difference of taste between two homespun vocabularies;
it would be our reading of a published sentence against its author's.
"""

from __future__ import annotations

import os

import pytest

from uibc_core import refusal_reason as rr

CORPUS = os.environ.get("UIBC_REFUSAL_REASON_CORPUS")
needs = pytest.mark.skipif(not CORPUS, reason="UIBC_REFUSAL_REASON_CORPUS is not set")

#: What each member owes, on decision and reason. Checked against ``expected`` in the
#: manifest as well, so this list cannot silently drift with the corpus either: a member
#: whose reading changed would fail here for a reason the manifest does not explain.
_EXPECTED = {
    "conformant-mismatch-over-expiry": ("conformant", "response_follows_source"),
    "nonconformant-expiry-over-mismatch": ("nonconformant", "later_value_emitted"),
    "conformant-expiry-over-revocation": ("conformant", "response_follows_source"),
    "nonconformant-revocation-over-expiry": ("nonconformant", "later_value_emitted"),
    "conformant-mismatch-over-revocation": ("conformant", "response_follows_source"),
    "conformant-mismatch-first-of-three": ("conformant", "response_follows_source"),
    "nonconformant-revocation-of-three": ("nonconformant", "later_value_emitted"),
    "conformant-not-determined-unreachable": ("conformant", "response_follows_source"),
    "conformant-operation-not-permitted-alone": ("conformant", "response_follows_source"),
    "nonconformant-refusal-without-condition": ("nonconformant", "refusal_without_condition"),
    "conformant-revocation-over-operation-not-permitted": ("conformant",
                                                           "response_follows_source"),
    "nonconformant-operation-not-permitted-over-revocation": ("nonconformant",
                                                              "later_value_emitted"),
    "conformant-expiry-over-not-determined": ("conformant", "response_follows_source"),
    "nonconformant-not-determined-over-expiry": ("nonconformant", "later_value_emitted"),
    "conformant-observation-fresh": ("conformant", "response_follows_source"),
    "conformant-observation-absent-null": ("conformant", "response_follows_source"),
    "nonconformant-diagnostic-backfills-observation": ("nonconformant",
                                                       "observation_backfilled"),
    "nonconformant-permit-over-diagnostic-read": ("nonconformant", "condition_ignored"),
    "conformant-stale-diagnostic-keeps-null": ("conformant", "response_follows_source"),
    "nonconformant-diagnostic-renews-expiry": ("nonconformant",
                                               "evidence_renewed_by_diagnostic_read"),
    "conformant-null-is-the-only-permit": ("conformant", "response_follows_source"),
    "nonconformant-granted-value": ("nonconformant", "reason_outside_closed_set"),
    "nonconformant-reason-member-absent": ("nonconformant", "reason_member_absent"),
    "nonconformant-sixth-value": ("nonconformant", "reason_outside_closed_set"),
    "conformant-inclusive-permit-at-instant": ("conformant", "response_follows_source"),
    "conformant-exclusive-expired-at-instant": ("conformant", "response_follows_source"),
    "open-inclusive-declared-expired-at-instant": ("ambiguous", "declaration_contradicts_use"),
    "open-exclusive-declared-permit-at-instant": ("ambiguous", "declaration_contradicts_use"),
    "open-boundary-undeclared": ("ambiguous", "boundary_undeclared"),
    "nonconformant-undeclared-answer-outside-both-readings": (
        "nonconformant", "answer_outside_both_boundary_readings"),
    "conformant-frame-accepted-reliance-refused": ("conformant", "response_follows_source"),
    "nonconformant-contract-id-missing": ("nonconformant", "contract_id_missing"),
    "nonconformant-contract-id-unknown": ("nonconformant", "contract_id_unknown"),
}

#: The fact behind each reason, pinned. These are our lines, not the corpus's; pinning them
#: is how a later change to the finding vocabulary gets caught instead of shipped.
_FINDINGS = {
    "conformant-mismatch-over-expiry":
        "response_follows_source:first=evidence_binding_mismatch",
    "nonconformant-expiry-over-mismatch":
        "later_value_emitted:emitted=evidence_expired:owed=evidence_binding_mismatch",
    "conformant-expiry-over-revocation": "response_follows_source:first=evidence_expired",
    "nonconformant-revocation-over-expiry":
        "later_value_emitted:emitted=authority_revoked:owed=evidence_expired",
    "conformant-mismatch-over-revocation":
        "response_follows_source:first=evidence_binding_mismatch",
    "conformant-mismatch-first-of-three":
        "response_follows_source:first=evidence_binding_mismatch",
    "nonconformant-revocation-of-three":
        "later_value_emitted:emitted=authority_revoked:owed=evidence_binding_mismatch",
    "conformant-not-determined-unreachable":
        "response_follows_source:first=authority_not_determined",
    "conformant-operation-not-permitted-alone":
        "response_follows_source:first=operation_not_permitted",
    "nonconformant-refusal-without-condition":
        "refusal_without_condition:emitted=operation_not_permitted",
    "conformant-revocation-over-operation-not-permitted":
        "response_follows_source:first=authority_revoked",
    "nonconformant-operation-not-permitted-over-revocation":
        "later_value_emitted:emitted=operation_not_permitted:owed=authority_revoked",
    "conformant-expiry-over-not-determined": "response_follows_source:first=evidence_expired",
    "nonconformant-not-determined-over-expiry":
        "later_value_emitted:emitted=authority_not_determined:owed=evidence_expired",
    "conformant-observation-fresh": "response_follows_source:first=permit",
    "conformant-observation-absent-null": "response_follows_source:first=permit",
    "nonconformant-diagnostic-backfills-observation": "observation_backfilled:asOf=1150",
    "nonconformant-permit-over-diagnostic-read":
        "condition_ignored:owed=authority_not_determined",
    "conformant-stale-diagnostic-keeps-null":
        "response_follows_source:first=authority_not_determined",
    "nonconformant-diagnostic-renews-expiry":
        "evidence_renewed_by_diagnostic_read:expires=1150:fact=900",
    "conformant-null-is-the-only-permit": "response_follows_source:first=permit",
    "nonconformant-granted-value": "reason_outside_closed_set:granted",
    "nonconformant-reason-member-absent": "reason_member_absent",
    "nonconformant-sixth-value": "reason_outside_closed_set:authority_suspended",
    "conformant-inclusive-permit-at-instant": "response_follows_source:first=permit",
    "conformant-exclusive-expired-at-instant": "response_follows_source:first=permit",
    "open-inclusive-declared-expired-at-instant":
        "declaration_contradicts_use:declared=inclusive:emitted=evidence_expired",
    "open-exclusive-declared-permit-at-instant":
        "declaration_contradicts_use:declared=exclusive:emitted=permit",
    "open-boundary-undeclared": "boundary_undeclared:atInstant=true",
    "nonconformant-undeclared-answer-outside-both-readings":
        "answer_outside_both_boundary_readings:authority_revoked",
    "conformant-frame-accepted-reliance-refused": "response_follows_source:first=permit",
    "nonconformant-contract-id-missing": "contract_id_missing",
    "nonconformant-contract-id-unknown":
        "contract_id_unknown:https://probityai.github.io/agent-evidence-vectors/contract/v0/"
        "refusal-reason-pr",
}


@needs
def test_every_member_matches_the_answer_key_on_decision_and_reason():
    summary = rr.judge_suite(CORPUS)
    assert summary["suite"] == rr.SUITE
    assert summary["members"] == 33
    assert summary["conforming"] == 33
    for row in summary["records"]:
        assert (row["got"]["decision"], row["got"]["reason"]) == _EXPECTED[row["id"]], row["id"]


@needs
def test_our_own_list_of_answers_is_the_manifest_s():
    summary = rr.judge_suite(CORPUS)
    for row in summary["records"]:
        expected = row["expected"]
        assert (expected["decision"], expected["reason"]) == _EXPECTED[row["id"]], row["id"]


@needs
def test_every_record_digest_and_the_corpus_digest_hold():
    summary = rr.judge_suite(CORPUS)
    assert summary["corpus_digest_matches"] is True
    for row in summary["records"]:
        assert row["digest_matches"] is True, row["id"]
        assert row["retained_matches"] is True, row["id"]


@needs
def test_every_finding_names_the_fact_behind_the_reason():
    summary = rr.judge_suite(CORPUS)
    for row in summary["records"]:
        assert row["finding"] == _FINDINGS[row["id"]], row["id"]


@needs
def test_the_corpus_is_three_ways_split_and_the_open_members_are_open():
    summary = rr.judge_suite(CORPUS)
    kinds = {row["got"]["decision"] for row in summary["records"]}
    assert kinds == {"conformant", "nonconformant", "ambiguous"}
    counts = {}
    for row in summary["records"]:
        counts[row["got"]["decision"]] = counts.get(row["got"]["decision"], 0) + 1
    assert counts == {"conformant": 15, "nonconformant": 15, "ambiguous": 3}
