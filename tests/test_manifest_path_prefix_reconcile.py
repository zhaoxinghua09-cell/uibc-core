"""Manifest ids and case-directory prefixes must join."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import manifest_path_prefix_reconcile as mpr
from uibc_core.corpus_metamorphic import _manifest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def verdict_and_checks():
    return mpr.audit(ROOT)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_prefix_check_present(verdict_and_checks):
    _, checks = verdict_and_checks
    assert "paths:prefix-matches-id" in by_name(checks)


def test_mismatched_directory_is_named():
    manifest = copy.deepcopy(_manifest(ROOT))
    case = next(c for c in manifest["cases"] if c["id"] == "07")
    case["path"] = "cases/06-a-package-with-one-more-declared-evidence-file"
    verdict, checks = mpr.audit(ROOT, manifest)
    assert verdict == "blocked"
    check = by_name(checks)["paths:prefix-matches-id"]
    assert check.verdict == "fail"
    assert "07" in check.reason and "06-" in check.reason


def test_directory_without_dash_is_named():
    manifest = copy.deepcopy(_manifest(ROOT))
    case = next(c for c in manifest["cases"] if c["id"] == "07")
    case["path"] = "cases/07package"
    verdict, checks = mpr.audit(ROOT, manifest)
    assert verdict == "blocked"
    check = by_name(checks)["paths:prefix-matches-id"]
    assert check.verdict == "fail"
    assert "07" in check.reason


def test_summary_reports_case_count():
    parsed = json.loads(mpr.summary(ROOT))
    assert parsed["cases"] == 58
    assert parsed["verdict"] == "ready"
