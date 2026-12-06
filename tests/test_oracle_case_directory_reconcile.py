"""Oracle expected records and directories must join in both directions."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import oracle_case_directory_reconcile as ocd

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _registry():
    return [{"case": "oracle-a"}, {"case": "oracle-b"}]


def _dirs():
    return {"oracle-a", "oracle-b"}


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return ocd.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_registry_is_ready():
    verdict, _ = ocd.audit(ROOT, _registry(), _dirs())
    assert verdict == "ready"


def test_missing_directory_is_named():
    expected = _registry()
    verdict, checks = ocd.audit(ROOT, expected, {"oracle-a"})
    assert verdict == "blocked"
    assert by_name(checks)["cases:expected-join-directories"].verdict == "fail"


def test_stray_directory_is_named():
    expected = _registry()
    verdict, checks = ocd.audit(ROOT, expected, _dirs() | {"oracle-stray"})
    assert verdict == "blocked"
    assert by_name(checks)["dirs:expected-joined"].verdict == "fail"


def test_duplicate_expected_id_is_named():
    expected = _registry() + [{"case": "oracle-a"}]
    verdict, checks = ocd.audit(ROOT, expected, _dirs())
    assert verdict == "blocked"
    assert by_name(checks)["cases:ids-unique"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(ocd.summary(ROOT))
    assert parsed == {"expected": 30, "directories": 30, "verdict": "ready"}
