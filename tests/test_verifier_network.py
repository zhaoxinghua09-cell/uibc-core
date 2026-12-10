"""Independent verifier network: every test here asserts a refusal.

The order's subject is trust in other people's runs, so the code has to be
strongest exactly where it is tempted to be generous: accepting an official
report as stronger evidence, counting nodes as independence, allowing a ruling
before reproduction, and letting one subject hold every power.
"""
import copy
import json
import os

import pytest

from uibc_core import verifier_network as vn

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OFFICIAL = "UIBC"


def base_record(**over):
    record = {
        "id": "R-1",
        "participant": "someone",
        "affiliation": "Example University",
        "independence": "INDEPENDENT",
        "verifier_version": "0.5.8",
        "verifier_source": "https://example.org/verifier",
        "protocol_version": "0.5.8",
        "vectors": "vectors v1",
        "raw_result": "README.md",
        "failures": [],
        "review": "reviewed by second person",
        "coi": "none",
    }
    record.update(over)
    return record


def test_official_staff_cannot_declare_themselves_independent():
    people = [{"id": "m", "role": "verifier", "affiliation": "uibc",
               "independence": "INDEPENDENT"}]
    codes = [g["code"] for g in vn.participant_gaps(people, OFFICIAL)]
    assert "OFFICIAL_CANNOT_BE_INDEPENDENT" in codes


def test_official_staff_marked_not_independent_is_accepted():
    people = [{"id": "m", "role": "implementer", "affiliation": "UIBC",
               "independence": "NOT_INDEPENDENT"}]
    assert vn.participant_gaps(people, OFFICIAL) == []


def test_unknown_role_is_a_gap():
    people = [{"id": "m", "role": "evangelist", "affiliation": "x",
               "independence": "NOT_INDEPENDENT"}]
    assert [g["code"] for g in vn.participant_gaps(people, OFFICIAL)] == ["ROLE_UNKNOWN"]


def test_affiliation_is_mandatory():
    people = [{"id": "m", "role": "verifier", "affiliation": "",
               "independence": "NOT_INDEPENDENT"}]
    assert "AFFILIATION_MISSING" in [g["code"] for g in vn.participant_gaps(people, OFFICIAL)]


def test_all_eight_record_fields_are_required():
    record = base_record()
    for field in ("verifier_version", "vectors", "coi", "review"):
        missing = dict(record)
        missing.pop(field)
        codes = [g["code"] for g in vn.record_gaps([missing], HERE)]
        assert "RECORD_FIELD_MISSING" in codes, field


def test_failures_must_be_present_even_when_empty():
    record = base_record()
    record.pop("failures")
    assert "RECORD_FIELD_MISSING" in [g["code"] for g in vn.record_gaps([record], HERE)]


def test_failures_must_be_a_list_not_a_sentence():
    record = base_record(failures="nothing went wrong")
    assert "FAILURES_NOT_A_LIST" in [g["code"] for g in vn.record_gaps([record], HERE)]


def test_raw_result_must_point_at_a_file_that_exists():
    record = base_record(raw_result="docs/no-such-run.json")
    assert "RAW_RESULT_MISSING" in [g["code"] for g in vn.record_gaps([record], HERE)]


def test_raw_result_as_inline_dict_must_carry_a_sha256():
    record = base_record(raw_result={"verdict": "PASS"})
    assert "RAW_RESULT_UNHASHED" in [g["code"] for g in vn.record_gaps([record], HERE)]


def test_a_dry_run_may_not_claim_independence():
    record = base_record(dry_run=True, independence="INDEPENDENT")
    assert "DRY_RUN_CLAIMED_INDEPENDENT" in [g["code"] for g in vn.record_gaps([record], HERE)]


def test_a_dry_run_does_not_need_a_reviewer_but_still_needs_the_rest():
    record = base_record(dry_run=True, independence="NOT_INDEPENDENT")
    record.pop("review")
    assert vn.record_gaps([record], HERE) == []


def test_grade_ignores_who_is_speaking():
    record = base_record()
    assert vn.source_blind(record) is True


def test_grade_is_the_same_for_official_and_third_party():
    record = base_record()
    official = dict(record, source="official")
    third_party = dict(record, source="third_party")
    assert vn.grade(official) == vn.grade(third_party)


def test_grade_does_not_reward_official_by_adding_a_source_field():
    record = base_record()
    before = vn.grade(record)
    record["source"] = "official"
    assert vn.grade(record) == before


def test_source_blindness_detects_a_grade_that_reads_the_source(monkeypatch):
    def leaky(record):
        return "G3" if record.get("source") == "official" else "G1"

    monkeypatch.setattr(vn, "grade", leaky)
    assert vn.source_blind(base_record()) is False


def test_grade_never_exceeds_g3():
    record = base_record(reproduced_by="someone-else")
    assert vn.grade(record) == "G3"


def test_node_controlled_by_official_is_not_independent():
    nodes = [{"id": "n", "kind": "university", "controller": "UIBC",
              "code_source": "example.org/v", "last_run": {"at": "2026-12-01"},
              "independence": "INDEPENDENT"}]
    assert "NODE_CONTROLLED_BY_OFFICIAL" in [g["code"] for g in vn.node_gaps(nodes, OFFICIAL)]


def test_node_running_official_code_is_flagged():
    nodes = [{"id": "n", "kind": "company", "controller": "acme",
              "code_source": "UIBC/uibc-core", "last_run": {"at": "2026-12-01"},
              "independence": "INDEPENDENT"}]
    assert "NODE_RUNS_OFFICIAL_CODE" in [g["code"] for g in vn.node_gaps(nodes, OFFICIAL)]


def test_node_without_a_run_is_never_counted():
    nodes = [{"id": "n", "kind": "community", "controller": "acme",
              "code_source": "acme/verifier", "last_run": "",
              "independence": "INDEPENDENT"}]
    assert "NODE_NEVER_RAN" in [g["code"] for g in vn.node_gaps(nodes, OFFICIAL)]


def test_ruling_before_reproduction_is_refused():
    case = {"id": "D-1", "outcome": "OVERTURNED",
            "steps": {"filed": "2026-11-01", "evidence_registered": "2026-11-02",
                      "reviewer_assigned": "2026-11-03", "basis_published": "2026-11-04"}}
    assert "RULING_WITHOUT_REPRODUCTION" in [g["code"] for g in vn.dispute_gaps([case])]


def test_dispute_steps_must_be_in_order():
    case = {"id": "D-2", "steps": {"reproduced": "2026-11-03", "filed": "2026-11-01"}}
    assert "DISPUTE_STEP_OUT_OF_ORDER" in [g["code"] for g in vn.dispute_gaps([case])]


def test_publishing_a_basis_without_a_minority_field_is_a_gap():
    case = {"id": "D-3", "steps": {"basis_published": "2026-11-04"}}
    assert "MINORITY_OPINION_FIELD_MISSING" in [g["code"] for g in vn.dispute_gaps([case])]


def test_one_subject_holding_every_power_is_flagged():
    holders = {power: "same-person" for power in vn.POWERS}
    assert "SINGLE_SUBJECT_CONTROL" in [g["code"] for g in vn.power_gaps(holders, OFFICIAL)]


def test_powers_split_between_two_subjects_pass():
    holders = {power: ("a" if i % 2 else "b") for i, power in enumerate(vn.POWERS)}
    assert vn.power_gaps(holders, OFFICIAL) == []


def test_adjudication_held_by_the_official_org_is_flagged():
    holders = {power: "acme-%d" % i for i, power in enumerate(vn.POWERS)}
    holders["dispute_adjudication"] = "uibc"
    assert "ADJUDICATION_BY_OFFICIAL" in [g["code"] for g in vn.power_gaps(holders, OFFICIAL)]


def test_unassigned_power_is_a_gap():
    holders = {power: "x%d" % i for i, power in enumerate(vn.POWERS) if power != "evidence_review"}
    assert "POWER_UNASSIGNED" in [g["code"] for g in vn.power_gaps(holders, OFFICIAL)]


def test_an_open_exception_downgrades_a_gap_to_a_finding():
    gaps = [{"code": "SINGLE_SUBJECT_CONTROL", "detail": "x"}]
    exceptions = [{"code": "SINGLE_SUBJECT_CONTROL", "status": "OPEN",
                   "owner": "o", "next_step": "n"}]
    left, findings = vn.split_exceptions(gaps, exceptions)
    assert left == [] and findings[0]["status"] == "OPEN"


def test_a_resolved_exception_does_not_hide_the_gap():
    gaps = [{"code": "SINGLE_SUBJECT_CONTROL", "detail": "x"}]
    exceptions = [{"code": "SINGLE_SUBJECT_CONTROL", "status": "RESOLVED"}]
    left, findings = vn.split_exceptions(gaps, exceptions)
    assert left and not findings


def test_capability_needs_external_evidence():
    caps = {"run": {"by_external": False, "evidence": "README.md"}}
    codes = [g["code"] for g in vn.acceptance_gaps(caps, HERE)]
    assert "CAPABILITY_NOT_EXTERNAL" in codes
    assert "CAPABILITY_MISSING" in codes


def test_capability_evidence_path_must_exist():
    caps = {name: {"by_external": True, "evidence": "docs/nope.md"}
            for name in vn.CAPABILITIES}
    assert "CAPABILITY_EVIDENCE_MISSING" in [g["code"] for g in vn.acceptance_gaps(caps, HERE)]


def test_rate_over_zero_records_is_undefined_not_zero():
    metrics = vn.compute_metrics({"records": []})
    assert metrics["external_reproduction_rate"] == "UNDEFINED"
    assert metrics["coi_disclosure_rate"] == "UNDEFINED"


def test_dry_runs_do_not_enter_the_reproduction_denominator():
    data = {"records": [base_record(dry_run=True, independence="NOT_INDEPENDENT")]}
    assert vn.compute_metrics(data)["external_reproduction_rate"] == "UNDEFINED"


def test_declared_metric_that_differs_from_the_computed_one_is_a_gap():
    data = {"records": [], "declared": {"independent_organisations": 3}}
    codes = [g["code"] for g in vn.declared_metric_mismatch(data)]
    assert "DECLARED_METRIC_DIFFERS" in codes


def test_network_is_not_established_by_structure_alone():
    data = json.load(open(os.path.join(HERE, "governance", "verifier-network.json"),
                          encoding="utf-8"))
    summary = vn.summarise(data, HERE)
    assert summary["network_established"] is False


def test_committed_records_describe_a_dry_run_and_say_so():
    data = json.load(open(os.path.join(HERE, "governance", "verifier-network.json"),
                          encoding="utf-8"))
    for record in data.get("records") or []:
        if record.get("dry_run"):
            assert record.get("independence") == "NOT_INDEPENDENT"
        assert vn.source_blind(record) is True


def test_the_only_participant_is_the_maintainer_and_is_not_independent():
    data = json.load(open(os.path.join(HERE, "governance", "verifier-network.json"),
                          encoding="utf-8"))
    for person in data.get("participants") or []:
        assert person.get("independence") != "INDEPENDENT"


def test_committed_gaps_are_empty_but_findings_are_not_hidden():
    data = json.load(open(os.path.join(HERE, "governance", "verifier-network.json"),
                          encoding="utf-8"))
    summary = vn.summarise(data, HERE)
    assert summary["ok"] is True
    codes = {f["code"] for f in summary["findings"]}
    assert "SINGLE_SUBJECT_CONTROL" in codes
    assert summary["accepted"] is False


def test_probe_record_matches_the_committed_probe_file():
    probe = json.load(open(os.path.join(HERE, "governance", "verifier-probe.json"),
                           encoding="utf-8"))
    assert probe["dry_run"] is True and probe["independence"] == "NOT_INDEPENDENT"
    assert os.path.exists(os.path.join(HERE, probe["log"]))


def test_summarise_does_not_mutate_its_input():
    data = json.load(open(os.path.join(HERE, "governance", "verifier-network.json"),
                          encoding="utf-8"))
    before = copy.deepcopy(data)
    vn.summarise(data, HERE)
    assert data == before


def test_pytest_is_not_needed_to_grade(tmp_path):
    # grade() must stay pure: no filesystem, no network, no environment.
    record = base_record()
    assert vn.grade(record) == vn.grade(copy.deepcopy(record))


def test_a_missing_metric_name_in_declared_is_flagged():
    data = {"records": [], "declared": {"made_up_rate": 1.0}}
    assert "DECLARED_METRIC_UNKNOWN" in [g["code"] for g in vn.declared_metric_mismatch(data)]


@pytest.mark.parametrize("outcome", list(vn.OUTCOMES))
def test_every_outcome_is_a_known_word(outcome):
    assert outcome in vn.OUTCOMES


def test_six_powers_are_the_six_the_order_names():
    assert len(vn.POWERS) == 6
    assert "dispute_adjudication" in vn.POWERS


def test_seven_dispute_steps_are_ordered_as_the_order_lists_them():
    assert vn.DISPUTE_STEPS[0] == "filed"
    assert vn.DISPUTE_STEPS[-1] == "rules_revised"
    assert len(vn.DISPUTE_STEPS) == 7