"""Tests for the claim register: each one is a way a claim could overreach.

The gate exists to refuse a grade the evidence does not carry, so most of these
assert a refusal rather than a pass.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, timedelta

from uibc_core.claims import (
    GRADES,
    ceiling,
    claim_gaps,
    counterexample_gaps,
    grade_counts,
    history_gaps,
    overturned,
    reproduction_gaps,
    stale,
    state_counts,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def _claim(**over):
    claim = {
        "id": "CLAIM-T",
        "text": "something checkable",
        "scope": "one shape only",
        "preconditions": "python 3",
        "basis": "docs/EXIT-CODES.md",
        "test_method": "tests/test_exit_matrix.py",
        "falsifier": {
            "breaks_when": "the verdict flips",
            "counterexample": "flip a byte",
            "reproduce": "pytest -q",
            "blame_rule": "spec if the table says so, else implementation",
            "revision": "fix and keep the fixture",
            "reverify": "re-run",
        },
        "evidence": {
            "docs": ["docs/EXIT-CODES.md"],
            "tests": ["tests/test_exit_matrix.py"],
            "external_reproductions": [],
            "implementations": ["uibc_core.verify"],
            "organisations": ["UIBC"],
            "months_observed": 1,
        },
        "grade": "C2",
        "status": "SELF_TESTED",
        "reviewers": ["audit-20261208"],
        "last_verified": "2026-12-09",
        "history": [{"date": "2026-12-09", "status": "SELF_TESTED", "reason": "registered"}],
    }
    claim.update(over)
    return claim


def _counterexample(**over):
    item = {
        "id": "CX-T",
        "claim": "CLAIM-T",
        "kind": "boundary",
        "submitted_by": "someone",
        "registered": "2026-12-09",
        "reproduced": "2026-12-09",
        "analyzed": "2026-12-09",
        "disposed": "2026-12-09",
        "disposition": "accepted",
        "analysis": "spec was loose",
    }
    item.update(over)
    return item


# --- ceilings -------------------------------------------------------------

def test_a_document_alone_is_c1():
    claim = _claim(evidence={"docs": ["docs/EXIT-CODES.md"], "tests": []})
    assert ceiling(claim, ROOT) == "C1"


def test_a_test_lifts_it_to_c2():
    assert ceiling(_claim(), ROOT) == "C2"


def test_two_implementations_alone_do_not_reach_c4():
    claim = _claim(
        evidence={
            "docs": ["docs/EXIT-CODES.md"],
            "tests": ["tests/test_exit_matrix.py"],
            "implementations": ["a", "b"],
        }
    )
    assert ceiling(claim, ROOT) == "C2"


def test_an_outside_reproduction_with_a_receipt_is_c3():
    claim = _claim(
        evidence={
            "docs": ["docs/EXIT-CODES.md"],
            "tests": ["tests/test_exit_matrix.py"],
            "external_reproductions": [{"receipt": "docs/CLAIMS.md", "independent": True}],
        }
    )
    assert ceiling(claim, ROOT) == "C3"


def test_a_reproduction_that_says_it_is_not_independent_does_not_count():
    claim = _claim(
        evidence={
            "docs": ["docs/EXIT-CODES.md"],
            "tests": ["tests/test_exit_matrix.py"],
            "external_reproductions": [{"receipt": "docs/CLAIMS.md", "independent": False}],
        }
    )
    assert ceiling(claim, ROOT) == "C2"


def test_c5_needs_two_organisations_and_a_year():
    evidence = {
        "docs": ["docs/EXIT-CODES.md"],
        "tests": ["tests/test_exit_matrix.py"],
        "external_reproductions": [{"receipt": "docs/CLAIMS.md", "independent": True}],
        "implementations": ["a", "b"],
        "organisations": ["UIBC"],
        "months_observed": 18,
    }
    assert ceiling(_claim(evidence=evidence), ROOT) == "C4"


def test_a_missing_document_supports_nothing():
    claim = _claim(evidence={"docs": ["docs/NO-SUCH-FILE.md"], "tests": []})
    assert ceiling(claim, ROOT) == "C0"


# --- refusals -------------------------------------------------------------

def test_a_complete_claim_has_no_gaps():
    assert claim_gaps(_claim(), ROOT) == []


def test_claiming_c4_with_one_implementation_is_a_gap():
    claim = _claim(grade="C4")
    gaps = claim_gaps(claim, ROOT)
    assert any("claims C4" in gap for gap in gaps)


def test_a_missing_falsifier_answer_is_a_gap():
    claim = _claim()
    claim["falsifier"] = dict(claim["falsifier"])
    claim["falsifier"]["blame_rule"] = ""
    assert any("blame_rule" in gap for gap in claim_gaps(claim, ROOT))


def test_a_missing_field_is_named():
    assert any("scope" in gap for gap in claim_gaps(_claim(scope=""), ROOT))


def test_an_unknown_status_is_refused():
    assert any("status" in gap for gap in claim_gaps(_claim(status="PROBABLY_FINE"), ROOT))


def test_verified_without_any_test_is_refused():
    claim = _claim(
        status="VERIFIED",
        grade="C1",
        evidence={"docs": ["docs/EXIT-CODES.md"], "tests": []},
    )
    assert any("no test evidence" in gap for gap in claim_gaps(claim, ROOT))


def test_a_status_change_that_skips_history_is_a_gap():
    claim = _claim(status="VERIFIED")
    assert any("last history row" in gap for gap in history_gaps(claim))


def test_history_rows_need_a_date_and_a_reason():
    claim = _claim(history=[{"status": "SELF_TESTED"}])
    gaps = history_gaps(claim)
    assert any("date, reason" in gap for gap in gaps)


# --- counterexamples and reproductions ------------------------------------

def test_a_disposed_counterexample_without_analysis_is_a_gap():
    gaps = counterexample_gaps([_counterexample(analysis="")], {"CLAIM-T"})
    assert any("without an analysis" in gap for gap in gaps)


def test_a_counterexample_naming_an_unknown_claim_is_a_gap():
    gaps = counterexample_gaps([_counterexample(claim="CLAIM-999")], {"CLAIM-T"})
    assert any("unknown claim" in gap for gap in gaps)


def test_every_step_must_be_answered():
    gaps = counterexample_gaps([_counterexample(analyzed=None)], {"CLAIM-T"})
    assert any("analyzed" in gap for gap in gaps)


def test_an_unknown_counterexample_kind_is_refused():
    gaps = counterexample_gaps([_counterexample(kind="vibes")], {"CLAIM-T"})
    assert any("kind" in gap for gap in gaps)


def test_a_reproduction_row_needs_its_platform_and_organisation():
    rows = [{"id": "RP-T", "claim": "CLAIM-T", "os": "", "language": "py", "verifier": "v",
             "organisation": "", "environment": "e", "result": "success", "date": "2026-12-09"}]
    gaps = reproduction_gaps(rows, {"CLAIM-T"})
    assert any("os" in gap for gap in gaps) and any("organisation" in gap for gap in gaps)


def test_an_unreproducible_result_is_a_legal_row():
    rows = [{"id": "RP-T", "claim": "CLAIM-T", "os": "none", "language": "none", "verifier": "none",
             "organisation": "UIBC", "environment": "none", "result": "unreproducible", "date": "2026-12-09"}]
    assert reproduction_gaps(rows, {"CLAIM-T"}) == []


def test_stale_claims_are_named():
    old = (date(2026, 12, 9) - timedelta(days=400)).isoformat()
    assert stale([_claim(last_verified=old)], date(2026, 12, 9), 180)


def test_counts_and_overturned():
    claims = [_claim(), _claim(id="CLAIM-U", status="REJECTED", grade="C1")]
    assert grade_counts(claims)["C2"] == 1
    assert state_counts(claims)["REJECTED"] == 1
    assert [c["id"] for c in overturned(claims)] == ["CLAIM-U"]


def test_the_ladder_has_six_rungs():
    assert len(GRADES) == 6


# --- the real tree --------------------------------------------------------

def test_no_claim_in_the_register_is_overclaimed():
    with open(os.path.join(ROOT, "governance", "claims.json"), "r", encoding="utf-8") as handle:
        claims = json.load(handle)["claims"]
    gaps = []
    for claim in claims:
        gaps.extend(claim_gaps(claim, ROOT))
        gaps.extend(history_gaps(claim))
    assert gaps == []


def test_the_gate_passes_and_matches_the_page():
    proc = subprocess.run(
        [PY, os.path.join(ROOT, "tools", "claims_gate.py"), "--check"],
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "CLAIMS OK" in proc.stdout


def test_the_page_admits_nothing_is_above_c2():
    with open(os.path.join(ROOT, "docs", "CLAIMS.md"), "r", encoding="utf-8") as handle:
        page = handle.read()
    assert "No claim is at C3 or above" in page


def test_the_annual_report_lists_unverified_claims():
    with open(os.path.join(ROOT, "docs", "ANNUAL-SCIENCE-2026.md"), "r", encoding="utf-8") as handle:
        page = handle.read()
    assert "## Not verified" in page and "CLAIM-007" in page