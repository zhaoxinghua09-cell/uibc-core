import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOC = os.path.join(ROOT, "docs", "trusted-oracle-gap.json")

import sys
sys.path.insert(0, os.path.join(ROOT, "tools"))
import trusted_oracle_gap as tog


def _doc():
    with open(DOC, encoding="utf-8") as fh:
        return json.load(fh)


def test_the_committed_reading_says_which_cases_the_base_cannot_judge():
    """`55/58` on its own is a number nobody can check.

    The point of this file is the list, not the count: a reader has to be able to see
    that the three cases the base disagrees with are the three whose verdict changed
    meaning, and that the proposed tree agrees on all of them.
    """
    d = _doc()
    assert d["cases"] > 0
    assert d["head"]["agree"] == d["cases"], d["reading"]
    assert d["head"]["disagreeing"] == [], d["head"]
    assert d["base"]["disagree"] == len(d["verdict_changed"]), d
    listed = {x["id"] for x in d["verdict_changed"]}
    assert set(d["base"]["disagreeing"]) == listed, (d["base"]["disagreeing"], sorted(listed))
    for row in d["verdict_changed"]:
        assert row["base"] != row["head"], row


def test_a_reject_case_only_agrees_when_a_named_check_failed():
    """The CI action's rule, restated here so the tool cannot drift from it."""
    assert tog.agrees({"expect": "reject", "result": "FAIL",
                       "checks": ["S7", "S8"], "expected_checks": ["S7"]}) is True
    assert tog.agrees({"expect": "reject", "result": "FAIL",
                       "checks": ["S4"], "expected_checks": ["S7"]}) is False
    assert tog.agrees({"expect": "reject", "result": "INCONCLUSIVE",
                       "checks": ["S7"], "expected_checks": ["S7"]}) is False
    assert tog.agrees({"expect": "accept", "result": "PASS", "expected": "PASS"}) is True
    assert tog.agrees({"expect": "accept", "result": "INFO", "expected": "PASS"}) is False
