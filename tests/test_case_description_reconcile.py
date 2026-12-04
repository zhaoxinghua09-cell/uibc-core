"""Case descriptions must be present and match between manifest and rows."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import case_description_reconcile as dr
from uibc_core.answer_schema import run_envelope
from uibc_core.corpus_metamorphic import _manifest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def real():
    return run_envelope(ROOT)


@pytest.fixture(scope="module")
def verdict_and_checks(real):
    return dr.audit(ROOT, real)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("manifest:description-fields", "rows:ids-joinable",
                 "rows:attack-matches-manifest"):
        assert name in by_name(checks)


def test_blank_manifest_description_is_named(real):
    manifest = json.loads(json.dumps(_manifest(ROOT)))
    manifest["cases"][0]["why"] = "   "
    verdict, checks = dr.audit(ROOT, real, manifest)
    assert verdict == "blocked"
    check = by_name(checks)["manifest:description-fields"]
    assert check.verdict == "fail"
    assert manifest["cases"][0]["id"] in check.reason


def test_row_attack_mismatch_is_named(real):
    env = copy.deepcopy(real)
    row = next(r for r in env["rows"] if r["id"] == "01")
    row["attack"] = "a changed description"
    verdict, checks = dr.audit(ROOT, env)
    assert verdict == "blocked"
    check = by_name(checks)["rows:attack-matches-manifest"]
    assert check.verdict == "fail"
    assert "01" in check.reason


def test_stranger_id_is_named(real):
    env = copy.deepcopy(real)
    env["rows"].append({"id": "zz", "attack": "stranger", "expected": [], "reported": [],
                        "verdict": "FAIL", "note": "", "ok": False})
    verdict, checks = dr.audit(ROOT, env)
    assert verdict == "blocked"
    assert by_name(checks)["rows:ids-joinable"].verdict == "fail"


def test_summary_reports_rows(real):
    text = dr.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["rows"] == 58
