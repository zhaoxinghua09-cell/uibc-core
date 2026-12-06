"""Each row's local refused flag must agree with its own verdict."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import refused_flag_reconcile as rr
from uibc_core.answer_schema import run_envelope

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def real():
    return run_envelope(ROOT)


@pytest.fixture(scope="module")
def verdict_and_checks(real):
    return rr.audit(ROOT, real)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("row:refused-boolean", "row:refused-agrees-verdict"):
        assert name in by_name(checks)


def test_non_fail_marked_refused_is_named(real):
    env = copy.deepcopy(real)
    row = next(r for r in env["rows"] if r["id"] == "01")
    row["refused"] = True
    verdict, checks = rr.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["row:refused-agrees-verdict"]
    assert check.verdict == "fail"
    assert "01" in check.reason


def test_fail_marked_unrefused_is_named(real):
    env = copy.deepcopy(real)
    row = next(r for r in env["rows"] if r["id"] == "07")
    row["refused"] = False
    verdict, checks = rr.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["row:refused-agrees-verdict"]
    assert check.verdict == "fail"
    assert "07" in check.reason


def test_non_boolean_refused_is_named(real):
    env = copy.deepcopy(real)
    row = next(r for r in env["rows"] if r["id"] == "01")
    row["refused"] = "yes"
    verdict, checks = rr.audit(ROOT, env)
    assert verdict == "blocked"
    assert by_name(checks)["row:refused-boolean"].verdict == "fail"


def test_summary_reports_rows(real):
    text = rr.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["rows"] == 58
