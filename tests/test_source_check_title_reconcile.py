"""Verifier-declared checks must join and match the evidence index."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import source_check_title_reconcile as sct

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _sources():
    declared = {"S1": "package structure", "S2": "identity consistency"}
    index = {"S1": "package structure", "S2": "identity consistency"}
    return declared, index


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return sct.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_sources_are_ready():
    declared, index = _sources()
    verdict, _ = sct.audit(ROOT, declared, index)
    assert verdict == "ready"


def test_source_only_check_is_named():
    declared, index = _sources()
    declared["S99"] = "unknown check"
    verdict, checks = sct.audit(ROOT, declared, index)
    assert verdict == "blocked"
    assert by_name(checks)["source:ids-join-index"].verdict == "fail"


def test_index_only_check_is_named():
    declared, index = _sources()
    index["S99"] = "index-only check"
    verdict, checks = sct.audit(ROOT, declared, index)
    assert verdict == "blocked"
    assert by_name(checks)["index:source-joined"].verdict == "fail"


def test_title_mismatch_is_named():
    declared, index = _sources()
    index["S2"] = "identity record"
    verdict, checks = sct.audit(ROOT, declared, index)
    assert verdict == "blocked"
    assert by_name(checks)["source:titles-agree-index"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(sct.summary(ROOT))
    assert parsed == {"index_rows": 21, "source_checks": 21, "verdict": "ready"}
