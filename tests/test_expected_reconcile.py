"""Each row's expected checks must match the manifest, case by case."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import expected_reconcile as er
from uibc_core.answer_schema import run_envelope

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def real():
    return run_envelope(ROOT)


@pytest.fixture(scope="module")
def verdict_and_checks(real):
    return er.audit(ROOT, real)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("rows:ids-joinable", "expected:matches-manifest"):
        assert name in by_name(checks)


def test_dropped_expected_code_is_named(real):
    env = copy.deepcopy(real)
    row = next(r for r in env["rows"] if r["id"] == "07")
    row["expected"] = []
    verdict, checks = er.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["expected:matches-manifest"]
    assert check.verdict == "fail"
    assert "07" in check.reason
    assert "S4" in check.reason


def test_extra_expected_code_is_named(real):
    env = copy.deepcopy(real)
    row = next(r for r in env["rows"] if r["id"] == "07")
    row["expected"] = row["expected"] + ["S77"]
    verdict, checks = er.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["expected:matches-manifest"]
    assert check.verdict == "fail"
    assert "S77" in check.reason


def test_stranger_id_is_named(real):
    env = copy.deepcopy(real)
    env["rows"].append({"id": "zz", "expected": [], "reported": [], "verdict": "FAIL",
                        "note": "", "ok": False})
    verdict, checks = er.audit(ROOT, env)
    assert verdict == "blocked"
    assert by_name(checks)["rows:ids-joinable"].verdict == "fail"


def test_summary_reports_rows(real):
    text = er.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["rows"] == 58
