"""Coverage case/oracle lists must be clean before set audits matter."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import coverage_list_normalize as cln

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _coverage() -> dict:
    return {
        "checks": [
            {"id": "S1", "title": "covered", "cases": ["11"],
             "oracle_cases": ["oracle-s1"]},
            {"id": "S2", "title": "uncovered", "cases": [],
             "oracle_cases": ["oracle-s2"]},
        ],
        "uncovered": [
            {"id": "S2", "title": "uncovered", "reason": "outside package",
             "oracle_cases": ["oracle-s2"]},
        ],
        "also_covered_by_oracle": [
            {"id": "S2", "oracle_cases": ["oracle-s2"]},
        ],
        "totals": {"checks": 2, "uncovered": 1},
    }


@pytest.fixture(scope="module")
def verdict_and_checks():
    return cln.audit(ROOT)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_table_is_ready():
    verdict, _ = cln.audit(ROOT, _coverage())
    assert verdict == "ready"


def test_duplicate_main_case_is_named():
    cov = _coverage()
    cov["checks"][0]["cases"] = ["11", "11"]
    verdict, checks = cln.audit(ROOT, cov)
    assert verdict == "blocked"
    check = by_name(checks)["main:cases-shape"]
    assert check.verdict == "fail" and "S1" in check.reason


def test_empty_main_oracle_token_is_named():
    cov = _coverage()
    cov["checks"][0]["oracle_cases"] = [""]
    verdict, checks = cln.audit(ROOT, cov)
    assert verdict == "blocked"
    check = by_name(checks)["main:oracle-cases-shape"]
    assert check.verdict == "fail" and "S1" in check.reason


def test_duplicate_uncovered_oracle_case_is_named():
    cov = _coverage()
    cov["uncovered"][0]["oracle_cases"] = ["oracle-s2", "oracle-s2"]
    verdict, checks = cln.audit(ROOT, cov)
    assert verdict == "blocked"
    check = by_name(checks)["uncovered:oracle-cases-shape"]
    assert check.verdict == "fail" and "S2" in check.reason


def test_empty_also_oracle_token_is_named():
    cov = _coverage()
    cov["also_covered_by_oracle"][0]["oracle_cases"] = [" "]
    verdict, checks = cln.audit(ROOT, cov)
    assert verdict == "blocked"
    check = by_name(checks)["also:oracle-cases-shape"]
    assert check.verdict == "fail" and "S2" in check.reason


def test_summary_reports_real_counts():
    parsed = json.loads(cln.summary(ROOT))
    assert parsed["checks"] == 19
    assert parsed["cases"] == 57
    assert parsed["oracle_cases"] == 20
    assert parsed["verdict"] == "ready"
