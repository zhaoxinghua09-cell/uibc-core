"""The manifest accept/refuse declaration must agree with its checks and verdict."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import manifest_expect_reconcile as mer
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
    for name in ("manifest:expect-vocabulary", "manifest:expect-agrees-checks",
                 "manifest:expect-agrees-result"):
        assert name in by_name(checks)


def test_accept_with_expected_checks_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "01")
    row["expected_checks"] = ["S4"]
    verdict, checks = mer.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["manifest:expect-agrees-checks"]
    assert check.verdict == "fail"
    assert "01" in check.reason


def test_refuse_without_expected_checks_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "07")
    row["expected_checks"] = []
    verdict, checks = mer.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["manifest:expect-agrees-checks"]
    assert check.verdict == "fail"
    assert "07" in check.reason


def test_accept_marked_fail_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "01")
    row["expected_result"] = "FAIL"
    verdict, checks = mer.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["manifest:expect-agrees-result"]
    assert check.verdict == "fail"
    assert "01" in check.reason


def test_bad_expect_value_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "07")
    row["expect"] = "maybe"
    verdict, checks = mer.audit(ROOT, man)
    assert verdict == "blocked"
    assert by_name(checks)["manifest:expect-vocabulary"].verdict == "fail"


def test_summary_reports_rows():
    text = mer.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["cases"] == 58
