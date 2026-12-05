"""The oracle key registry must stay joined to expected cases."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import oracle_keys_reconcile as okr

ROOT = pathlib.Path(__file__).resolve().parents[1]
A = "a" * 64
B = "b" * 64


def by_name(checks):
    return {c.name: c for c in checks}


def _sources() -> tuple[list[dict], dict[str, str]]:
    expected = [
        {"case": "clean-case", "expected_verdict": "PASS", "expected_first_fail": None},
        {"case": "bad-case", "expected_verdict": "FAIL", "expected_first_fail": "S1"},
    ]
    keys = {"clean-case": A, "bad-case": B}
    return expected, keys


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return okr.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_sources_are_ready():
    verdict, _ = okr.audit(ROOT, *_sources())
    assert verdict == "ready"


def test_missing_and_unknown_key_cases_are_named():
    expected, keys = _sources()
    expected.append({"case": "without-key", "expected_verdict": "FAIL"})
    verdict, checks = okr.audit(ROOT, expected, keys)
    assert verdict == "blocked"
    assert by_name(checks)["keys:cases-match-expected"].verdict == "fail"

    expected, keys = _sources()
    keys["ghost-key"] = B
    verdict, checks = okr.audit(ROOT, expected, keys)
    assert by_name(checks)["keys:cases-match-expected"].verdict == "fail"


def test_bad_key_shape_is_named():
    expected, keys = _sources()
    keys["clean-case"] = "ABC"
    verdict, checks = okr.audit(ROOT, expected, keys)
    assert verdict == "blocked"
    assert by_name(checks)["keys:hex-shape"].verdict == "fail"

    keys["clean-case"] = "A" * 64
    verdict, checks = okr.audit(ROOT, expected, keys)
    assert by_name(checks)["keys:hex-shape"].verdict == "fail"


def test_shared_key_is_named():
    expected, keys = _sources()
    keys["bad-case"] = A
    verdict, checks = okr.audit(ROOT, expected, keys)
    assert verdict == "blocked"
    assert by_name(checks)["keys:unique"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(okr.summary(ROOT))
    assert parsed == {"expected": 30, "keys": 30, "verdict": "ready"}
