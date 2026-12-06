"""Each row's ok flag must agree with its verdict and reported/expected facts."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import row_ok_reconcile as okr
from uibc_core.answer_schema import run_envelope

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def real():
    return run_envelope(ROOT)


@pytest.fixture(scope="module")
def verdict_and_checks(real):
    return okr.audit(ROOT, real)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("rows:ids-joinable", "row:ok-boolean", "row:ok-agrees-facts"):
        assert name in by_name(checks)


def test_accepted_row_marked_not_ok_is_named(real):
    env = copy.deepcopy(real)
    row = next(r for r in env["rows"] if r["id"] == "01")
    row["ok"] = False
    verdict, checks = okr.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["row:ok-agrees-facts"]
    assert check.verdict == "fail"
    assert "01" in check.reason


def test_refused_row_marked_not_ok_is_named(real):
    env = copy.deepcopy(real)
    row = next(r for r in env["rows"] if r["id"] == "07")
    row["ok"] = False
    verdict, checks = okr.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["row:ok-agrees-facts"]
    assert check.verdict == "fail"
    assert "07" in check.reason


def test_non_boolean_ok_is_named(real):
    env = copy.deepcopy(real)
    row = next(r for r in env["rows"] if r["id"] == "01")
    row["ok"] = "yes"
    verdict, checks = okr.audit(ROOT, env)
    assert verdict == "blocked"
    assert by_name(checks)["row:ok-boolean"].verdict == "fail"


def test_stranger_id_is_named(real):
    env = copy.deepcopy(real)
    env["rows"].append({"id": "zz", "attack": "stranger", "expected": [], "reported": [],
                        "verdict": "FAIL", "note": "", "ok": False})
    verdict, checks = okr.audit(ROOT, env)
    assert verdict == "blocked"
    assert by_name(checks)["rows:ids-joinable"].verdict == "fail"


def test_summary_reports_rows(real):
    text = okr.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["rows"] == 58
