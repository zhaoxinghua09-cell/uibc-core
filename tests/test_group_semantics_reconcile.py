"""A case's group must agree with the direction its checks and result imply."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import group_semantics_reconcile as gs

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _cases():
    return [
        {"id": "01", "group": "positive", "expected_checks": [],
         "expected_result": "INCONCLUSIVE"},
        {"id": "02", "group": "core", "expected_checks": ["S4"],
         "expected_result": "FAIL"},
    ]


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return gs.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_set_is_ready():
    verdict, _ = gs.audit(ROOT, _cases())
    assert verdict == "ready"


def test_unknown_group_is_named():
    cases = _cases()
    cases[1]["group"] = "sideways"
    verdict, checks = gs.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["groups:vocabulary"].verdict == "fail"


def test_positive_with_fired_checks_is_named():
    cases = _cases()
    cases[0]["expected_checks"] = ["S2"]
    verdict, checks = gs.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["positive:checks-empty"].verdict == "fail"


def test_positive_fail_result_is_named():
    cases = _cases()
    cases[0]["expected_result"] = "FAIL"
    verdict, checks = gs.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["positive:result-not-fail"].verdict == "fail"


def test_mutant_without_checks_is_named():
    cases = _cases()
    cases[1]["expected_checks"] = []
    verdict, checks = gs.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["mutant:checks-nonempty"].verdict == "fail"


def test_mutant_non_fail_result_is_named():
    cases = _cases()
    cases[1]["expected_result"] = "PASS"
    verdict, checks = gs.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["mutant:result-fail"].verdict == "fail"


def test_mutant_accept_declaration_is_named():
    cases = _cases()
    cases[1]["expect"] = "accept"
    verdict, checks = gs.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["mutant:not-accept"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(gs.summary(ROOT))
    assert parsed == {"cases": 58, "positive": 6, "verdict": "ready"}
