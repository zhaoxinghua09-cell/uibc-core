"""Manifest prose expectation must agree with its accept/refuse side."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import manifest_expectation_reconcile as mer
from uibc_core.corpus_metamorphic import _manifest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def verdict_and_checks():
    return mer.audit(ROOT)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("manifest:expectation-nonempty", "manifest:expectation-direction"):
        assert name in by_name(checks)


def test_accepted_case_with_refusal_label_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "01")
    row["expectation"] = "FAIL"
    verdict, checks = mer.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["manifest:expectation-direction"]
    assert check.verdict == "fail"
    assert "01" in check.reason and "FAIL" in check.reason


def test_refused_case_with_accepted_label_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "07")
    row["expectation"] = "must be accepted"
    verdict, checks = mer.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["manifest:expectation-direction"]
    assert check.verdict == "fail"
    assert "07" in check.reason and "must be accepted" in check.reason


def test_blank_expectation_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "07")
    row["expectation"] = "   "
    verdict, checks = mer.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["manifest:expectation-nonempty"]
    assert check.verdict == "fail"
    assert "07" in check.reason


def test_outside_refusal_label_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "07")
    row["expectation"] = "must be rejected"
    verdict, checks = mer.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["manifest:expectation-direction"]
    assert check.verdict == "fail"
    assert "07" in check.reason and "must be rejected" in check.reason


def test_summary_reports_cases():
    text = mer.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["cases"] == 58
