"""Oracle README prose must stay aligned with the expected corpus."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import oracle_readme_reconcile as orr

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _sources():
    expected = [
        {"case": "accept-case", "kind": "accept"},
        {"case": "reject-case", "kind": "reject"},
        {"case": "flexible-case", "kind": "reject-or-accept"},
    ]
    readme = (
        "3 cases, each a complete submission package.\n\n"
        "`kind` is `accept`, `reject`, or `reject-or-accept`.\n"
    )
    return expected, readme


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return orr.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_sources_are_ready():
    expected, readme = _sources()
    verdict, _ = orr.audit(ROOT, expected, readme)
    assert verdict == "ready"


def test_wrong_case_count_is_named():
    expected, readme = _sources()
    readme = readme.replace("3 cases", "4 cases")
    verdict, checks = orr.audit(ROOT, expected, readme)
    assert verdict == "blocked"
    assert by_name(checks)["readme:cases-count-accurate"].verdict == "fail"


def test_missing_kind_documentation_is_named():
    expected, readme = _sources()
    readme = readme.replace("or `reject-or-accept`", "")
    verdict, checks = orr.audit(ROOT, expected, readme)
    assert verdict == "blocked"
    assert by_name(checks)["readme:kinds-documented"].verdict == "fail"


def test_missing_case_count_is_named():
    expected, readme = _sources()
    readme = readme.replace("3 cases", "several cases")
    verdict, checks = orr.audit(ROOT, expected, readme)
    assert verdict == "blocked"
    assert by_name(checks)["readme:cases-count-accurate"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(orr.summary(ROOT))
    assert parsed == {
        "expected": 30,
        "kinds": ["accept", "reject", "reject-or-accept"],
        "verdict": "ready",
    }
