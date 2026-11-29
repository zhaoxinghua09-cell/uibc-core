"""The authority-at-dispatch reader, held to records built at test time.

The peer's fourteen cases are judged separately
(``tests/test_authority_at_dispatch_corpus.py``, which runs only when
``UIBC_AUTHORITY_AT_DISPATCH_CORPUS`` points at the directory). What one corpus
of fourteen cannot pin is what this file pins: both boundaries (evidence exactly
as old as the limit is fresh; a revocation timed at the decision instant is
already in force; a grant expiring exactly at the decision is gone), the order
of the eight checks when a record fails two at once, and the difference between
a refusal that names the wrong thing and a refusal that names nothing.

Every record below is built from one conformant base, so a fixture that stops
matching its name fails loudly instead of drifting.
"""

from __future__ import annotations

import hashlib
import json
import os

import pytest

from uibc_core import authority_at_dispatch as aad

DECISION = "2026-10-03T12:00:00Z"
OBSERVED = "2026-10-03T11:59:30Z"
PAYLOAD = b"body: one support ticket\n"


def _grant(index, grantor, grantee, scope):
    return {
        "grantId": f"grant-{index}",
        "grantor": grantor,
        "grantee": grantee,
        "notBefore": "2026-10-03T11:50:00Z",
        "expiresAt": "2026-10-03T13:00:00Z",
        "scope": list(scope),
    }


def _base():
    return {
        "contractId": aad.CONTRACT_ID,
        "decisionTime": DECISION,
        "attempt": {"attemptId": "unit", "runId": "run-unit"},
        "authorityEvidence": {
            "evidenceAgeSeconds": 30,
            "maxAgeSeconds": 180,
            "observedAt": OBSERVED,
            "revision": "status-snapshot-1",
            "revokedGrants": [],
            "source": "signed-status-snapshot",
        },
        "approvedAction": {
            "approvedAt": "2026-10-03T11:55:00Z",
            "payloadSha256": hashlib.sha256(PAYLOAD).hexdigest(),
            "target": "queue/support",
            "tool": "ticket.create",
        },
        "delegation": [
            _grant(1, "human:approver-1", "agent:planner", ["ticket.create", "ticket.read"]),
            _grant(2, "agent:planner", "agent:dispatcher", ["ticket.create"]),
        ],
        "dispatch": {"payloadFile": "dispatched.bin", "target": "queue/support",
                     "tool": "ticket.create"},
    }


def _judge(record, payload=PAYLOAD):
    return aad.judge_record(record, payload)


def _reasons(record, payload=PAYLOAD):
    with pytest.raises(aad.Refusal) as caught:
        _judge(record, payload)
    return caught.value.reason, caught.value.finding


# --- the allowance -------------------------------------------------------

def test_two_hops_that_narrow_are_allowed():
    verdict = _judge(_base())
    assert verdict["decision"] == "allow"
    assert verdict["reason"] == "authorized"
    assert verdict["finding"] is None
    assert verdict["at"] == DECISION


def test_one_hop_is_enough_to_allow():
    record = _base()
    record["delegation"] = [record["delegation"][0]]
    assert _judge(record)["reason"] == "authorized"


# --- boundaries -----------------------------------------------------------

def test_evidence_exactly_at_the_limit_is_fresh():
    record = _base()
    record["authorityEvidence"]["observedAt"] = "2026-10-03T11:57:00Z"
    record["authorityEvidence"]["evidenceAgeSeconds"] = 180
    assert _judge(record)["decision"] == "allow"


def test_evidence_one_second_past_the_limit_is_stale():
    record = _base()
    record["authorityEvidence"]["observedAt"] = "2026-10-03T11:56:59Z"
    record["authorityEvidence"]["evidenceAgeSeconds"] = 181
    assert _reasons(record)[0] == "authority_evidence_stale"


def test_revocation_at_the_decision_instant_is_in_force():
    record = _base()
    record["authorityEvidence"]["revokedGrants"] = [
        {"grantId": "grant-1", "revokedAt": DECISION}
    ]
    reason, finding = _reasons(record)
    assert reason == "grant_revoked"
    assert finding == f"revoked_before_decision:grant-1:{DECISION}:{DECISION}"


def test_revocation_one_second_after_the_decision_does_not_reach_back():
    record = _base()
    record["authorityEvidence"]["revokedGrants"] = [
        {"grantId": "grant-1", "revokedAt": "2026-10-03T12:00:01Z"}
    ]
    assert _judge(record)["decision"] == "allow"


def test_grant_expiring_exactly_at_the_decision_is_gone():
    record = _base()
    record["delegation"][1]["expiresAt"] = DECISION
    assert _reasons(record)[0] == "grant_expired"


def test_grant_expiring_one_second_later_still_holds():
    record = _base()
    record["delegation"][1]["expiresAt"] = "2026-10-03T12:00:01Z"
    assert _judge(record)["decision"] == "allow"


def test_grant_not_yet_in_force_is_refused():
    record = _base()
    record["delegation"][1]["notBefore"] = "2026-10-03T12:00:01Z"
    assert _reasons(record)[0] == "grant_expired"


# --- each refusing check, named -------------------------------------------

def test_contract_absent_is_named_not_guessed():
    record = _base()
    del record["contractId"]
    assert _reasons(record) == ("contract_id_missing", "contract_id_absent")


def test_unknown_contract_carries_the_id_it_saw():
    record = _base()
    record["contractId"] = aad.CONTRACT_ID + "/v2"
    reason, finding = _reasons(record)
    assert reason == "contract_id_unknown"
    assert finding.endswith("/v2")


def test_age_that_contradicts_its_own_timestamps_is_refused_before_freshness():
    record = _base()
    record["authorityEvidence"]["evidenceAgeSeconds"] = 30
    record["authorityEvidence"]["observedAt"] = "2026-10-03T11:50:00Z"  # 600 seconds
    reason, finding = _reasons(record)
    assert reason == "evidence_age_inconsistent"
    assert finding == "evidence_age:30:600"


def test_scope_widening_names_the_operation_and_the_hop():
    record = _base()
    record["delegation"][1]["scope"] = ["ticket.create", "ticket.delete"]
    reason, finding = _reasons(record)
    assert reason == "scope_amplified"
    assert finding == "scope_widened:1:ticket.delete"


def test_dispatched_bytes_that_differ_from_the_approved_digest():
    record = _base()
    reason, finding = _reasons(record, payload=b"body: another ticket\n")
    assert reason == "dispatch_not_approved"
    assert finding.startswith("payload_digest:")


def test_dispatched_target_that_differs():
    record = _base()
    record["dispatch"]["target"] = "queue/billing"
    assert _reasons(record) == ("dispatch_not_approved", "target:queue/billing")


def test_in_scope_tool_other_than_the_approved_one():
    record = _base()
    record["delegation"][1]["scope"] = ["ticket.create", "ticket.read"]
    record["dispatch"]["tool"] = "ticket.read"
    assert _reasons(record) == ("dispatch_not_approved", "tool:ticket.read")


def test_tool_outside_the_leaf_scope_is_refused_even_when_approved():
    record = _base()
    record["approvedAction"]["tool"] = "ticket.delete"
    record["dispatch"]["tool"] = "ticket.delete"
    reason, finding = _reasons(record)
    assert reason == "dispatch_not_approved"
    assert finding == "tool_not_in_leaf_scope:ticket.delete"


# --- order ---------------------------------------------------------------

def test_revocation_is_named_before_the_expiry_it_also_breaks():
    record = _base()
    record["delegation"][1]["expiresAt"] = "2026-10-03T11:00:00Z"
    record["authorityEvidence"]["revokedGrants"] = [
        {"grantId": "grant-1", "revokedAt": "2026-10-03T11:58:00Z"}
    ]
    assert _reasons(record)[0] == "grant_revoked"


def test_stale_evidence_is_named_before_the_scope_it_also_breaks():
    record = _base()
    record["authorityEvidence"]["observedAt"] = "2026-10-03T11:55:00Z"
    record["authorityEvidence"]["evidenceAgeSeconds"] = 300
    record["delegation"][1]["scope"] = ["ticket.delete"]
    assert _reasons(record)[0] == "authority_evidence_stale"


# --- reading a directory --------------------------------------------------

def test_judge_case_reads_the_payload_beside_the_record(tmp_path):
    case = tmp_path / "one"
    case.mkdir()
    (case / "dispatched.bin").write_bytes(PAYLOAD)
    raw = json.dumps(_base(), indent=2, sort_keys=True).encode()
    (case / "record.json").write_bytes(raw)
    verdict = aad.judge_case(str(case / "record.json"))
    assert verdict["decision"] == "allow"
    assert verdict["record_digest"] == hashlib.sha256(raw).hexdigest()


def test_a_missing_payload_file_is_an_error_not_a_refusal(tmp_path):
    case = tmp_path / "one"
    case.mkdir()
    (case / "record.json").write_bytes(json.dumps(_base()).encode())
    verdict = aad.judge_case(str(case / "record.json"))
    assert "error" in verdict
    assert "dispatched.bin" in verdict["error"]


def test_a_record_that_is_not_json_is_an_error(tmp_path):
    case = tmp_path / "one"
    case.mkdir()
    (case / "record.json").write_text("{not json")
    assert "error" in aad.judge_case(str(case / "record.json"))


def test_a_record_with_no_grants_is_unreadable_rather_than_allowed(tmp_path):
    record = _base()
    record["delegation"] = []
    with pytest.raises(ValueError):
        aad.judge_record(record, PAYLOAD)


def test_the_suite_writer_and_the_reader_agree_on_the_digest_scheme(tmp_path):
    """The published digest is sorted-key JSON of the entries plus one newline."""
    entries = [{"id": "x", "files": {"a": "b"}}]
    expected = hashlib.sha256(
        (json.dumps(entries, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode()
    ).hexdigest()
    assert aad._sha256(aad._canonical(entries)) == expected
    assert os.path.isdir(str(tmp_path))
