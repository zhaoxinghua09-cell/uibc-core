"""Coverage table cases must match the manifest's expected-check declarations."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import coverage_manifest_reconcile as cmr
from uibc_core.corpus_metamorphic import _manifest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def verdict_and_checks():
    return cmr.audit(ROOT)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("table:cases-joinable", "table:cases-match-manifest",
                 "totals:cases-agrees"):
        assert name in by_name(checks)


def test_stranger_case_in_coverage_table_is_named():
    manifest = copy.deepcopy(_manifest(ROOT))
    coverage = copy.deepcopy(cmr._coverage(ROOT))
    coverage["checks"][0]["cases"].append("99")
    verdict, checks = cmr.audit(ROOT, manifest, coverage)
    assert verdict == "blocked"
    check = by_name(checks)["table:cases-joinable"]
    assert check.verdict == "fail"
    assert "99" in check.reason


def test_missing_table_case_is_named():
    manifest = copy.deepcopy(_manifest(ROOT))
    coverage = copy.deepcopy(cmr._coverage(ROOT))
    row = next(r for r in coverage["checks"] if r["id"] == "S4")
    row["cases"].remove("07")
    verdict, checks = cmr.audit(ROOT, manifest, coverage)
    assert verdict == "blocked"
    check = by_name(checks)["table:cases-match-manifest"]
    assert check.verdict == "fail"
    assert "S4" in check.reason and "07" in check.reason


def test_extra_table_case_is_named():
    manifest = copy.deepcopy(_manifest(ROOT))
    coverage = copy.deepcopy(cmr._coverage(ROOT))
    row = next(r for r in coverage["checks"] if r["id"] == "S2")
    row["cases"].append("07")
    verdict, checks = cmr.audit(ROOT, manifest, coverage)
    assert verdict == "blocked"
    check = by_name(checks)["table:cases-match-manifest"]
    assert check.verdict == "fail"
    assert "S2" in check.reason and "07" in check.reason


def test_case_total_drift_is_named():
    manifest = copy.deepcopy(_manifest(ROOT))
    coverage = copy.deepcopy(cmr._coverage(ROOT))
    coverage["totals"]["cases"] = len(manifest["cases"]) + 1
    verdict, checks = cmr.audit(ROOT, manifest, coverage)
    assert verdict == "blocked"
    check = by_name(checks)["totals:cases-agrees"]
    assert check.verdict == "fail"


def test_summary_reports_cases_and_declared_checks():
    parsed = json.loads(cmr.summary(ROOT))
    assert parsed["cases"] == 58
    assert parsed["declared_checks"] == 16
