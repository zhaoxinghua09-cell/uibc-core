"""The runner's JSON envelope must be well formed and agree with itself."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import answer_schema as ans

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def real():
    return ans.run_envelope(ROOT)


@pytest.fixture(scope="module")
def verdict_and_checks(real):
    return ans.audit(ROOT, real)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("envelope:keys", "rows:ids-unique", "rows:cover-manifest",
                  "rows:verdict-vocabulary", "rows:reported-declared", "counts:refused-agrees",
                  "counts:passed-agrees", "row:fields"):
        assert name in by_name(checks)


def test_duplicate_row_id_is_named(real):
    env = copy.deepcopy(real)
    env["rows"].append(dict(env["rows"][0]))
    verdict, checks = ans.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["rows:ids-unique"]
    assert check.verdict == "fail"
    assert env["rows"][0]["id"] in check.reason


def test_stranger_row_is_named(real):
    env = copy.deepcopy(real)
    env["rows"].append({"id": "zz", "verdict": "FAIL", "reported": [], "expected": [],
                        "note": "", "ok": True})
    verdict, checks = ans.audit(ROOT, env)
    assert verdict == "blocked"
    assert by_name(checks)["rows:cover-manifest"].verdict == "fail"


def test_bad_verdict_is_named(real):
    env = copy.deepcopy(real)
    env["rows"][0]["verdict"] = "MAYBE"
    verdict, checks = ans.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["rows:verdict-vocabulary"]
    assert check.verdict == "fail"
    assert env["rows"][0]["id"] in check.reason


def test_refused_count_mismatch_is_named(real):
    env = copy.deepcopy(real)
    env["refused"] = 0
    verdict, checks = ans.audit(ROOT, env)
    assert verdict == "blocked"
    assert by_name(checks)["counts:refused-agrees"].verdict == "fail"


def test_unknown_reported_code_is_named(real):
    env = copy.deepcopy(real)
    env["rows"][0]["reported"] = ["S77"]
    verdict, checks = ans.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["rows:reported-declared"]
    assert check.verdict == "fail"
    assert "S77" in check.reason


def test_missing_row_is_named(real):
    env = copy.deepcopy(real)
    removed = env["rows"].pop()
    verdict, checks = ans.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["rows:cover-manifest"]
    assert check.verdict == "fail"
    assert removed["id"] in check.reason


def test_summary_reports_rows(real):
    text = ans.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["rows"] == 58
    assert parsed["refused"] == 52
