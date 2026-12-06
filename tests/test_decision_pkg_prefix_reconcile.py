"""Decision package-directory prefixes must lock to their case ids."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import decision_pkg_prefix_reconcile as dp

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _cases():
    return [
        {"id": "01", "pkg": "cases/01/pkg"},
        {"id": "02", "pkg": "cases/02-revoked/pkg"},
    ]


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return dp.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_set_is_ready():
    verdict, _ = dp.compare(_cases())
    assert verdict == "ready"


def test_wrong_directory_is_named():
    cases = _cases()
    cases[1]["pkg"] = "cases/01/pkg"
    verdict, checks = dp.compare(cases)
    assert verdict == "blocked"
    assert by_name(checks)["pkg:prefix-matches-id"].verdict == "fail"


def test_bad_shape_is_named():
    cases = _cases()
    cases[0]["pkg"] = "other/01/pkg"
    verdict, checks = dp.compare(cases)
    assert verdict == "blocked"
    assert by_name(checks)["pkg:shape"].verdict == "fail"


def test_summary_reports_real_count():
    parsed = json.loads(dp.summary(ROOT))
    assert parsed == {"cases": 7, "verdict": "ready"}
