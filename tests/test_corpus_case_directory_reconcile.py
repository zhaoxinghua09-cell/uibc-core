"""The corpus manifest must join both ways with its case directories."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import corpus_case_directory_reconcile as cc

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _cases():
    return [
        {"id": "01", "path": "cases/01-first"},
        {"id": "02", "path": "cases/02-second"},
    ]


DIRS = {"01-first", "02-second"}


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return cc.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_set_is_ready():
    verdict, _ = cc.audit(ROOT, _cases(), DIRS)
    assert verdict == "ready"


def test_duplicate_case_id_is_named():
    cases = _cases()
    cases[1]["id"] = "01"
    verdict, checks = cc.audit(ROOT, cases, DIRS)
    assert verdict == "blocked"
    assert by_name(checks)["cases:ids-unique"].verdict == "fail"


def test_duplicate_path_is_named():
    cases = _cases()
    cases[1]["path"] = "cases/01-first"
    verdict, checks = cc.audit(ROOT, cases, DIRS)
    assert verdict == "blocked"
    assert by_name(checks)["cases:paths-unique"].verdict == "fail"


def test_missing_directory_is_named():
    cases = _cases()
    cases[0]["path"] = "cases/99-missing"
    verdict, checks = cc.audit(ROOT, cases, DIRS)
    assert verdict == "blocked"
    assert by_name(checks)["cases:directories-exist"].verdict == "fail"


def test_unregistered_directory_is_named():
    verdict, checks = cc.audit(ROOT, _cases(), DIRS | {"99-stray"})
    assert verdict == "blocked"
    assert by_name(checks)["dirs:manifest-registered"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(cc.summary(ROOT))
    assert parsed == {"cases": 58, "directories": 58, "verdict": "ready"}
