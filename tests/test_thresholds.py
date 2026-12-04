"""Tests for thresholds with provenance."""

from __future__ import annotations

import hashlib

import pytest

from uibc_core.thresholds import (
    FAIL,
    PASS,
    UNDETERMINED,
    Citation,
    Rule,
    check_citation,
    evaluate,
    evaluate_all,
    verdict,
)

DOC = "A quorum requires participation from at least 3 of the 5 seats."
QUOTE = "at least 3 of the 5 seats"
CORPUS = {"policy/quorum.md": DOC}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def good_rule(**kw) -> Rule:
    base = dict(
        name="quorum",
        metric="seats",
        op=">=",
        threshold=3,
        citation=Citation("policy/quorum.md", QUOTE, sha(DOC)),
    )
    base.update(kw)
    return Rule(**base)


def test_a_rule_without_a_citation_is_undetermined():
    o = evaluate(good_rule(citation=None), {"seats": 5}, CORPUS)
    assert o.verdict == UNDETERMINED
    assert "no citation" in o.reason


def test_locator_must_name_a_document_we_hold():
    o = evaluate(good_rule(citation=Citation("policy/nope.md", QUOTE, sha(DOC))), {"seats": 5}, CORPUS)
    assert o.verdict == UNDETERMINED
    assert "locator" in o.reason


def test_document_digest_is_rechecked():
    bad = Citation("policy/quorum.md", QUOTE, sha(DOC + " "))
    ok, why = check_citation(bad, CORPUS)
    assert not ok and "digest" in why


def test_quote_must_appear_verbatim():
    bad = Citation("policy/quorum.md", "at least three seats", sha(DOC))
    assert check_citation(bad, CORPUS) == (False, "quote not found verbatim")


def test_the_threshold_must_appear_in_its_own_quote():
    o = evaluate(good_rule(threshold=20), {"seats": 40}, CORPUS)
    assert o.verdict == UNDETERMINED
    assert "absent from quote" in o.reason


def test_unknown_operator_is_refused_not_guessed():
    o = evaluate(good_rule(op="=<"), {"seats": 5}, CORPUS)
    assert o.verdict == UNDETERMINED
    assert "unknown operator" in o.reason


def test_missing_metric_does_not_pass():
    o = evaluate(good_rule(), {}, CORPUS)
    assert o.verdict == UNDETERMINED
    assert o.reason == "metric absent"


@pytest.mark.parametrize("value", [None, "n/a", True, float("nan"), float("inf")])
def test_unreadable_metric_does_not_pass(value):
    o = evaluate(good_rule(), {"seats": value}, CORPUS)
    assert o.verdict == UNDETERMINED
    assert "not a number" in o.reason or "not finite" in o.reason


def test_strictness_is_carried_not_assumed():
    at_line = {"seats": 3}
    assert evaluate(good_rule(op=">="), at_line, CORPUS).verdict == PASS
    assert evaluate(good_rule(op="<="), at_line, CORPUS).verdict == PASS
    assert evaluate(good_rule(op=">"), at_line, CORPUS).verdict == FAIL
    assert evaluate(good_rule(op="<"), at_line, CORPUS).verdict == FAIL


def test_verdict_runs_upward_and_an_empty_set_is_not_a_pass():
    p = evaluate(good_rule(), {"seats": 5}, CORPUS)
    f = evaluate(good_rule(op=">"), {"seats": 3}, CORPUS)
    u = evaluate(good_rule(metric="absent"), {"seats": 5}, CORPUS)
    assert verdict([p]) == PASS
    assert verdict([p, f]) == FAIL
    assert verdict([p, u]) == UNDETERMINED
    assert verdict([f, u]) == FAIL
    assert verdict([]) == UNDETERMINED


def test_evaluate_all_keeps_one_outcome_per_rule():
    rules = [good_rule(name="a"), good_rule(name="b", citation=None)]
    outs = evaluate_all(rules, {"seats": 5}, CORPUS)
    assert len(outs) == 2
    assert [o.verdict for o in outs] == [PASS, UNDETERMINED]
