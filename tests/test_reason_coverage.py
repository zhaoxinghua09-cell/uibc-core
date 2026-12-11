"""16 of 20 must be re-derived from a run, not copied from the table.

The four unexercised by the 58-case corpus are S9, S16, S19 and S20 -- S20
needs verifier-side chain input, so a corpus run cannot exercise it and
this audit must keep saying so (its vectors are conformance/key-lifecycle/).
"""

from __future__ import annotations

import pathlib
import tempfile

from uibc_core.reason_coverage import audit, compare, summary

ROOT = pathlib.Path(__file__).resolve().parents[1]

DECLARED = ["S1", "S2", "S9"]
PAIRS = [("01", "S1"), ("02", "S1"), ("03", "S2")]
UNCOVERED = ["S9"]
TABLE = {"S1": ["01", "02"], "S2": ["03"]}
TOTALS = {"covered": 2}
_CACHE = {}


def _audit():
    if "run" not in _CACHE:
        _CACHE["run"] = audit(ROOT)
    return _CACHE["run"]


def test_the_published_coverage_number_is_re_derived_from_a_run():
    verdict, checks = _audit()
    assert verdict == "ready", [(c.name, c.reason) for c in checks if c.verdict == "fail"]
    assert [c.name for c in checks] == [
        "checks:declared", "emitted:within-declared", "table:cases-emit-their-check",
        "unexercised:named", "totals:covered-count",
        "control:undeclared-code-seen", "control:lost-code-seen"]
    named = next(c for c in checks if c.name == "unexercised:named")
    assert "S9" in named.reason and "S16" in named.reason and "S19" in named.reason
    assert "S20" in named.reason


def test_summary_states_the_sixteen_of_twenty():
    assert summary(ROOT) == ('{"cases": 58, "checks": 20, "exercised": 16, '
                             '"unexercised": ["S16", "S19", "S20", "S9"]}')


def test_a_consistent_synthetic_table_passes():
    verdict, checks = compare(DECLARED, UNCOVERED, PAIRS, TABLE, TOTALS)
    assert verdict == "ready", [(c.name, c.reason) for c in checks if c.verdict == "fail"]


def test_a_code_nobody_declared_is_named():
    verdict, checks = compare(DECLARED, UNCOVERED, PAIRS + [("01", "S77")], TABLE, TOTALS)
    assert verdict == "blocked"
    assert next(c for c in checks if c.name == "emitted:within-declared").verdict == "fail"


def test_a_check_that_stops_being_exercised_is_named_not_silently_forgiven():
    verdict, checks = compare(DECLARED, UNCOVERED, [("03", "S2")], TABLE, TOTALS)
    assert verdict == "blocked"
    named = next(c for c in checks if c.name == "unexercised:named")
    assert named.verdict == "fail"
    assert "S1" in named.reason


def test_a_settled_uncovered_list_is_not_a_failure():
    # S9 is declared, never emitted, and named as uncovered: that is the intended state.
    _, checks = compare(DECLARED, UNCOVERED, PAIRS, TABLE, TOTALS)
    assert next(c for c in checks if c.name == "unexercised:named").verdict == "pass"


def test_a_case_credited_with_a_check_it_does_not_emit_is_named():
    verdict, checks = compare(DECLARED, UNCOVERED, PAIRS, {"S1": ["01", "02"], "S2": ["01"]}, TOTALS)
    assert verdict == "blocked"
    table = next(c for c in checks if c.name == "table:cases-emit-their-check")
    assert table.verdict == "fail" and "01" in table.reason


def test_a_wrong_covered_total_is_named():
    verdict, checks = compare(DECLARED, UNCOVERED, PAIRS, TABLE, {"covered": 3})
    assert verdict == "blocked"
    assert next(c for c in checks if c.name == "totals:covered-count").verdict == "fail"


def test_a_tree_without_the_coverage_table_is_unknown_not_ready():
    verdict, checks = audit(pathlib.Path(tempfile.mkdtemp()))
    assert verdict == "blocked"
    assert checks[0].name == "coverage:present"
    assert checks[0].verdict == "unknown"
