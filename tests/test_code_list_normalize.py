"""Reason-code lists must be unique nonempty strings before set reconciliation."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import code_list_normalize as cln
from uibc_core.corpus_metamorphic import _manifest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def envelope_for(rows):
    return {"rows": rows}


@pytest.fixture(scope="module")
def verdict_and_checks():
    return cln.audit(ROOT)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("manifest:expected-codes-shape", "rows:expected-codes-shape",
                 "rows:reported-codes-shape"):
        assert name in by_name(checks)


def test_manifest_duplicate_code_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "07")
    row["expected_checks"] = ["S4", "S4"]
    env = envelope_for([{"id": "07", "expected": ["S4"], "reported": []}])
    verdict, checks = cln.audit(ROOT, env, man)
    assert verdict == "blocked"
    check = by_name(checks)["manifest:expected-codes-shape"]
    assert check.verdict == "fail"
    assert "07" in check.reason and "duplicate" in check.reason


def test_row_expected_duplicate_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    env = envelope_for([{"id": "07", "expected": ["S4", "S4"], "reported": []}])
    verdict, checks = cln.audit(ROOT, env, man)
    assert verdict == "blocked"
    check = by_name(checks)["rows:expected-codes-shape"]
    assert check.verdict == "fail"
    assert "07" in check.reason and "duplicate" in check.reason


def test_row_reported_duplicate_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    env = envelope_for([{"id": "07", "expected": ["S4"], "reported": ["S4", "S4"]}])
    verdict, checks = cln.audit(ROOT, env, man)
    assert verdict == "blocked"
    check = by_name(checks)["rows:reported-codes-shape"]
    assert check.verdict == "fail"
    assert "07" in check.reason and "duplicate" in check.reason


def test_empty_code_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    env = envelope_for([{"id": "07", "expected": ["S4"], "reported": [""]}])
    verdict, checks = cln.audit(ROOT, env, man)
    assert verdict == "blocked"
    check = by_name(checks)["rows:reported-codes-shape"]
    assert check.verdict == "fail"
    assert "07" in check.reason


def test_summary_reports_rows():
    text = cln.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["rows"] == 58
