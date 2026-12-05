"""Oracle expected records must agree with grounds, index, and directories."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import oracle_expected_reconcile as oer

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _sources() -> tuple[dict, list[dict], dict[str, str], set[str]]:
    expected = {"cases": [
        {"case": "accept-clean", "kind": "reject-or-accept", "mode": "strict",
         "expected_verdict": "PASS", "expected_first_fail": None},
        {"case": "reject-bad", "kind": "reject-or-accept", "mode": "strict",
         "expected_verdict": "FAIL", "expected_first_fail": "S1"},
    ]}
    grounds = [{"case": "reject-bad", "check": "S1", "basis": "own_choice"}]
    index = {"S0": "guard", "S1": "first check"}
    dirs = {"accept-clean", "reject-bad"}
    return expected, grounds, index, dirs


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return oer.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_sources_are_ready():
    verdict, _ = oer.audit(ROOT, *_sources())
    assert verdict == "ready"


def test_duplicate_expected_case_id_is_named():
    expected, grounds, index, dirs = _sources()
    expected["cases"].append(dict(expected["cases"][0]))
    verdict, checks = oer.audit(ROOT, expected, grounds, index, dirs)
    assert verdict == "blocked"
    assert by_name(checks)["cases:ids-unique"].verdict == "fail"


def test_missing_oracle_directory_is_named():
    expected, grounds, index, dirs = _sources()
    expected["cases"][0]["case"] = "ghost-case"
    verdict, checks = oer.audit(ROOT, expected, grounds, index, dirs)
    assert verdict == "blocked"
    assert by_name(checks)["cases:ids-exist"].verdict == "fail"


def test_pass_case_with_first_fail_is_named():
    expected, grounds, index, dirs = _sources()
    expected["cases"][0]["expected_first_fail"] = "S1"
    verdict, checks = oer.audit(ROOT, expected, grounds, index, dirs)
    assert verdict == "blocked"
    assert by_name(checks)["pass:without-first-fail"].verdict == "fail"


def test_fail_case_missing_or_unknown_first_fail_is_named():
    expected, grounds, index, dirs = _sources()
    expected["cases"][1]["expected_first_fail"] = None
    verdict, checks = oer.audit(ROOT, expected, grounds, index, dirs)
    assert verdict == "blocked"
    assert by_name(checks)["fail:first-fail-present"].verdict == "fail"

    expected["cases"][1]["expected_first_fail"] = "S99"
    verdict, checks = oer.audit(ROOT, expected, grounds, index, dirs)
    assert by_name(checks)["first-fail:ids-known"].verdict == "fail"


def test_ground_outside_expected_and_check_mismatch_are_named():
    expected, grounds, index, dirs = _sources()
    grounds.append({"case": "ghost-ground", "check": "S1", "basis": "own_choice"})
    verdict, checks = oer.audit(ROOT, expected, grounds, index, dirs)
    assert verdict == "blocked"
    assert by_name(checks)["grounds:subset-expected"].verdict == "fail"

    grounds = [{"case": "reject-bad", "check": "S2", "basis": "own_choice"}]
    verdict, checks = oer.audit(ROOT, expected, grounds, index, dirs)
    assert by_name(checks)["grounds:first-fail-agree"].verdict == "fail"


def test_fail_case_without_ground_is_named():
    expected, grounds, index, dirs = _sources()
    expected["cases"].append({"case": "reject-missing", "kind": "reject-or-accept",
                              "mode": "strict", "expected_verdict": "FAIL",
                              "expected_first_fail": "S1"})
    dirs.add("reject-missing")
    verdict, checks = oer.audit(ROOT, expected, grounds, index, dirs)
    assert verdict == "blocked"
    assert by_name(checks)["fail:grounds-present"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(oer.summary(ROOT))
    assert parsed == {"accept": 10, "expected": 30, "grounds": 20,
                      "reject": 20, "verdict": "ready"}
