"""The decision manifest's what/why fields must be readable and ids unique."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import decision_description_reconcile as dd

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _cases():
    return [
        {"id": "01", "what": "correct package, no overlay",
         "why": "baseline: nothing is wrong"},
        {"id": "02", "what": "valid owner revocation",
         "why": "the overlay is the only reason to refuse"},
    ]


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return dd.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_set_is_ready():
    verdict, _ = dd.audit(ROOT, _cases())
    assert verdict == "ready"


def test_duplicate_id_is_named():
    cases = _cases()
    cases[1]["id"] = "01"
    verdict, checks = dd.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["cases:ids-unique"].verdict == "fail"


def test_blank_description_is_named():
    cases = _cases()
    cases[1]["why"] = "   "
    verdict, checks = dd.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["cases:description-fields"].verdict == "fail"


def test_summary_reports_real_count():
    parsed = json.loads(dd.summary(ROOT))
    assert parsed == {"cases": 7, "verdict": "ready"}
