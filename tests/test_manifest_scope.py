"""The manifest decides what is judged: no stray package in, no missing package quietly out."""

from __future__ import annotations

import copy
import pathlib

import pytest

from uibc_core import manifest_scope as ms
from uibc_core.corpus_metamorphic import _manifest

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def verdict_and_checks():
    return ms.audit(ROOT)


def by_name(checks):
    return {c.name: c for c in checks}


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_four_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("rows:no-strangers", "answers:unchanged",
                 "control:unlisted-would-be-judged", "control:stranger-seen",
                 "absent:not-silent"):
        assert name in by_name(checks)


def test_compare_catches_an_extra_row():
    base = [{"id": "01", "verdict": "PASS", "reported": []}]
    smuggled = base + [{"id": "zz", "verdict": "FAIL", "reported": ["S4"]}]
    verdict, checks = ms.compare(base, smuggled)
    assert verdict == "blocked"
    assert by_name(checks)["rows:no-strangers"].verdict == "fail"


def test_compare_catches_a_moved_answer():
    base = [{"id": "01", "verdict": "PASS", "reported": []},
            {"id": "02", "verdict": "FAIL", "reported": ["S4"]}]
    moved = [{"id": "01", "verdict": "PASS", "reported": []},
             {"id": "02", "verdict": "PASS", "reported": []}]
    verdict, checks = ms.compare(base, moved)
    assert verdict == "blocked"
    assert by_name(checks)["answers:unchanged"].verdict == "fail"


def test_compare_catches_a_lost_row():
    base = [{"id": "01", "verdict": "PASS", "reported": []},
            {"id": "02", "verdict": "FAIL", "reported": ["S4"]}]
    verdict, checks = ms.compare(base, base[:1])
    assert verdict == "blocked"
    assert by_name(checks)["rows:no-strangers"].verdict == "fail"


def test_stranger_run_matches_the_committed_run():
    manifest = _manifest(ROOT)
    donor = next(c for c in manifest["cases"] if c["expected_result"] == "FAIL")
    name = donor["path"].rsplit("/", 1)[-1]
    clean = ms.run_with_stranger(ROOT, manifest)
    dirty = ms.run_with_stranger(ROOT, manifest, name)
    assert len(clean) == len(dirty) == len(manifest["cases"])
    assert ms._rows(clean) == ms._rows(dirty)


def test_registered_stranger_is_actually_judged():
    manifest = _manifest(ROOT)
    donor = next(c for c in manifest["cases"] if c["expected_result"] == "FAIL")
    name = donor["path"].rsplit("/", 1)[-1]
    listed = copy.deepcopy(manifest)
    entry = copy.deepcopy(donor)
    entry["id"] = ms.STRANGER_ID
    entry["path"] = "cases/" + ms.STRANGER
    listed["cases"] = list(manifest["cases"]) + [entry]
    rows = ms._rows(ms.run_with_stranger(ROOT, listed, name))
    assert ms.STRANGER_ID in rows
    assert rows[ms.STRANGER_ID] == rows[donor["id"]]


def test_absent_case_is_not_silent():
    manifest = _manifest(ROOT)
    check = ms.absent_check(ROOT, manifest)
    assert check.verdict == "pass"
    assert "stops the run" in check.reason


def test_absent_check_would_notice_a_silent_skip(monkeypatch):
    """A run that returns 57 clean rows must fail the check, not pass it."""
    manifest = _manifest(ROOT)
    short = [{"id": c["id"], "verdict": "PASS", "reported": []}
             for c in manifest["cases"][1:]]
    monkeypatch.setattr(ms, "_run_or_raise", lambda *a, **k: {"rows": short, "error": None})
    check = ms.absent_check(ROOT, manifest)
    assert check.verdict == "fail"
    assert "skipped" in check.reason


def test_summary_states_scope():
    text = ms.summary(ROOT)
    assert '"stranger_registered": false' in text
    assert '"cases": 58' in text
