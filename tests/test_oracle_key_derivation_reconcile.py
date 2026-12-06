"""Oracle synthetic keys must follow the fixed name-derived digest rule."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import oracle_key_derivation_reconcile as okd

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _sources():
    expected = [{"case": "case-a"}, {"case": "case-b"}]
    keys = {
        "case-a": okd.derived_key("case-a"),
        "case-b": okd.derived_key("case-b"),
    }
    return expected, keys


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return okd.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_sources_are_ready():
    expected, keys = _sources()
    verdict, _ = okd.audit(ROOT, expected, keys)
    assert verdict == "ready"


def test_missing_registration_is_named():
    expected, keys = _sources()
    del keys["case-b"]
    verdict, checks = okd.audit(ROOT, expected, keys)
    assert verdict == "blocked"
    assert by_name(checks)["keys:cases-registered"].verdict == "fail"


def test_tampered_key_is_named():
    expected, keys = _sources()
    keys["case-a"] = "0" * 64
    verdict, checks = okd.audit(ROOT, expected, keys)
    assert verdict == "blocked"
    assert by_name(checks)["keys:derived-from-case-name"].verdict == "fail"


def test_derived_key_uses_fixed_prefix_and_name():
    import hashlib
    want = hashlib.sha256(b"uibc-oracle-key/case-a").hexdigest()
    assert okd.derived_key("case-a") == want


def test_summary_reports_real_counts():
    parsed = json.loads(okd.summary(ROOT))
    assert parsed == {"expected": 30, "keys": 30, "verdict": "ready"}
