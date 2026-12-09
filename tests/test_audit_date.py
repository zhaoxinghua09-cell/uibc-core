"""The date on the competitor table is a reading, and it has to be true.

On 2026-12-09 the published table still said "审计日期 2026-11-26" while every
counter in it -- including D5, a dimension that did not exist on 11-26 -- had
been re-taken that day by `--refresh`. `refresh()` never wrote the date back,
and `--check` never asked. The table was therefore claiming a provenance it did
not have: 41 repositories scored by a definition younger than the date printed
above them.

These tests keep the fix honest: `--refresh` stamps the day it measured, and
`--check` refuses a date older than the last change to the scorer that produced
the numbers, a date in the future, or no date at all.
"""

from __future__ import annotations

import copy
import json
import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import competitor_gate_parity as cgp  # noqa: E402


def _snap():
    with open(os.path.join(HERE, "docs", "competitor-parity.json"), encoding="utf-8") as f:
        return json.load(f)


def _fails(capsys, snap, scorer_day=None):
    rc = cgp.check(snap, scorer_day=scorer_day)
    out = capsys.readouterr().out
    fails = [ln[5:] for ln in out.splitlines() if ln.startswith("FAIL ")]
    return rc, fails, out


def test_snapshot_is_not_dated_before_the_scorer_that_made_it():
    """The shipped snapshot must satisfy the gate it is shipped with."""
    day = cgp._date_of_last_commit_on("tools/competitor_gate_parity.py")
    if not day:  # not a git checkout (sdist); the gate is then unenforceable
        pytest.skip("no git history: the scorer's last day is unknowable here")
    audited = _snap()["audited_at"]
    assert audited >= day, (
        "docs/competitor-parity.json is dated %s but the scorer last changed on %s: "
        "re-run --refresh" % (audited, day)
    )


def test_snapshot_carries_the_instant_it_was_measured(capsys):
    snap = _snap()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", snap["audited_at"])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", snap["measured_at"])
    assert snap["measured_at"][:10] == snap["audited_at"], (
        "the date and the timestamp disagree about which day this was measured"
    )


def test_check_rejects_a_table_dated_before_the_scorer(capsys):
    snap = copy.deepcopy(_snap())
    snap["audited_at"] = "2020-01-01"  # before D5, before the ceiling, before #826
    # name the scorer's day explicitly: an sdist has no .git, and the point here
    # is the rule, not whether this checkout happens to have history
    rc, fails, out = _fails(capsys, snap, scorer_day="2026-12-09")
    assert rc == 1
    assert any("older than the definition it used" in f for f in fails), fails


def test_an_undatable_scorer_is_a_loud_skip_not_a_pass(capsys):
    """Where there is no history (an sdist), the gate must say it did not judge."""
    snap = copy.deepcopy(_snap())
    snap["audited_at"] = "2020-01-01"
    rc, fails, out = _fails(capsys, snap, scorer_day="")
    assert "date-check skipped" in out, "a gate that cannot judge must not look like one that did"
    assert not any("older than the definition" in f for f in fails), fails


def test_check_rejects_a_date_in_the_future(capsys):
    snap = copy.deepcopy(_snap())
    snap["audited_at"] = "2099-12-31"
    rc, fails, out = _fails(capsys, snap)
    assert rc == 1
    assert any("in the future" in f for f in fails), fails


def test_check_rejects_a_missing_or_malformed_date(capsys):
    for bad in (None, "", "26 November 2026", "2026/11/26"):
        snap = copy.deepcopy(_snap())
        if bad is None:
            snap.pop("audited_at", None)
        else:
            snap["audited_at"] = bad
        rc, fails, out = _fails(capsys, snap)
        assert rc == 1, bad
        assert any("audited_at" in f or "no audited_at" in f for f in fails), (bad, fails)


def test_the_page_prints_the_snapshot_date(capsys):
    snap = _snap()
    doc = open(os.path.join(HERE, "docs", "COMPETITOR-GATE-PARITY.md"), encoding="utf-8").read()
    assert snap["audited_at"] in doc, "the page does not print the date the snapshot was measured"


def test_refresh_is_what_stamps_the_date():
    src = open(os.path.join(HERE, "tools", "competitor_gate_parity.py"), encoding="utf-8").read()
    body = src.split("def refresh(snap, cache):", 1)[1].split("\ndef ", 1)[0]
    assert 'snap["audited_at"]' in body and 'snap["measured_at"]' in body, (
        "refresh() must record when it measured; otherwise the table keeps an older date"
    )
