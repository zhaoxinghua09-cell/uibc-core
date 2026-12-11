"""The coverage uncovered list must stay joined to its main check rows."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import coverage_uncovered_reconcile as cur

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _coverage() -> dict:
    return {
        "checks": [
            {"id": "S1", "title": "empty check", "cases": [],
             "oracle_cases": ["oracle-s1"]},
            {"id": "S2", "title": "covered check", "cases": ["11"],
             "oracle_cases": ["oracle-s2"]},
        ],
        "uncovered": [
            {"id": "S1", "title": "empty check", "reason": "outside package",
             "oracle_cases": ["oracle-s1"]},
        ],
        "also_covered_by_oracle": [
            {"id": "S1", "oracle_cases": ["oracle-s1"]},
        ],
        "totals": {"checks": 2, "uncovered": 1},
    }


@pytest.fixture(scope="module")
def verdict_and_checks():
    return cur.audit(ROOT)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_table_is_ready():
    verdict, _ = cur.compare(_coverage())
    assert verdict == "ready"


def test_missing_uncovered_entry_is_named():
    cov = _coverage()
    cov["uncovered"] = []
    verdict, checks = cur.compare(cov)
    assert verdict == "blocked"
    check = by_name(checks)["uncovered:set-matches-empty-cases"]
    assert check.verdict == "fail" and "S1" in check.reason


def test_extra_uncovered_id_is_named():
    cov = _coverage()
    cov["uncovered"].append({"id": "S99", "title": "ghost", "reason": "x"})
    verdict, checks = cur.compare(cov)
    assert verdict == "blocked"
    join = by_name(checks)["uncovered:ids-joinable"]
    assert join.verdict == "fail" and "S99" in join.reason


def test_title_mismatch_is_named():
    cov = _coverage()
    cov["uncovered"][0]["title"] = "stale title"
    verdict, checks = cur.compare(cov)
    assert verdict == "blocked"
    check = by_name(checks)["uncovered:title-agrees"]
    assert check.verdict == "fail" and "S1" in check.reason


def test_oracle_case_mismatch_is_named():
    cov = _coverage()
    cov["uncovered"][0]["oracle_cases"] = ["oracle-s9"]
    verdict, checks = cur.compare(cov)
    assert verdict == "blocked"
    check = by_name(checks)["uncovered:oracle-cases-agree"]
    assert check.verdict == "fail" and "S1" in check.reason


def test_also_covered_copy_mismatch_is_named():
    cov = _coverage()
    cov["also_covered_by_oracle"][0]["oracle_cases"] = ["oracle-s9"]
    verdict, checks = cur.compare(cov)
    assert verdict == "blocked"
    check = by_name(checks)["also-oracle:matches-uncovered"]
    assert check.verdict == "fail" and "S1" in check.reason


def test_uncovered_total_drift_is_named():
    cov = _coverage()
    cov["totals"]["uncovered"] = 2
    verdict, checks = cur.compare(cov)
    assert verdict == "blocked"
    check = by_name(checks)["totals:uncovered-agrees"]
    assert check.verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(cur.summary(ROOT))
    assert parsed["checks"] == 20
    assert parsed["uncovered"] == 4
    assert parsed["verdict"] == "ready"
