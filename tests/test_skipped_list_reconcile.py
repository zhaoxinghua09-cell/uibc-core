"""The skipped-attack list must stay consistent with the exported cases."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import skipped_list_reconcile as sl

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


def _cases():
    return [
        {"id": "01", "attack": "the shipped package, untouched"},
        {"id": "02", "attack": "append one evidence file"},
    ]


def _skipped():
    return [
        {"attack": "use a status token outside the vocabulary",
         "reason": "no check fired; not exportable as a vector"},
        {"attack": "reverse the order of the evidence index",
         "reason": "no check fired; not exportable as a vector"},
    ]


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return sl.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_set_is_ready():
    verdict, _ = sl.audit(ROOT, _cases(), _skipped())
    assert verdict == "ready"


def test_blank_field_is_named():
    skipped = _skipped()
    skipped[1]["reason"] = "   "
    verdict, checks = sl.audit(ROOT, _cases(), skipped)
    assert verdict == "blocked"
    assert by_name(checks)["skipped:fields-nonempty"].verdict == "fail"


def test_duplicate_skipped_attack_is_named():
    skipped = _skipped()
    skipped[1]["attack"] = skipped[0]["attack"]
    verdict, checks = sl.audit(ROOT, _cases(), skipped)
    assert verdict == "blocked"
    assert by_name(checks)["skipped:attacks-unique"].verdict == "fail"


def test_case_overlap_is_named():
    skipped = _skipped()
    skipped[0]["attack"] = "the shipped package, untouched"
    verdict, checks = sl.audit(ROOT, _cases(), skipped)
    assert verdict == "blocked"
    assert by_name(checks)["skipped:no-case-overlap"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(sl.summary(ROOT))
    assert parsed == {"cases": 58, "skipped": 6, "verdict": "ready"}
