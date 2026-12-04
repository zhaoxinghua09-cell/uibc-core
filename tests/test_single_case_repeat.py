"""A single-case run must answer the same twice, or 'one case audits one row' is luck."""

from __future__ import annotations

import pathlib
import tempfile

from uibc_core.single_case_repeat import audit, compare, summary

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _rows(n=3):
    """Cheap stand-in rows: the comparisons under test never re-run the corpus."""
    rows = []
    for i in range(n):
        row = {"id": "%02d" % (i + 1), "verdict": ["FAIL", "INCONCLUSIVE", "PASS"][i % 3],
               "reported": ["S1"] if i % 2 else [], "note": ""}
        rows.append({"id": row["id"],
                     "first": {"dir": "corpus-one-%d-a" % i, "gone": True, "answered": True,
                               "row": dict(row)},
                     "second": {"dir": "corpus-one-%d-b" % i, "gone": True, "answered": True,
                                "row": dict(row)}})
    return rows


def test_a_real_corpus_passes_and_says_what_it_did_not_exercise():
    verdict, checks = audit(ROOT)
    assert verdict == "ready", [(c.name, c.reason) for c in checks if c.verdict == "fail"]
    assert [c.name for c in checks] == [
        "cases:all-answered", "repeat:row-identical", "repeat:verdict", "repeat:reasons",
        "dirs:distinct", "notes:exercised",
        "control:verdict-move-seen", "control:note-move-seen"]
    notes = next(c for c in checks if c.name == "notes:exercised")
    assert notes.verdict == "unknown", "an empty note field must not be reported as a pass"


def test_the_summary_states_two_runs_over_fifty_eight_cases():
    assert summary(ROOT) == ('{"cases": 58, "runs": 2, '
                             '"verdicts": ["FAIL", "INCONCLUSIVE", "PASS"]}')


def test_identical_twice_run_rows_pass_every_structural_check():
    verdict, checks = compare(_rows())
    assert verdict == "ready"
    assert all(c.verdict != "fail" for c in checks)


def test_a_verdict_that_moves_between_runs_is_named():
    rows = _rows()
    rows[0]["second"]["row"]["verdict"] = "PASS"
    verdict, checks = compare(rows)
    assert verdict == "blocked"
    assert next(c for c in checks if c.name == "repeat:verdict").verdict == "fail"


def test_the_row_comparison_is_finer_than_the_verdict_comparison():
    rows = _rows()
    rows[1]["second"]["row"]["note"] = " "
    verdict, checks = compare(rows)
    assert verdict == "blocked"
    assert next(c for c in checks if c.name == "repeat:row-identical").verdict == "fail"
    assert next(c for c in checks if c.name == "repeat:verdict").verdict == "pass"


def test_two_runs_in_one_directory_are_not_two_runs():
    rows = _rows()
    rows[0]["second"]["dir"] = rows[0]["first"]["dir"]
    verdict, checks = compare(rows)
    assert verdict == "blocked"
    assert next(c for c in checks if c.name == "dirs:distinct").verdict == "fail"


def test_a_directory_left_behind_is_not_cleaned_up():
    rows = _rows()
    rows[1]["second"]["gone"] = False
    _, checks = compare(rows)
    assert next(c for c in checks if c.name == "dirs:distinct").verdict == "fail"


def test_a_case_that_answered_nothing_cannot_pass_by_equality():
    rows = _rows()
    rows[2]["second"]["answered"] = False
    verdict, checks = compare(rows)
    assert verdict == "blocked"
    assert next(c for c in checks if c.name == "cases:all-answered").verdict == "fail"


def test_a_tree_without_the_corpus_is_unknown_not_ready():
    verdict, checks = audit(pathlib.Path(tempfile.mkdtemp()))
    assert verdict == "blocked"
    assert checks[0].name == "corpus:readable"
    assert checks[0].verdict == "unknown"
