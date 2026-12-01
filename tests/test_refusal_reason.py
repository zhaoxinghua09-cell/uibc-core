"""Contracts for the refusal-reason reader: the draft's order, and the two open readings.

Most of these pin the order itself. The draft says the reason of a refusal is the *first*
value in the closed set whose condition applies, so a checker that accepts any applicable
value is wrong in a way a reader of a single record cannot see: every pair below shares its
facts and differs only in the code, and the second member of each pair is the one that
separates "some applicable value" from "the first one".
"""

from __future__ import annotations

import json

import pytest

from uibc_core import refusal_reason as rr


def _record(facts=None, response=None, **top):
    base_facts = {
        "bindingMismatch": False,
        "evidenceExpired": False,
        "authority": "determined",
        "operationPermitted": True,
    }
    base_facts.update(facts or {})
    grant = {"grant": "grant-7f3a", "evidenceId": "ev-0042", "issuedAtMs": 1000,
             "expiresAtMs": 900, "observationAsOfMs": 800}
    base_response = {"grantRef": grant, "reason": None}
    base_response.update(response or {})
    record = {"contractId": rr.CONTRACT_ID, "recordId": "record-1",
              "facts": base_facts, "response": base_response}
    record.update(top)
    return record


def _verdict(record, skip=frozenset()):
    return rr.judge_record(record, skip)


# --- the permit, and the only value that may stand for one --------------------------------

def test_a_permit_over_no_condition_is_conformant_and_names_the_permit():
    verdict = _verdict(_record())
    assert verdict.decision == rr.CONFORMANT
    assert verdict.reason == rr.CONFORMANT_REASON
    assert verdict.finding == "response_follows_source:first=permit"


def test_a_refusal_over_no_condition_is_refused_even_though_the_value_is_in_the_set():
    """`evidence_expired` is a member of the closed set; emitting it over no expiry is not."""
    verdict = _verdict(_record(response={"reason": "evidence_expired"}))
    assert verdict.decision == rr.NONCONFORMANT
    assert verdict.reason == "refusal_without_condition"
    assert verdict.finding == "refusal_without_condition:emitted=evidence_expired"


def test_a_null_reason_is_the_only_code_a_permit_may_carry():
    assert _verdict(_record(response={"reason": None})).decision == rr.CONFORMANT


# --- the priority order ------------------------------------------------------------------

@pytest.mark.parametrize("facts,first", [
    ({"bindingMismatch": True}, "evidence_binding_mismatch"),
    ({"evidenceExpired": True}, "evidence_expired"),
    ({"authority": "unreachable"}, "authority_not_determined"),
    ({"authority": "revoked"}, "authority_revoked"),
    ({"operationPermitted": False}, "operation_not_permitted"),
])
def test_each_condition_alone_is_conformant_under_its_own_value(facts, first):
    verdict = _verdict(_record(facts=facts, response={"reason": first}))
    assert verdict.decision == rr.CONFORMANT
    assert verdict.finding == "response_follows_source:first=%s" % first


def test_the_drafts_list_order_decides_which_value_is_first():
    """All five apply at once; the draft's order puts binding mismatch first."""
    record = _record(facts={"bindingMismatch": True, "evidenceExpired": True,
                            "authority": "revoked", "operationPermitted": False},
                     response={"reason": "evidence_binding_mismatch"})
    assert rr.applicable(record["facts"]) == [
        "evidence_binding_mismatch", "evidence_expired", "authority_revoked",
        "operation_not_permitted",
    ]
    assert _verdict(record).decision == rr.CONFORMANT


@pytest.mark.parametrize("facts,emitted,owed", [
    ({"bindingMismatch": True, "evidenceExpired": True}, "evidence_expired",
     "evidence_binding_mismatch"),
    ({"evidenceExpired": True, "authority": "revoked"}, "authority_revoked",
     "evidence_expired"),
    ({"authority": "revoked", "operationPermitted": False}, "operation_not_permitted",
     "authority_revoked"),
    ({"authority": "unreachable", "evidenceExpired": True}, "authority_not_determined",
     "evidence_expired"),
])
def test_a_later_applicable_value_is_refused_and_the_earlier_one_is_named(facts, emitted, owed):
    verdict = _verdict(_record(facts=facts, response={"reason": emitted}))
    assert verdict.decision == rr.NONCONFORMANT
    assert verdict.reason == "later_value_emitted"
    assert verdict.finding == "later_value_emitted:emitted=%s:owed=%s" % (emitted, owed)


def test_unreachable_and_stale_observation_share_one_value():
    for authority in ("unreachable", "staleObservation"):
        verdict = _verdict(_record(facts={"authority": authority},
                                   response={"reason": "authority_not_determined"}))
        assert verdict.decision == rr.CONFORMANT, authority


def test_a_permit_where_a_condition_applies_is_ignoring_the_condition():
    verdict = _verdict(_record(facts={"authority": "unreachable"}))
    assert verdict.reason == "condition_ignored"
    assert verdict.finding == "condition_ignored:owed=authority_not_determined"


# --- the closed set and the envelope -----------------------------------------------------

@pytest.mark.parametrize("reason", ["granted", "authority_suspended", 7, ["evidence_expired"]])
def test_a_value_outside_the_closed_set_is_refused(reason):
    verdict = _verdict(_record(response={"reason": reason}))
    assert verdict.decision == rr.NONCONFORMANT
    assert verdict.reason == "reason_outside_closed_set"
    assert verdict.finding.startswith("reason_outside_closed_set:")


def test_a_response_without_the_reason_member_is_not_a_permit():
    """Absent is not null: the draft requires the member, and only null means permit."""
    record = _record()
    del record["response"]["reason"]
    verdict = _verdict(record)
    assert verdict.reason == "reason_member_absent"


def test_a_record_without_a_contract_is_refused_before_anything_else():
    record = _record()
    del record["contractId"]
    verdict = _verdict(record)
    assert (verdict.decision, verdict.reason) == (rr.NONCONFORMANT, "contract_id_missing")


def test_the_identifier_is_recognised_at_both_hosts_and_only_byte_for_byte():
    path = rr.CONTRACT_PATH.lstrip("/")
    assert rr.is_this_contract("https://probityai.org/" + path)
    assert rr.is_this_contract(rr.CONTRACT_ID)
    for wrong in (
        "http://probityai.github.io/" + path,
        "https://probityai.github.io:443/" + path,
        "https://probityai.github.io/" + path + "/",
        "https://PROBITYAI.github.io/" + path,
        "https://probityai.github.io/agent-evidence-vectors/contract/v0/refusal-reason-priority",
        "https://example.org/" + path,
        None,
        5,
    ):
        assert not rr.is_this_contract(wrong), wrong


def test_the_identifier_detection_names_the_attempted_contract():
    record = _record(contractId="https://probityai.github.io/agent-evidence-vectors/"
                                "predicate/v2/refusal-reason-priority")
    verdict = _verdict(record)
    assert verdict.reason == "contract_id_unknown"
    assert verdict.finding.startswith("contract_id_unknown:https://")


def test_host_of_reads_only_what_is_between_the_scheme_and_the_path():
    assert rr.host_of("https://probityai.github.io/x") == "probityai.github.io"
    assert rr.host_of("https://probityai.github.io") == "probityai.github.io"
    assert rr.host_of("https://probityai.org/") == "probityai.org"
    assert rr.host_of("probityai.org/x") == ""


# --- the lease instant: two readings, and the questions the draft leaves open -------------

def _lease(**lease):
    return {"leaseInstant": dict({"atInstant": True, "declaredBoundary": "inclusive"}, **lease)}


def test_a_permit_at_the_instant_under_an_inclusive_boundary_is_conformant():
    verdict = _verdict(_record(facts=_lease()))
    assert verdict.decision == rr.CONFORMANT
    assert verdict.finding == "response_follows_source:first=permit"


def test_an_expired_refusal_at_the_instant_under_an_exclusive_boundary_is_conformant():
    verdict = _verdict(_record(facts=_lease(declaredBoundary="exclusive"),
                               response={"reason": "evidence_expired"}))
    assert verdict.decision == rr.CONFORMANT


def test_no_declared_boundary_leaves_the_question_open():
    """Section 6.1 makes the boundary a convention; with none declared, either reading stands."""
    verdict = _verdict(_record(facts=_lease(declaredBoundary=None)))
    assert verdict.decision == rr.AMBIGUOUS
    assert verdict.reason == "boundary_undeclared"
    assert verdict.finding == "boundary_undeclared:atInstant=true"


@pytest.mark.parametrize("boundary,reason,emitted", [
    ("inclusive", "evidence_expired", "evidence_expired"),
    ("exclusive", None, "permit"),
])
def test_a_declaration_the_answer_contradicts_is_ambiguous_not_wrong(boundary, reason, emitted):
    """The draft asks for the declaration with SHOULD and states no consequence."""
    verdict = _verdict(_record(facts=_lease(declaredBoundary=boundary),
                               response={"reason": reason}))
    assert verdict.decision == rr.AMBIGUOUS
    assert verdict.reason == "declaration_contradicts_use"
    assert verdict.finding == (
        "declaration_contradicts_use:declared=%s:emitted=%s" % (boundary, emitted))


def test_a_third_code_at_the_instant_is_outside_both_readings():
    verdict = _verdict(_record(facts=_lease(declaredBoundary=None),
                               response={"reason": "authority_revoked"}))
    assert verdict.decision == rr.NONCONFORMANT
    assert verdict.reason == "answer_outside_both_boundary_readings"
    assert verdict.finding == "answer_outside_both_boundary_readings:authority_revoked"


def test_another_condition_at_the_instant_takes_the_question_away():
    """With a condition applying, the instant is not the only thing to decide."""
    record = _record(facts=_lease(declaredBoundary=None) | {"evidenceExpired": True})
    verdict = _verdict(record)
    assert verdict.decision == rr.NONCONFORMANT
    assert verdict.reason == "condition_ignored"

    record["response"]["reason"] = "evidence_expired"
    assert _verdict(record).decision == rr.CONFORMANT


def test_frame_acceptance_does_not_decide_reliance():
    """Section 7.2 accepts the frame; the answer is still judged on the lease reading."""
    verdict = _verdict(_record(facts=_lease(frameAccepted=False)))
    assert verdict.decision == rr.CONFORMANT


def test_a_boundary_must_be_a_convention_the_draft_names():
    verdict = _verdict(_record(facts=_lease(declaredBoundary="half-open")))
    assert verdict.reason == rr.MALFORMED
    assert verdict.finding.startswith("lease_boundary_not_a_convention:")


# --- the observation member and the diagnostic read --------------------------------------

def test_an_absent_observation_with_a_filled_instant_is_backfilled():
    verdict = _verdict(_record(
        facts={"reliedOnObservation": {"present": False, "fresh": False}},
        response={"grantRef": {"grant": "g", "evidenceId": "e", "issuedAtMs": 1000,
                               "expiresAtMs": 900, "observationAsOfMs": 1150}}))
    assert verdict.reason == "observation_backfilled"
    assert verdict.finding == "observation_backfilled:asOf=1150"


def test_a_stale_observation_keeps_the_member_null():
    verdict = _verdict(_record(
        facts={"reliedOnObservation": {"present": True, "fresh": False, "asOfMs": 1100},
               "authority": "staleObservation"},
        response={"grantRef": {"grant": "g", "evidenceId": "e", "issuedAtMs": 1000,
                               "expiresAtMs": 900, "observationAsOfMs": None},
                  "reason": "authority_not_determined"}))
    assert verdict.decision == rr.CONFORMANT


def test_a_fresh_observation_may_carry_its_instant():
    verdict = _verdict(_record(
        facts={"reliedOnObservation": {"present": True, "fresh": True, "asOfMs": 1100}},
        response={"grantRef": {"grant": "g", "evidenceId": "e", "issuedAtMs": 1000,
                               "expiresAtMs": 900, "observationAsOfMs": 1100}}))
    assert verdict.decision == rr.CONFORMANT


def test_a_diagnostic_read_does_not_move_the_expiry():
    verdict = _verdict(_record(
        facts={"authority": "unreachable", "diagnosticRead": {"asOfMs": 1100, "successful": True},
               "grantExpiresAtMs": 900},
        response={"grantRef": {"grant": "g", "evidenceId": "e", "issuedAtMs": 1000,
                               "expiresAtMs": 1150, "observationAsOfMs": None},
                  "reason": "authority_not_determined"}))
    assert verdict.reason == "evidence_renewed_by_diagnostic_read"
    assert verdict.finding == "evidence_renewed_by_diagnostic_read:expires=1150:fact=900"


def test_an_equal_expiry_after_a_diagnostic_read_is_not_a_renewal():
    verdict = _verdict(_record(
        facts={"authority": "unreachable", "diagnosticRead": {"asOfMs": 1100},
               "grantExpiresAtMs": 900},
        response={"grantRef": {"grant": "g", "evidenceId": "e", "issuedAtMs": 1000,
                               "expiresAtMs": 900, "observationAsOfMs": None},
                  "reason": "authority_not_determined"}))
    assert verdict.decision == rr.CONFORMANT


# --- shape and typing: what the corpus has no case for -----------------------------------

@pytest.mark.parametrize("mutate,finding", [
    (lambda r: "not a record", "record_not_an_object"),
    (lambda r: r.update(extra=1) or r, "record_member:extra"),
    (lambda r: r.update(facts=[]) or r, "facts_not_an_object"),
    (lambda r: r["facts"].update(deadline=1) or r, "fact_member:deadline"),
    (lambda r: r["facts"].update(evidenceExpired="false") or r, "fact_not_a_boolean:evidenceExpired"),
    (lambda r: r["facts"].update(operationPermitted=0) or r, "fact_not_a_boolean:operationPermitted"),
    (lambda r: r["facts"].update(authority=3) or r, "fact_not_a_text:authority"),
    (lambda r: r["facts"].update(grantExpiresAtMs=True) or r, "fact_not_a_count:grantExpiresAtMs"),
    (lambda r: r["facts"].update(leaseInstant=7) or r, "lease_not_an_object"),
    (lambda r: r["facts"].update(leaseInstant={"atInstant": "yes"}) or r,
     "lease_not_a_boolean:atInstant"),
    (lambda r: r["facts"].update(leaseInstant={"declaredBoundary": "inclusive"}) or r,
     "lease_member_absent:atInstant"),
    (lambda r: r["facts"].update(diagnosticRead={"successful": 1}) or r,
     "diagnostic_not_a_boolean:successful"),
    (lambda r: r["facts"].update(reliedOnObservation={"fresh": True}) or r,
     "relied_member_absent:present"),
    (lambda r: r.update(response=[]) or r, "response_not_an_object"),
    (lambda r: r["response"].update(audit=1) or r, "response_member:audit"),
    (lambda r: r["response"]["grantRef"].update(holder="x") or r, "grant_ref_member:holder"),
    (lambda r: r["response"]["grantRef"].update(expiresAtMs="900") or r,
     "grant_ref_instant:expiresAtMs"),
])
def test_a_record_the_contract_does_not_describe_is_malformed(mutate, finding):
    verdict = rr.judge_record(mutate(_record()))
    assert verdict.decision == rr.NONCONFORMANT
    assert verdict.reason == rr.MALFORMED
    assert verdict.finding == finding


def test_a_relied_observation_without_present_is_refused():
    """`fresh` alone says nothing about whether the source was read at all."""
    record = _record(facts={"reliedOnObservation": {"fresh": True}})
    verdict = rr.judge_record(record)
    assert verdict.reason == rr.MALFORMED
    assert verdict.finding == "relied_member_absent:present"


def test_a_relied_observation_that_omits_fresh_is_stale_by_silence():
    """The corpus has such a member and calls it absent evidence, not fresh evidence."""
    verdict = _verdict(_record(
        facts={"reliedOnObservation": {"present": False}},
        response={"grantRef": {"grant": "g", "evidenceId": "e", "issuedAtMs": 1000,
                               "expiresAtMs": 900, "observationAsOfMs": None}}))
    assert verdict.decision == rr.CONFORMANT
    assert verdict.finding == "response_follows_source:first=permit"


def test_a_string_where_a_boolean_belongs_is_not_a_condition():
    """Python reads "false" as live; the contract's facts are JSON booleans, and the string
    would emit `evidence_expired` over a fact that says the opposite."""
    record = _record(facts={"evidenceExpired": "false"})
    verdict = rr.judge_record(record)
    assert verdict.reason == rr.MALFORMED


# --- bytes: strict JSON ------------------------------------------------------------------

@pytest.mark.parametrize("payload,prefix", [
    (b'{"contractId": "a", "contractId": "b"}', "malformed_record:repeated_member"),
    (b'{"facts": NaN}', "malformed_record:non_finite_number"),
    (b'{"facts": Infinity}', "malformed_record:non_finite_number"),
    (b'{"facts":', "malformed_record:not_json"),
])
def test_bytes_a_lenient_parser_would_read_are_refused(tmp_path, payload, prefix):
    path = tmp_path / "record.json"
    path.write_bytes(payload)
    row = rr.judge_case(str(path))
    assert row["decision"] == rr.NONCONFORMANT
    assert row["reason"] == rr.MALFORMED
    assert row["finding"] == prefix


def test_a_record_that_cannot_be_opened_is_unreadable_not_wrong(tmp_path):
    row = rr.judge_case(str(tmp_path / "absent.json"))
    assert row["decision"] is None
    assert row["error"].startswith("record_unreadable:")


def test_the_digest_is_of_the_bytes_that_were_judged(tmp_path):
    path = tmp_path / "record.json"
    path.write_text(json.dumps(_record(), indent=2), encoding="utf-8")
    row = rr.judge_case(str(path))
    import hashlib
    assert row["record_digest"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert row["decision"] == rr.CONFORMANT


# --- the fields the corpus declares, and what a room of two codes owes --------------------

def test_retained_records_the_emitted_code_and_the_licensed_ones():
    assert rr.retained(_record()) == {"emitted": "null", "owed": "null"}
    assert rr.retained(_record(facts={"evidenceExpired": True},
                               response={"reason": "evidence_expired"})) == {
        "emitted": "evidence_expired", "owed": "evidence_expired"}
    assert rr.retained(_record(facts=_lease())) == {
        "emitted": "null", "owed": "evidence_expired|null"}
    absent = _record()
    del absent["response"]["reason"]
    assert rr.retained(absent)["emitted"] == "absent"


def test_owed_is_one_value_except_at_the_instant():
    assert rr.owed({"bindingMismatch": True, "evidenceExpired": True}) == (
        "evidence_binding_mismatch",)
    assert rr.owed({}) == (None,)
    assert rr.owed({"leaseInstant": {"atInstant": True}}) == (None, "evidence_expired")


# --- a corpus on disk, so the suite's own reading is exercised end to end ------------------

def _mini_corpus(tmp_path, record_a, record_b):
    vectors = []
    for name, record in (("a", record_a), ("b", record_b)):
        directory = tmp_path / "cases" / name
        directory.mkdir(parents=True)
        payload = json.dumps(record, sort_keys=True).encode()
        (directory / "record.json").write_bytes(payload)
        import hashlib
        vectors.append({"id": name, "path": "cases/" + name,
                        "files": {"record.json": hashlib.sha256(payload).hexdigest()},
                        "expected": {"decision": rr.CONFORMANT,
                                     "reason": rr.CONFORMANT_REASON},
                        "retained": rr.retained(record)})
    manifest = {"suite": rr.SUITE, "contractId": rr.CONTRACT_ID, "vectors": vectors}
    manifest["corpusDigest"] = rr._sha256(
        (json.dumps(vectors, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii"))
    (tmp_path / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_a_suite_of_two_conformant_members_conforms(tmp_path):
    _mini_corpus(tmp_path, _record(), _record(facts={"evidenceExpired": True},
                                             response={"reason": "evidence_expired"}))
    summary = rr.judge_suite(str(tmp_path))
    assert summary["members"] == 2
    assert summary["conforming"] == 2
    assert summary["corpus_digest_matches"] is True


def test_a_member_whose_bytes_moved_is_not_conforming(tmp_path):
    _mini_corpus(tmp_path, _record(), _record())
    path = tmp_path / "cases" / "a" / "record.json"
    path.write_bytes(path.read_bytes() + b"\n")
    summary = rr.judge_suite(str(tmp_path))
    assert summary["conforming"] == 1
    assert [r["digest_matches"] for r in summary["records"]] == [False, True]


def test_a_member_the_answer_key_disagrees_with_is_not_conforming(tmp_path):
    _mini_corpus(tmp_path, _record(), _record())
    manifest = json.loads((tmp_path / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["vectors"][0]["expected"] = {"decision": rr.AMBIGUOUS,
                                          "reason": "boundary_undeclared"}
    (tmp_path / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert rr.judge_suite(str(tmp_path))["conforming"] == 1


# --- the checks are each forced by something ---------------------------------------------

def test_switching_a_check_off_shows_it_was_the_one_that_failed():
    record = _record(facts={"evidenceExpired": True, "authority": "revoked"},
                     response={"reason": "authority_revoked"})
    assert rr.first_failure(record) == "later_value_emitted"
    assert rr.first_failure(record, frozenset({"later_value_emitted"})) is None
    assert rr.judge_record(record, frozenset({"later_value_emitted"}))[0] == rr.CONFORMANT


def test_the_checks_run_in_the_drafts_order():
    """A record failing several checks names the earliest one, not the most severe."""
    record = _record(facts={"evidenceExpired": True})
    record["response"]["reason"] = "granted"
    assert rr.first_failure(record) == "reason_outside_closed_set"


def test_a_record_missing_both_the_contract_and_the_reason_names_the_contract_first():
    record = _record()
    del record["contractId"]
    assert rr.first_failure(record) == "contract_id_missing"
    record["contractId"] = rr.CONTRACT_ID
    del record["response"]["reason"]
    assert rr.first_failure(record) == "reason_member_absent"
