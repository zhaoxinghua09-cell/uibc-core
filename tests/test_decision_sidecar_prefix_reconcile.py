"""Decision sidecar paths must lock to their case ids."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import decision_sidecar_prefix_reconcile as ds

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _cases():
    return [
        {"id": "01", "overlay": None, "anchor": None},
        {"id": "02", "overlay": "cases/02/revocation.json",
         "anchor": "cases/02/owner.pub"},
        {"id": "03", "overlay": "cases/03/revocation.json"},
    ]


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return ds.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_set_is_ready():
    verdict, _ = ds.compare(_cases())
    assert verdict == "ready"


def test_wrong_directory_is_named():
    cases = _cases()
    cases[1]["anchor"] = "cases/01/owner.pub"
    verdict, checks = ds.compare(cases)
    assert verdict == "blocked"
    assert by_name(checks)["sidecar:prefix-matches-id"].verdict == "fail"


def test_bad_shape_is_named():
    cases = _cases()
    cases[2]["overlay"] = "other/03/revocation.json"
    verdict, checks = ds.compare(cases)
    assert verdict == "blocked"
    assert by_name(checks)["sidecar:shape"].verdict == "fail"


def test_summary_reports_real_count():
    parsed = json.loads(ds.summary(ROOT))
    assert parsed["verdict"] == "ready"
    assert parsed["cases"] == 7
