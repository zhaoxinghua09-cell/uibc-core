"""Coverage totals must recompute from sources and stay internally additive."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import coverage_totals_reconcile as ctr

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _sources() -> tuple[dict, dict, dict]:
    manifest = {"cases": [{"id": "11"}, {"id": "12"}]}
    coverage = {
        "checks": [
            {"id": "S1", "title": "covered", "cases": ["11"], "oracle_cases": ["o1"]},
            {"id": "S2", "title": "uncovered", "cases": [], "oracle_cases": ["o1"]},
        ],
        "totals": {
            "cases": 2, "checks": 2, "covered": 1, "uncovered": 1,
            "oracle_checks": 2, "oracle_cases": 2, "oracle_cases_total": 2,
        },
    }
    expected = {"cases": [{"id": "o1"}, {"id": "o2"}]}
    return manifest, coverage, expected


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return ctr.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_sources_are_ready():
    verdict, _ = ctr.audit(ROOT, *_sources())
    assert verdict == "ready"


def test_stale_covered_count_is_named():
    manifest, coverage, expected = _sources()
    coverage["totals"]["covered"] = 2
    verdict, checks = ctr.audit(ROOT, manifest, coverage, expected)
    assert verdict == "blocked"
    assert by_name(checks)["totals:covered-agrees"].verdict == "fail"


def test_stale_uncovered_count_is_named():
    manifest, coverage, expected = _sources()
    coverage["totals"]["uncovered"] = 0
    verdict, checks = ctr.audit(ROOT, manifest, coverage, expected)
    assert verdict == "blocked"
    assert by_name(checks)["totals:uncovered-agrees"].verdict == "fail"


def test_nonadditive_published_totals_are_named():
    manifest, coverage, expected = _sources()
    coverage["totals"]["uncovered"] = 0
    verdict, checks = ctr.audit(ROOT, manifest, coverage, expected)
    assert verdict == "blocked"
    check = by_name(checks)["totals:covered-plus-uncovered"]
    assert check.verdict == "fail"


def test_stale_oracle_counts_are_named():
    manifest, coverage, expected = _sources()
    coverage["totals"]["oracle_checks"] = 1
    coverage["totals"]["oracle_cases"] = 3
    coverage["totals"]["oracle_cases_total"] = 1
    verdict, checks = ctr.audit(ROOT, manifest, coverage, expected)
    assert verdict == "blocked"
    assert by_name(checks)["totals:oracle-checks-agrees"].verdict == "fail"
    assert by_name(checks)["totals:oracle-cases-agrees"].verdict == "fail"
    assert by_name(checks)["totals:oracle-cases-total-agrees"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(ctr.summary(ROOT))
    assert parsed == {
        "cases": 58, "checks": 20, "covered": 16, "uncovered": 4,
        "oracle_checks": 19, "oracle_cases": 20, "oracle_cases_total": 30,
        "verdict": "ready",
    }
