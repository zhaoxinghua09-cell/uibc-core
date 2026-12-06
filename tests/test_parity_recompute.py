"""A published row must be a property of its own case, not of the run that produced it."""

from __future__ import annotations

import json
import pathlib
import tempfile

from uibc_core.parity_recompute import (TABLE, answers, audit, compare, summary)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _published():
    return json.loads((ROOT / TABLE).read_text(encoding="utf-8"))["cases"]


def test_every_published_row_reproduces_from_the_case_alone():
    verdict, checks = audit(ROOT)
    assert verdict == "ready", [(c.name, c.reason) for c in checks if c.verdict != "pass"]
    names = {c.name for c in checks}
    assert names == {"rows:same-set", "rows:verdict", "rows:reasons", "digest:per-case",
                     "control:verdict-move-seen", "control:reasons-move-seen",
                     "control:digest-binds-rows"}


def test_the_recomputation_answers_all_fifty_eight_cases():
    rows = answers(ROOT)
    assert len(rows) == 58
    assert {r["verdict"] for r in rows} == {"FAIL", "INCONCLUSIVE", "PASS"}


def test_recomputed_digest_equals_the_published_one():
    verdict, checks = audit(ROOT)
    digest = next(c for c in checks if c.name == "digest:per-case")
    assert digest.verdict == "pass"


def test_a_hand_edited_verdict_breaks_the_comparison():
    published = _published()
    recomputed = answers(ROOT)
    edited = [dict(r) for r in published]
    other = next(r for r in edited if r["verdict"] != "INCONCLUSIVE")
    edited[0]["verdict"] = other["verdict"]
    verdict, checks = compare(edited, recomputed)
    assert verdict == "blocked"
    assert next(c for c in checks if c.name == "rows:verdict").verdict == "fail"


def test_a_dropped_reason_code_breaks_the_comparison():
    published = _published()
    recomputed = answers(ROOT)
    row = next(r for r in published if r["reported"])
    edited = [dict(r) for r in published]
    for r in edited:
        if r["id"] == row["id"]:
            r["reported"] = list(r["reported"])[1:]
    verdict, checks = compare(edited, recomputed)
    assert verdict == "blocked"
    assert next(c for c in checks if c.name == "rows:reasons").verdict == "fail"
    assert next(c for c in checks if c.name == "rows:verdict").verdict == "pass"


def test_a_tree_without_the_table_is_unknown_not_ready():
    verdict, checks = audit(pathlib.Path(tempfile.mkdtemp()))
    assert verdict == "blocked"
    assert checks[0].name == "table:present"
    assert checks[0].verdict == "unknown"


def test_summary_names_the_table_it_ran_on():
    assert summary(ROOT) == ('{"digest": "f241eee6c0b2", "rows": 58, '
                             '"verdicts": ["FAIL", "INCONCLUSIVE", "PASS"]}')
