"""Coverage ids and titles must agree with the evidence index."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import coverage_title_reconcile as ctr

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _sources() -> tuple[dict, dict[str, str]]:
    coverage = {
        "checks": [
            {"id": "S1", "title": "first check", "cases": ["11"], "oracle_cases": ["o1"]},
            {"id": "S2", "title": "second check", "cases": [], "oracle_cases": ["o1"]},
        ],
        "excluded": [{"id": "S0", "reason": "not a check"}],
    }
    index = {"S0": "guard fallback", "S1": "first check", "S2": "second check"}
    return coverage, index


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


def test_stray_coverage_id_is_named():
    coverage, index = _sources()
    coverage["checks"].append({"id": "S9", "title": "ghost"})
    verdict, checks = ctr.audit(ROOT, coverage, index)
    assert verdict == "blocked"
    assert by_name(checks)["rows:ids-join-index"].verdict == "fail"


def test_title_mismatch_is_named():
    coverage, index = _sources()
    coverage["checks"][0]["title"] = "renamed check"
    verdict, checks = ctr.audit(ROOT, coverage, index)
    assert verdict == "blocked"
    check = by_name(checks)["rows:titles-agree-index"]
    assert check.verdict == "fail" and "S1" in check.reason


def test_missing_non_excluded_index_row_is_named():
    coverage, index = _sources()
    coverage["checks"].pop(1)
    verdict, checks = ctr.audit(ROOT, coverage, index)
    assert verdict == "blocked"
    check = by_name(checks)["index:non-excluded-rows-joined"]
    assert check.verdict == "fail" and "S2" in check.reason


def test_stray_excluded_id_is_named():
    coverage, index = _sources()
    coverage["excluded"].append({"id": "S9", "reason": "ghost exclusion"})
    verdict, checks = ctr.audit(ROOT, coverage, index)
    assert verdict == "blocked"
    assert by_name(checks)["excluded:ids-join-index"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(ctr.summary(ROOT))
    assert parsed == {"checks": 20, "index_rows": 21, "excluded": 1, "verdict": "ready"}
