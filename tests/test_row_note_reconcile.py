"""Each row's diagnostic note must agree with its verdict and reported codes."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import row_note_reconcile as rnr
from uibc_core.corpus_metamorphic import _manifest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def envelope_for(rows):
    return {"rows": rows}


@pytest.fixture(scope="module")
def verdict_and_checks():
    return rnr.audit(ROOT)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("rows:ids-joinable", "row:note-string", "row:note-agrees-facts"):
        assert name in by_name(checks)


def test_accepted_row_with_note_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    next(c for c in man["cases"] if c["id"] == "01")
    env = envelope_for([{"id": "01", "verdict": "PASS", "reported": [], "expected": [], "note": "extra note"}])
    verdict, checks = rnr.audit(ROOT, env, man)
    assert verdict == "blocked"
    check = by_name(checks)["row:note-agrees-facts"]
    assert check.verdict == "fail"
    assert "01" in check.reason


def test_refused_unreasoned_missing_note_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "07")
    env = envelope_for([{"id": "07", "verdict": "FAIL", "reported": [],
                         "expected": row["expected_checks"], "note": ""}])
    verdict, checks = rnr.audit(ROOT, env, man)
    assert verdict == "blocked"
    check = by_name(checks)["row:note-agrees-facts"]
    assert check.verdict == "fail"
    assert "07" in check.reason
    assert "did not name" in check.reason


def test_non_refused_broken_wrong_note_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    row = next(c for c in man["cases"] if c["id"] == "07")
    env = envelope_for([{"id": "07", "verdict": "PASS", "reported": ["S4"],
                         "expected": row["expected_checks"], "note": ""}])
    verdict, checks = rnr.audit(ROOT, env, man)
    assert verdict == "blocked"
    check = by_name(checks)["row:note-agrees-facts"]
    assert check.verdict == "fail"
    assert "07" in check.reason
    assert "did not refuse" in check.reason


def test_non_string_note_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    env = envelope_for([{"id": "01", "verdict": "PASS", "reported": [], "expected": [], "note": None}])
    verdict, checks = rnr.audit(ROOT, env, man)
    assert verdict == "blocked"
    assert by_name(checks)["row:note-string"].verdict == "fail"


def test_stranger_id_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    env = envelope_for([{"id": "99", "verdict": "PASS", "reported": [], "expected": [], "note": ""}])
    verdict, checks = rnr.audit(ROOT, env, man)
    assert verdict == "blocked"
    assert by_name(checks)["rows:ids-joinable"].verdict == "fail"


def test_summary_reports_rows():
    text = rnr.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["rows"] == 58
