"""Tests for the fairness layer: each one is a way a board could cheat.

The gate exists to refuse, so the tests here mostly assert refusal.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

from uibc_core.fairness import (
    conflict_gaps,
    dispute_gaps,
    duplicate_evidence,
    errata_count,
    mixed_groups,
    neutrality_hits,
    rule_gaps,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def _board(**over):
    board = {
        "id": "b1",
        "test_version": "v1",
        "dimensions": [{"name": "d1", "weight": 0.5, "rule": "0-2"}, {"name": "d2", "weight": 0.5, "rule": "0-2"}],
        "scoring_rule": "sum",
        "data_source": "pinned commits",
        "scope": "public repos",
        "history": [{"version": "v1", "date": "2026-12-09", "reason": "first", "kind": "rule"}],
        "funding": "none",
        "maintainers": ["someone"],
    }
    board.update(over)
    return board


# --- rules ----------------------------------------------------------------

def test_a_complete_board_has_no_gaps():
    assert rule_gaps(_board()) == []


def test_missing_scope_is_a_gap():
    assert any("scope" in gap for gap in rule_gaps(_board(scope="")))


def test_weights_must_sum_to_one():
    board = _board(dimensions=[{"name": "a", "weight": 0.5, "rule": "x"}, {"name": "b", "weight": 0.2, "rule": "y"}])
    assert any("weights sum" in gap for gap in rule_gaps(board))


def test_history_entry_needs_a_date_and_a_reason():
    board = _board(history=[{"version": "v2", "date": "", "reason": "", "kind": "rule"}])
    gaps = rule_gaps(board)
    assert any("history" in gap for gap in gaps)


def test_a_paid_rule_change_is_refused_outright():
    board = _board(history=[{"version": "v2", "date": "2026-12-09", "reason": "sponsor asked", "kind": "paid"}])
    assert any("paid" in gap for gap in rule_gaps(board))


def test_a_funder_with_influence_is_a_gap():
    board = _board(funding=[{"funder": "acme", "what": "board", "influence": "weights"}])
    assert any("influence" in gap for gap in rule_gaps(board))


# --- evidence -------------------------------------------------------------

def test_the_same_digest_twice_is_one_submission():
    rows = [{"repo": "a", "sha": "abc"}, {"repo": "b", "sha": "ABC"}]
    dups = duplicate_evidence(rows, "sha")
    assert len(dups) == 1
    assert sorted(dups[0]["submissions"]) == ["a", "b"]


def test_distinct_digests_are_not_duplicates():
    rows = [{"repo": "a", "sha": "aa"}, {"repo": "b", "sha": "bb"}]
    assert duplicate_evidence(rows, "sha") == []


def test_a_board_mixing_two_test_versions_is_flagged():
    rows = [
        {"board": "x", "test_version": "v1"},
        {"board": "x", "test_version": "v2"},
        {"board": "y", "test_version": "v1"},
    ]
    mixed = mixed_groups(rows)
    assert len(mixed) == 1 and mixed[0]["board"] == "x"


# --- conflicts ------------------------------------------------------------

def test_a_maintainer_without_disclosures_is_a_gap():
    gaps, _ = conflict_gaps(["b1"], [{"name": "p", "role": "maintainer", "disclosures": [], "evaluates": []}])
    assert any("disclosures" in gap for gap in gaps)


def test_grading_your_own_board_without_review_is_a_finding_not_a_silence():
    gaps, findings = conflict_gaps(
        ["b1"],
        [
            {
                "name": "p",
                "role": "maintainer",
                "disclosures": ["owns it"],
                "owns": ["b1"],
                "evaluates": ["b1"],
                "independent_review": "ABSENT",
            }
        ],
    )
    assert gaps == []
    assert len(findings) == 1 and "no independent review" in findings[0]


def test_independent_review_present_is_not_a_finding():
    _, findings = conflict_gaps(
        ["b1"],
        [
            {
                "name": "p",
                "role": "maintainer",
                "disclosures": ["owns it"],
                "owns": ["b1"],
                "evaluates": ["b1"],
                "independent_review": "PRESENT",
            }
        ],
    )
    assert findings == []


# --- disputes -------------------------------------------------------------

def _dispute(**over):
    dispute = {
        "id": "D-1",
        "executor": "a",
        "reviewer": "b",
        "status": "closed",
        "original_result_saved": True,
        "test_version_pinned": True,
        "environment_checked": True,
        "case_reproduced": True,
        "reviewed_by_other": True,
        "explanation_published": True,
        "rule_revised_if_needed": True,
    }
    dispute.update(over)
    return dispute


def test_a_closed_dispute_reviews_cleanly():
    gaps, findings, closed = dispute_gaps([_dispute()], [{"name": "a"}, {"name": "b"}])
    assert gaps == [] and findings == [] and closed == 1


def test_the_executor_may_not_review_their_own_dispute():
    _, findings, _ = dispute_gaps([_dispute(reviewer="a")], [{"name": "a"}])
    assert any("original executor" in finding for finding in findings)


def test_a_dispute_closed_without_reproduction_is_a_finding():
    _, findings, _ = dispute_gaps([_dispute(case_reproduced=False)], [{"name": "a"}, {"name": "b"}])
    assert any("reproducing" in finding for finding in findings)


def test_every_step_must_be_answered_explicitly():
    dispute = _dispute()
    dispute["environment_checked"] = None
    gaps, _, _ = dispute_gaps([dispute], [{"name": "a"}, {"name": "b"}])
    assert any("environment_checked" in gap for gap in gaps)


def test_an_unknown_reviewer_is_a_gap():
    gaps, _, _ = dispute_gaps([_dispute(reviewer="stranger")], [{"name": "a"}])
    assert any("not a listed" in gap for gap in gaps)


# --- neutrality and errata ------------------------------------------------

def test_a_required_vendor_sdk_is_a_core_hit():
    text = '[project]\ndependencies = [\n  "openai>=1",\n]\n'
    hits = neutrality_hits(text)
    assert hits["core"] == ["openai>=1"]


def test_an_optional_extra_is_listed_but_not_a_core_hit():
    text = '[project]\ndependencies = [\n  "cryptography",\n]\n\n[project.optional-dependencies]\ninterop = [\n  "langchain-core>=0.3",\n]\n'
    hits = neutrality_hits(text)
    assert hits["core"] == []
    assert hits["extras"] == ["langchain-core>=0.3"]


def test_errata_counts_only_corrected_entries():
    assert errata_count([{"corrected": True}, {"corrected": False}]) == 1


# --- the real tree --------------------------------------------------------

def test_the_shipped_manifest_has_no_rule_gaps():
    with open(os.path.join(ROOT, "governance", "board-manifest.json"), "r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    gaps = []
    for board in manifest["boards"]:
        gaps.extend(rule_gaps(board))
    assert gaps == []


def test_the_gate_passes_and_the_snapshot_matches():
    proc = subprocess.run(
        [PY, os.path.join(ROOT, "tools", "fairness_gate.py"), "--check"],
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "FAIRNESS OK" in proc.stdout


def test_the_page_publishes_the_absent_independent_review():
    with open(os.path.join(ROOT, "docs", "FAIRNESS.md"), "r", encoding="utf-8") as handle:
        page = handle.read()
    assert "independent_review: ABSENT" in page or "no independent review" in page


def test_an_empty_dispute_list_is_reported_as_undefined_not_perfect():
    with open(os.path.join(ROOT, "governance", "fairness-report.json"), "r", encoding="utf-8") as handle:
        report = json.load(handle)
    assert "UNDEFINED" in report["credibility"]["dispute_completion"]