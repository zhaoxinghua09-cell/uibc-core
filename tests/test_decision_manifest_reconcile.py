"""The decision-vector manifest must join both ways with its on-disk trees."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import decision_manifest_reconcile as dm

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _manifest():
    return {"cases": [
        {"id": "01", "pkg": "cases/01/pkg",
         "expect": {"decision": "ALLOW", "exit": 0}},
        {"id": "02", "pkg": "cases/02/pkg", "overlay": "cases/02/revocation.json",
         "anchor": "cases/02/owner.pub", "expect": {"decision": "DENY", "exit": 2}},
    ]}


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return dm.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_manifest_is_ready():
    verdict, _ = dm.audit(ROOT, _manifest(), {"01", "02"})
    assert verdict == "ready"


def test_duplicate_case_id_is_named():
    manifest = _manifest()
    manifest["cases"][1]["id"] = "01"
    verdict, checks = dm.audit(ROOT, manifest, {"01", "02"})
    assert verdict == "blocked"
    assert by_name(checks)["cases:ids-unique"].verdict == "fail"


def test_missing_package_directory_is_named():
    manifest = _manifest()
    manifest["cases"][0]["pkg"] = "cases/99/pkg"
    verdict, checks = dm.audit(ROOT, manifest, {"01", "02"})
    assert verdict == "blocked"
    assert by_name(checks)["cases:pkg-directories-exist"].verdict == "fail"


def test_missing_sidecar_file_is_named():
    manifest = _manifest()
    manifest["cases"][1]["anchor"] = "cases/02/no-such.pub"
    verdict, checks = dm.audit(ROOT, manifest, {"01", "02"})
    assert verdict == "blocked"
    assert by_name(checks)["cases:sidecar-files-exist"].verdict == "fail"


def test_sidecar_outside_its_case_is_named():
    manifest = _manifest()
    manifest["cases"][0]["anchor"] = "cases/02/owner.pub"
    verdict, checks = dm.audit(ROOT, manifest, {"01", "02"})
    assert verdict == "blocked"
    assert by_name(checks)["cases:sidecar-belong-to-case"].verdict == "fail"


def test_unregistered_on_disk_directory_is_named():
    verdict, checks = dm.audit(ROOT, _manifest(), {"01", "02", "99"})
    assert verdict == "blocked"
    assert by_name(checks)["dirs:manifest-registered"].verdict == "fail"


def test_decision_exit_mismatch_is_named():
    manifest = _manifest()
    manifest["cases"][1]["expect"] = {"decision": "HOLD", "exit": 2}
    verdict, checks = dm.audit(ROOT, manifest, {"01", "02"})
    assert verdict == "blocked"
    assert by_name(checks)["expect:decision-exit-aligned"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(dm.summary(ROOT))
    assert parsed == {"cases": 7, "case_directories": 7, "sidecar_cases": 6,
                      "verdict": "ready"}
