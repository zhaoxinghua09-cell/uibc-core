"""The quorum rule, its refusals, and the vectors that disagree with wrong rules."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from uibc_core.authority_quorum import (
    FAIL,
    INCONCLUSIVE,
    PASS,
    SCHEMA,
    attester_ages,
    evaluate_quorum,
)

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "vectors" / "authority-quorum" / "cases.json"
DECISION = "2026-12-04T00:00:00Z"


def profile(bounds=None, quorum=None, answers=None):
    return {"bounds": bounds or {"*": 300}, "quorum": quorum or {}, "answers": answers or []}


def answer(link, attester, iat):
    return {"link": link, "attester": attester, "iat": iat}


def test_schema_is_named():
    result = evaluate_quorum(profile(answers=[answer("uefi", "a", "2026-12-03T23:58:00Z")]), DECISION)
    assert result["schema"] == SCHEMA
    assert result["verdict"] == PASS


def test_one_party_cannot_satisfy_a_two_party_quorum():
    result = evaluate_quorum(
        profile(quorum={"uefi": 2}, answers=[answer("uefi", "a", "2026-12-03T23:58:00Z")]),
        DECISION)
    assert result["verdict"] == INCONCLUSIVE
    assert result["rows"][0]["reason"] == "quorum-short"
    assert result["rows"][0]["distinct_attesters"] == 1


def test_two_copies_from_one_party_are_one_opinion():
    result = evaluate_quorum(
        profile(quorum={"uefi": 2},
                answers=[answer("uefi", "a", "2026-12-03T23:58:00Z"),
                         answer("uefi", "a", "2026-12-03T23:20:00Z")]),
        DECISION)
    assert result["verdict"] == INCONCLUSIVE
    assert result["rows"][0]["distinct_attesters"] == 1
    assert result["rows"][0]["stale"] == []


def test_a_refresh_replaces_the_earlier_answer():
    parties = attester_ages(
        [answer("uefi", "a", "2026-12-03T23:20:00Z"), answer("uefi", "a", "2026-12-03T23:59:00Z")],
        "uefi", DECISION)
    assert len(parties) == 1
    assert parties[0][2] == 60


def test_answering_without_reaching_the_bound_is_a_fail_not_a_gap():
    result = evaluate_quorum(
        profile(quorum={"uefi": 2},
                answers=[answer("uefi", "a", "2026-12-03T23:40:00Z"),
                         answer("uefi", "b", "2026-12-03T23:41:00Z")]),
        DECISION)
    assert result["verdict"] == FAIL
    assert result["rows"][0]["reason"] == "quorum-stale"


def test_a_declared_link_with_no_answer_stays_in_the_record():
    result = evaluate_quorum(profile(bounds={"uefi": 300, "tpm": 300},
                                     answers=[answer("uefi", "a", "2026-12-03T23:58:00Z")]),
                             DECISION)
    assert [r["link"] for r in result["rows"]] == ["tpm", "uefi"]
    states = {r["link"]: r["state"] for r in result["rows"]}
    assert states == {"tpm": INCONCLUSIVE, "uefi": PASS}
    assert result["verdict"] == INCONCLUSIVE


def test_an_answer_dated_after_the_decision_is_not_fresh():
    result = evaluate_quorum(profile(answers=[answer("uefi", "a", "2026-12-04T00:00:30Z")]), DECISION)
    assert result["verdict"] == INCONCLUSIVE
    assert result["rows"][0]["reason"] == "clock-skew"


def test_worst_link_wins():
    result = evaluate_quorum(
        profile(bounds={"uefi": 60, "tpm": 300},
                answers=[answer("uefi", "a", "2026-12-03T23:00:00Z"),
                         answer("tpm", "b", "2026-12-03T23:58:00Z")]),
        DECISION)
    assert result["verdict"] == FAIL


def test_bound_is_inclusive_at_exactly_the_limit():
    at_bound = evaluate_quorum(profile(bounds={"uefi": 300},
                                       answers=[answer("uefi", "a", "2026-12-03T23:55:00Z")]),
                               DECISION)
    past = evaluate_quorum(profile(bounds={"uefi": 300},
                                   answers=[answer("uefi", "a", "2026-12-03T23:54:59Z")]),
                           DECISION)
    assert at_bound["verdict"] == PASS
    assert past["verdict"] == FAIL


@pytest.mark.parametrize("bad", [
    profile(answers=[{"link": "uefi", "iat": "2026-12-03T23:58:00Z"}]),
    profile(bounds={"uefi": 0}),
    profile(quorum={"uefi": 0}),
    profile(bounds={"uefi": 300}, quorum={"tpm": 2}),
    profile(answers=[answer("uefi", "a", "2026-12-03T23:58:00")]),
])
def test_data_errors_are_refused(bad):
    with pytest.raises(ValueError):
        evaluate_quorum(bad, DECISION)


def test_every_vector_agrees():
    data = json.loads(CASES.read_text(encoding="utf-8"))
    for case in data["cases"]:
        result = evaluate_quorum(case["profile"], data["decision_at"])
        assert result["verdict"] == case["expect"], case["id"]
        for link, want in (case.get("expect_rows") or {}).items():
            row = next(r for r in result["rows"] if r["link"] == link)
            assert row["state"] == want, (case["id"], link)


def test_runner_reports_agreement_and_coverage():
    out = subprocess.run([sys.executable, "tools/run_authority_quorum.py"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    assert "agreed=24" in out
    assert "rejected=5/5" in out
    assert "FAIL=" in out and "INCONCLUSIVE=" in out and "PASS=" in out
    assert out.strip().endswith("OK")


def test_wrong_quorum_rules_are_caught_by_these_vectors():
    out = subprocess.run([sys.executable, "tools/prove_quorum_mutants.py"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    assert "caught=5" in out
    assert "baseline_ok=True" in out
    assert "count-documents" in out
    assert out.strip().endswith("OK")
