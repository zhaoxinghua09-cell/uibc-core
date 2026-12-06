"""Metamorphic relations on the freshness kernel, and a control that proves they are seen."""

from __future__ import annotations

import datetime

import pytest

from uibc_core.authority_age import FAIL, PASS
from uibc_core.metamorphic import (audit, boundary, control_not_blind, rename_links,
                                   same_instant, shift_uniform, summary)


def test_every_relation_holds_and_the_control_fires():
    verdict, checks = audit()
    assert verdict == "ready", [(c.name, c.reason) for c in checks if c.verdict != "pass"]
    assert {c.name for c in checks} == {
        "shift-uniform", "same-instant", "boundary", "rename-links", "control:not-blind"}


def test_shifting_both_times_keeps_the_verdict():
    ok, why = shift_uniform()
    assert ok, why


def test_shifting_one_time_is_caught_by_the_control():
    ok, why = control_not_blind()
    assert ok, why


def test_the_same_instant_in_four_spellings_is_one_verdict():
    ok, why = same_instant()
    assert ok, why


def test_the_bound_is_inclusive_and_one_second_past_is_not():
    ok, why = boundary()
    assert ok, why


def test_consistent_rename_does_not_move_the_aggregate():
    ok, why = rename_links()
    assert ok, why


def test_a_renamed_link_is_judged_and_an_unbounded_answer_is_refused():
    from uibc_core.authority_age import evaluate_links
    same_shape = evaluate_links({"alpha": "2026-11-01T00:00:00Z"}, "2026-12-01T00:00:00Z",
                                {"alpha": 30 * 86400})
    assert same_shape["state"] == PASS
    # an answer with no bound at all is refused rather than read as fresh
    with pytest.raises(ValueError):
        evaluate_links({"alpha": "2026-11-01T00:00:00Z"}, "2026-12-01T00:00:00Z",
                       {"beta": 30 * 86400})


def test_the_relations_are_values_not_literals():
    # same gap, different calendar: one year later, both answers move.
    from uibc_core.authority_age import check_link
    a = check_link("2026-11-01T00:00:00Z", "2026-12-01T00:00:00Z", 30 * 86400)
    b = check_link("2027-11-01T00:00:00Z", "2027-12-01T00:00:00Z", 30 * 86400)
    assert a["state"] == b["state"] == PASS
    assert a["age_seconds"] == b["age_seconds"]


def test_summary_states_how_many_held():
    assert summary() == '{"relations": 4, "held": 4, "controls": 1}'


def test_a_bound_of_zero_is_refused_rather_than_read_as_always_fresh():
    from uibc_core.authority_age import check_link
    with pytest.raises(ValueError):
        check_link("2026-11-01T00:00:00Z", "2026-12-01T00:00:00Z", 0)


def test_an_answer_after_the_decision_is_inconclusive_not_fresh():
    from uibc_core.authority_age import check_link
    row = check_link("2026-12-02T00:00:00Z", "2026-12-01T00:00:00Z", 30 * 86400)
    assert row["state"] == "INCONCLUSIVE"


def test_shift_negative_days_is_still_uniform():
    from uibc_core.authority_age import check_link
    a = check_link("2025-11-01T00:00:00Z", "2025-12-01T00:00:00Z", 30 * 86400)
    b = check_link("2026-11-01T00:00:00Z", "2026-12-01T00:00:00Z", 30 * 86400)
    assert a["state"] == b["state"]
    assert a["age_seconds"] == b["age_seconds"] == datetime.timedelta(days=30).total_seconds()


def test_a_stale_answer_is_still_stale_one_year_on():
    from uibc_core.authority_age import check_link
    row = check_link("2027-11-01T00:00:00Z", "2027-12-05T00:00:00Z", 30 * 86400)
    assert row["state"] == FAIL

