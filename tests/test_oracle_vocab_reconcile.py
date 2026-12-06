"""Oracle kind, mode, and verdict labels must stay in vocabulary and agree."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import oracle_vocab_reconcile as ovr

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _sources() -> list[dict]:
    return [
        {"case": "accept-case", "kind": "accept", "mode": "strict",
         "expected_verdict": "PASS", "expected_first_fail": None},
        {"case": "reject-case", "kind": "reject", "mode": "open",
         "expected_verdict": "FAIL", "expected_first_fail": "S1"},
        {"case": "flexible-pass", "kind": "reject-or-accept", "mode": "strict",
         "expected_verdict": "PASS", "expected_first_fail": None},
        {"case": "flexible-fail", "kind": "reject-or-accept", "mode": "open",
         "expected_verdict": "FAIL", "expected_first_fail": "S2"},
    ]


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return ovr.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_sources_are_ready():
    verdict, _ = ovr.audit(ROOT, _sources())
    assert verdict == "ready"


def test_unknown_kind_mode_verdict_are_named():
    cases = _sources()
    cases[0]["kind"] = "maybe"
    cases[1]["mode"] = "closed"
    cases[2]["expected_verdict"] = "INCONCLUSIVE"
    verdict, checks = ovr.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["kind:vocabulary"].verdict == "fail"
    assert by_name(checks)["mode:vocabulary"].verdict == "fail"
    assert by_name(checks)["verdict:vocabulary"].verdict == "fail"


def test_accept_kind_mismatch_is_named():
    cases = _sources()
    cases[0]["expected_verdict"] = "FAIL"
    cases[0]["expected_first_fail"] = "S1"
    verdict, checks = ovr.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["kind:verdict-alignment"].verdict == "fail"


def test_reject_kind_mismatch_is_named():
    cases = _sources()
    cases[1]["expected_verdict"] = "PASS"
    cases[1]["expected_first_fail"] = None
    verdict, checks = ovr.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["kind:verdict-alignment"].verdict == "fail"


def test_verdict_fail_field_consistency_is_named():
    cases = _sources()
    cases[0]["expected_first_fail"] = "S1"
    cases[1]["expected_first_fail"] = None
    verdict, checks = ovr.audit(ROOT, cases)
    assert verdict == "blocked"
    assert by_name(checks)["verdict:fail-field-consistency"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(ovr.summary(ROOT))
    assert parsed == {"accept": 9, "cases": 30, "reject": 15,
                      "reject_or_accept": 6, "verdict": "ready"}
