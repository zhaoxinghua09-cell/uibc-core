"""Two tables about one corpus must agree, and the audit says where they do not."""

from __future__ import annotations

import json
import pathlib
import shutil
import tempfile

import pytest

from uibc_core.coverage_audit import audit, case_ids_in_tree, load_coverage, load_grounds, summary

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _tree(cases_checks=None, grounds=None, totals=None, corpus_ids=("11", "42"), oracle=("oracle-s01",)):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="cov-"))
    (tmp / "conformance" / "cases").mkdir(parents=True)
    for cid in corpus_ids:
        (tmp / "conformance" / "cases" / ("%s-a-case" % cid)).mkdir()
    (tmp / "conformance" / "oracle" / "cases").mkdir(parents=True)
    for name in oracle:
        (tmp / "conformance" / "oracle" / "cases" / name).mkdir()
    checks = cases_checks or [
        {"id": "S1", "cases": ["11"], "oracle_cases": ["oracle-s01"]},
    ]
    cov = {"totals": totals or {"cases": len(corpus_ids), "checks": len(checks),
                                "covered": sum(1 for c in checks if c["cases"]),
                                "oracle_checks": sum(1 for c in checks if c["oracle_cases"])},
           "checks": checks}
    (tmp / "conformance" / "coverage.json").write_text(json.dumps(cov), encoding="utf-8")
    gs = grounds or [{"case": "oracle-s01", "check": "S1"}]
    (tmp / "conformance" / "oracle" / "grounds.json").write_text(json.dumps({"cases": gs}), encoding="utf-8")
    return tmp


def test_this_repository_reconciles_today():
    verdict, checks = audit(ROOT)
    assert verdict == "ready", [c.reason for c in checks if c.verdict != "pass"]
    pairs = [c for c in checks if c.name.startswith("pair:")]
    assert len(pairs) == 20
    s = summary(ROOT)
    assert s == {"checks": 20, "covered": 16, "oracle_cases": 20, "cases": 58}


def test_a_consistent_pair_of_tables_is_ready():
    verdict, _ = audit(_tree())
    assert verdict == "ready"


def test_a_corpus_case_that_does_not_exist_is_named():
    tmp = _tree(cases_checks=[{"id": "S1", "cases": ["77"], "oracle_cases": ["oracle-s01"]}])
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    assert any(c.name == "cases:exist" and "77" in c.reason for c in checks)


def test_an_oracle_case_that_does_not_exist_is_named_separately():
    tmp = _tree(grounds=[{"case": "oracle-s99", "check": "S1"}])
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    assert any(c.name == "oracle-cases:exist" and "oracle-s99" in c.reason for c in checks)


def test_the_two_sources_disagreeing_is_a_failure_that_names_both_sides():
    tmp = _tree(cases_checks=[{"id": "S1", "cases": ["11"], "oracle_cases": []}],
                grounds=[{"case": "oracle-s01", "check": "S1"}])
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    bad = [c for c in checks if c.name == "pair:S1" and c.verdict == "fail"]
    assert bad and "oracle-s01" in bad[0].reason


def test_a_grounds_check_id_outside_the_coverage_vocabulary_is_named():
    tmp = _tree(grounds=[{"case": "oracle-s01", "check": "S20"}])
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    assert any(c.name == "ids:known" and "S20" in c.reason for c in checks)


def test_the_covered_total_must_match_the_rows():
    tmp = _tree(totals={"cases": 2, "checks": 2, "covered": 2, "oracle_checks": 1})
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    assert any(c.name == "totals:covered" for c in checks if c.verdict == "fail")


def test_a_check_exercised_by_neither_table_is_a_failure():
    tmp = _tree(cases_checks=[{"id": "S1", "cases": [], "oracle_cases": []}],
                grounds=[], oracle=())
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    assert any(c.name == "exercised:somewhere" and "S1" in c.reason for c in checks)


def test_unreadable_tables_are_unknown_not_a_pass():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="cov-broken-"))
    (tmp / "conformance").mkdir()
    (tmp / "conformance" / "coverage.json").write_text("{oops", encoding="utf-8")
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    assert any(c.name == "tables:readable" and c.verdict == "unknown" for c in checks)
    shutil.rmtree(tmp)


@pytest.mark.parametrize("cid", ["11", "42"])
def test_case_ids_are_read_from_the_tree_not_from_the_table(cid):
    assert cid in case_ids_in_tree(ROOT)
    assert load_coverage(ROOT)["totals"]["cases"] == len(case_ids_in_tree(ROOT))
    assert len(load_grounds(ROOT)) == 20
