"""One id space, one owner of each id, and no verdict that depends on array order."""

from __future__ import annotations

import json
import pathlib
import tempfile

from uibc_core.id_space import (audit, case_ids, case_twins, check_ids, duplicates,
                                oracle_names, reason_codes, resolve, summary)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _tree(cases=("11-a", "12-b"), oracle=("oracle-s01",), checks=("S1", "S2"),
          claims=None, reasons=("r-one", "r-two")):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ids-"))
    (tmp / "conformance" / "cases").mkdir(parents=True)
    for name in cases:
        (tmp / "conformance" / "cases" / name).mkdir()
    (tmp / "conformance" / "oracle" / "cases").mkdir(parents=True)
    for name in oracle:
        (tmp / "conformance" / "oracle" / "cases" / name).mkdir()
    claim = claims if claims is not None else sorted({n.split("-")[0] for n in cases})
    cov = {"checks": [{"id": cid, "cases": claim} for cid in checks]}
    (tmp / "conformance" / "coverage.json").write_text(json.dumps(cov), encoding="utf-8")
    (tmp / "docs").mkdir()
    (tmp / "docs" / "CLAIM-REASONS.json").write_text(
        json.dumps({"reasons": [{"code": c} for c in reasons]}), encoding="utf-8")
    return tmp


def test_this_repository_has_one_owner_per_id_today():
    verdict, checks = audit(ROOT)
    assert verdict == "ready", [c.reason for c in checks if c.verdict != "pass"]
    assert all(c.verdict == "pass" for c in checks)


def test_the_four_spaces_are_read_from_the_tree():
    assert len(case_ids(ROOT)) == 58
    assert len(oracle_names(ROOT)) == 30
    assert len(check_ids(ROOT)) == 20
    assert len(reason_codes(ROOT)) == 4
    assert case_twins(ROOT) == []


def test_a_twin_in_the_corpus_is_fail_and_named():
    tmp = _tree(cases=("11-a", "11-wrong"), claims=["11"])
    verdict, checks = audit(tmp)
    by_name = {c.name: c for c in checks}
    assert verdict == "blocked"
    assert by_name["space:prefix"].verdict == "fail"
    assert "11 -> 11-a / 11-wrong" in by_name["space:prefix"].reason
    assert by_name["space:unique:cases"].verdict == "fail"
    assert by_name["pairs:resolve"].verdict == "fail"


def test_a_string_naming_both_a_case_and_an_oracle_case_is_fail():
    tmp = _tree(cases=("11-a",), oracle=("11",), claims=["11"])
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    assert any(c.name == "space:disjoint" and c.verdict == "fail" for c in checks)


def test_a_claimed_case_that_no_directory_carries_is_fail():
    tmp = _tree(cases=("11-a",), claims=["11", "99"])
    _, checks = audit(tmp)
    resolve_check = [c for c in checks if c.name == "pairs:resolve"][0]
    assert resolve_check.verdict == "fail"
    assert "99" in resolve_check.reason


def test_a_non_string_claimed_id_is_named_not_a_traceback():
    tmp = _tree(cases=("11-a",), claims=["11", ["11"]])
    verdict, checks = audit(tmp)
    by_name = {c.name: c for c in checks}
    assert verdict == "blocked"
    assert by_name["coverage:shape"].verdict == "fail"
    assert "list under S1" in by_name["coverage:shape"].reason


def test_duplicate_check_ids_are_fail():
    tmp = _tree(checks=("S1", "S1"))
    verdict, _ = audit(tmp)
    assert verdict == "blocked"


def test_duplicate_reason_codes_are_fail():
    tmp = _tree(reasons=("same", "same"))
    _, checks = audit(tmp)
    assert any(c.name == "space:unique:reasons" and c.verdict == "fail" for c in checks)


def test_a_twin_resolves_to_none_in_both_orders():
    a = resolve(["11"], ["11-a", "11-wrong"])
    b = resolve(["11"], ["11-wrong", "11-a"])
    assert a == b
    assert a["11"] is None


def test_duplicates_reports_in_first_appearance_order():
    assert duplicates(["b", "a", "b", "a", "c"]) == ["b", "a"]


def test_empty_spaces_are_unknown_not_ready():
    tmp = pathlib.Path(tempfile.mkdtemp())
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    assert all(c.verdict in ("unknown", "pass") for c in checks)
    assert any(c.verdict == "unknown" for c in checks)


def test_the_two_controls_fire():
    _, checks = audit(ROOT)
    by_name = {c.name: c for c in checks}
    assert by_name["control:duplicate-detected"].verdict == "pass"
    assert by_name["control:order-invariance"].verdict == "pass"


def test_summary_counts_each_space():
    assert summary(ROOT) == '{"cases": 58, "checks": 20, "oracle": 30, "reasons": 4, "twins": 0}'
