"""Basis registry keys must join both ways with declared verifier checks."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import basis_registry_reconcile as br

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _sets():
    return {"S1": "package structure", "S2": "identity consistency"}, {
        "S1": {"class": "none"}, "S2": {"class": "direct"}}


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return br.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_registry_is_ready():
    declared, basis = _sets()
    verdict, _ = br.audit(ROOT, declared, basis)
    assert verdict == "ready"


def test_stray_basis_id_is_named():
    declared, basis = _sets()
    basis["S99"] = {"class": "none"}
    verdict, checks = br.audit(ROOT, declared, basis)
    assert verdict == "blocked"
    assert by_name(checks)["basis:ids-join-declared"].verdict == "fail"


def test_missing_basis_entry_is_named():
    declared, basis = _sets()
    del basis["S2"]
    verdict, checks = br.audit(ROOT, declared, basis)
    assert verdict == "blocked"
    assert by_name(checks)["declared:basis-registered"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(br.summary(ROOT))
    assert parsed == {"basis_entries": 20, "declared_checks": 20, "verdict": "ready"}
