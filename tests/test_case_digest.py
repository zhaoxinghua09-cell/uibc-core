"""Each case digest must recompute from its on-disk bytes and match the manifest."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import case_digest as cd
from uibc_core.corpus_metamorphic import _manifest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def manifest():
    return _manifest(ROOT)


@pytest.fixture(scope="module")
def verdict_and_checks(manifest):
    return cd.audit(ROOT, manifest)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("digest:present", "digest:matches-bytes"):
        assert name in by_name(checks)


def test_forged_digest_is_named(manifest):
    forged = json.loads(json.dumps(manifest))
    forged["cases"][0]["sha256"] = "0" * 64
    verdict, checks = cd.audit(ROOT, forged)
    assert verdict == "blocked"
    check = by_name(checks)["digest:matches-bytes"]
    assert check.verdict == "fail"
    assert forged["cases"][0]["id"] in check.reason


def test_missing_digest_is_named(manifest):
    forged = json.loads(json.dumps(manifest))
    forged["cases"][0]["sha256"] = ""
    verdict, checks = cd.audit(ROOT, forged)
    assert verdict == "blocked"
    assert by_name(checks)["digest:present"].verdict == "fail"


def test_byte_move_changes_digest(tmp_path):
    pkg = tmp_path / "case"
    pkg.mkdir()
    (pkg / "a.json").write_text('{"v": 1}\n', encoding="utf-8")
    first = cd.case_digest(pkg)
    (pkg / "a.json").write_text('{"v": 2}\n', encoding="utf-8")
    assert cd.case_digest(pkg) != first


def test_summary_reports_cases(manifest):
    text = cd.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["cases"] == 58
