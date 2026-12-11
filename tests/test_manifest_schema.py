"""The manifest must be legible before it decides what is judged."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import manifest_schema as ms
from uibc_core.corpus_metamorphic import _manifest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def verdict_and_checks():
    return ms.audit(ROOT)


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("cases:present", "ids:unique", "ids:nonempty", "ids:well-formed",
                  "paths:unique", "paths:under-cases", "paths:exist", "verdicts:allowed",
                  "checks:known", "digest:shape"):
        assert name in by_name(checks)


def test_duplicate_id_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    man["cases"][2]["id"] = man["cases"][0]["id"]
    verdict, checks = ms.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["ids:unique"]
    assert check.verdict == "fail"
    assert man["cases"][0]["id"] in check.reason


def test_bad_verdict_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    man["cases"][1]["expected_result"] = "MAYBE"
    verdict, checks = ms.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["verdicts:allowed"]
    assert check.verdict == "fail"
    assert "02" in check.reason


def test_missing_directory_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    man["cases"][0]["path"] = "cases/00-gone"
    verdict, checks = ms.audit(ROOT, man)
    assert verdict == "blocked"
    assert by_name(checks)["paths:exist"].verdict == "fail"


def test_off_tree_path_is_rejected():
    man = copy.deepcopy(_manifest(ROOT))
    man["cases"][0]["path"] = "../outside/01"
    verdict, checks = ms.audit(ROOT, man)
    assert verdict == "blocked"
    assert by_name(checks)["paths:under-cases"].verdict == "fail"


def test_unknown_check_code_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    man["cases"][0]["expected_checks"] = ["S77"]
    verdict, checks = ms.audit(ROOT, man)
    assert verdict == "blocked"
    check = by_name(checks)["checks:known"]
    assert check.verdict == "fail"
    assert "S77" in check.reason


def test_bad_digest_shape_is_named():
    man = copy.deepcopy(_manifest(ROOT))
    man["cases"][0]["sha256"] = "abc"
    verdict, checks = ms.audit(ROOT, man)
    assert verdict == "blocked"
    assert by_name(checks)["digest:shape"].verdict == "fail"


def test_summary_reports_counts():
    text = ms.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["cases"] == 58
    assert parsed["declared_checks"] == 20
