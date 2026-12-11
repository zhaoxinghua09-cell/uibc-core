"""An empty cell has to say whether the other suite fills it.

`conformance/coverage.json` publishes which S-checks the self-contained package
suite exercises, and names the ones it does not. That was right and stayed right;
what it never said was that `conformance/oracle/expected.json` carries hostile
packages whose *first failing check* is one of those three. A reader saw "S9
uncovered" and concluded nobody tests S9 - on 2026-12-01 that is exactly the
sentence I wrote and then had to withdraw.

Contract: the table keeps its package-only verdict, and adds the oracle cases it
already had on disk.
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COVERAGE = os.path.join(ROOT, "conformance", "coverage.json")
ORACLE = os.path.join(ROOT, "conformance", "oracle", "expected.json")


def _coverage():
    return json.load(open(COVERAGE, encoding="utf-8"))


def _oracle_first_fail():
    doc = json.load(open(ORACLE, encoding="utf-8"))
    by_check = {}
    for case in doc.get("cases", []):
        check = case.get("expected_first_fail")
        if check:
            by_check.setdefault(check, []).append(case["case"])
    return by_check


def test_uncovered_checks_carry_the_oracle_cases_that_name_them():
    doc = _coverage()
    oracle = _oracle_first_fail()
    for row in doc["uncovered"]:
        assert row["oracle_cases"] == oracle.get(row["id"], []), row


def test_the_oracle_total_matches_the_oracle_file():
    doc = _coverage()
    expected = sum(len(v) for v in _oracle_first_fail().values())
    assert doc["totals"]["oracle_cases"] == expected
    total = len(json.load(open(ORACLE, encoding="utf-8"))["cases"])
    assert doc["totals"]["oracle_cases_total"] == total
    assert doc["totals"]["oracle_cases"] <= doc["totals"]["oracle_cases_total"]


def test_the_oracle_names_every_check_except_the_verifier_side_one():
    """The regression this round was about: 16/19 looked like 16/19 overall.

    Since S20 the honest statement is narrower: the oracle names 19 of the
    20 package checks, and the one it does not name is exactly S20, whose
    chain is verifier-side input no package case can carry. Its cases are
    conformance/key-lifecycle/ (coverage_audit reads that suite off disk);
    this table must not borrow them into the oracle column.
    """
    doc = _coverage()
    assert doc["totals"]["checks"] == 20
    assert doc["totals"]["oracle_checks"] == 19
    named = {row["id"] for row in doc["checks"] if row["oracle_cases"]}
    assert {row["id"] for row in doc["checks"]} - named == {"S20"}


def test_the_package_case_count_is_unchanged_by_the_second_suite():
    doc = _coverage()
    manifest = json.load(open(os.path.join(ROOT, "conformance", "manifest.json"), encoding="utf-8"))
    assert doc["totals"]["cases"] == len(manifest["cases"])


def test_the_package_verdict_still_names_its_empty_cells():
    """The second suite must not turn an empty cell into a covered one."""
    doc = _coverage()
    uncovered = {row["id"] for row in doc["uncovered"]}
    assert uncovered == {"S9", "S16", "S19", "S20"}, uncovered
    assert doc["totals"]["covered"] == doc["totals"]["checks"] - len(uncovered)


def test_also_covered_list_matches_the_uncovered_rows():
    doc = _coverage()
    expected = [{"id": r["id"], "oracle_cases": r["oracle_cases"]}
                for r in doc["uncovered"] if r["oracle_cases"]]
    assert doc["also_covered_by_oracle"] == expected


def test_regenerating_is_byte_identical():
    """The table is generated; a hand-edit would show up here."""
    before = open(COVERAGE, "rb").read()
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "conformance_coverage.py")],
                   cwd=ROOT, check=True, capture_output=True)
    after = open(COVERAGE, "rb").read()
    assert before == after
