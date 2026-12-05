"""Oracle grounds records must join expected cases, checks, and the basis table."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import oracle_grounds_reconcile as ogr
from uibc_core.basis import BASIS

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _sources() -> tuple[list[dict], list[dict], dict[str, str]]:
    index = {"S2": "identity", "S1": "lifecycle"}
    expected = [
        {"case": "g1", "expected_first_fail": "S2"},
        {"case": "g2", "expected_first_fail": "S1"},
    ]
    s2_basis = ogr.BASIS_CLASS[BASIS["S2"]["class"]]
    grounds = [
        {"case": "g1", "check": "S2", "basis": s2_basis,
         "clause_source": "docs/spec-sources/draft.txt", "clause_section": "§1",
         "clause_quote": "must say what it rests on"},
        {"case": "g2", "check": "S1", "basis": "own_choice"},
    ]
    return expected, grounds, index


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return ogr.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_sources_are_ready():
    expected, grounds, index = _sources()
    verdict, _ = ogr.audit(ROOT, expected, grounds, index)
    assert verdict == "ready"


def test_duplicate_and_outside_cases_are_named():
    expected, grounds, index = _sources()
    grounds.append(dict(grounds[0]))
    grounds.append({"case": "unknown", "check": "S2", "basis": "own_choice"})
    verdict, checks = ogr.audit(ROOT, expected, grounds, index)
    assert verdict == "blocked"
    assert by_name(checks)["grounds:cases-unique"].verdict == "fail"
    assert by_name(checks)["grounds:cases-join-expected"].verdict == "fail"


def test_unknown_check_and_check_mismatch_are_named():
    expected, grounds, index = _sources()
    grounds[0]["check"] = "S99"
    grounds[1]["check"] = "S1"
    verdict, checks = ogr.audit(ROOT, expected, grounds, index)
    assert verdict == "blocked"
    assert by_name(checks)["grounds:check-known"].verdict == "fail"
    assert by_name(checks)["grounds:check-matches-expected"].verdict == "fail"


def test_basis_vocabulary_and_clause_conditions_are_named():
    expected, grounds, index = _sources()
    grounds[0]["basis"] = "maybe"
    grounds[1]["clause_quote"] = "a borrowed idea"
    del grounds[0]["clause_section"]
    verdict, checks = ogr.audit(ROOT, expected, grounds, index)
    assert verdict == "blocked"
    assert by_name(checks)["grounds:basis-vocabulary"].verdict == "fail"
    assert by_name(checks)["grounds:clause-fields-conditional"].verdict == "fail"


def test_basis_table_mismatch_is_named():
    expected, grounds, index = _sources()
    grounds[0]["basis"] = "borrowed_idea"
    verdict, checks = ogr.audit(ROOT, expected, grounds, index)
    assert verdict == "blocked"
    assert by_name(checks)["grounds:basis-matches-table"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(ogr.summary(ROOT))
    assert parsed == {"borrowed_idea": 9, "draft_mandated": 5, "expected": 30,
                      "grounds": 20, "own_choice": 6, "verdict": "ready"}
