"""Absence is INCONCLUSIVE; the mistake is the upgrade, not the search."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from uibc_core.absence import (ABSENT_FROM_COPY, INCONCLUSIVE, PRESENT, SCHEMA,
                               absence_state, search)
from uibc_core.merkle import leaf_hash

ROOT = Path(__file__).resolve().parents[1]


def log_of(size):
    return [leaf_hash(i.to_bytes(4, "big")) for i in range(size)]


def test_search_names_the_position():
    leaves = log_of(9)
    where, index = search(leaves[3], leaves)
    assert (where, index) == (PRESENT, 3)


def test_search_reports_absence_from_the_copy_only():
    where, index = search(leaf_hash(b"never-logged"), log_of(9))
    assert where == ABSENT_FROM_COPY
    assert index is None


def test_a_missing_leaf_is_inconclusive_at_every_size():
    for size in (1, 4, 9, 16, 25, 64, 100, 1000, 10000):
        r = absence_state(leaf_hash(b"never-logged"), log_of(size), size)
        assert r["state"] == INCONCLUSIVE
        assert "no Merkle proof" in r["detail"]


def test_absence_has_no_verdict_value():
    import uibc_core.absence as mod
    assert not hasattr(mod, "ABSENT")
    for size in (2, 5, 9):
        assert absence_state(leaf_hash(b"x"), log_of(size), size)["state"] != PRESENT


def test_a_head_larger_than_the_copy_names_the_copy_as_the_reason():
    r = absence_state(leaf_hash(b"never-logged"), log_of(3), 64)
    assert r["state"] == INCONCLUSIVE
    assert "not the log" in r["detail"]


def test_a_grown_log_is_the_other_reason():
    r = absence_state(leaf_hash(b"never-logged"), log_of(9), 9, grew_beyond_copy=True)
    assert r["state"] == INCONCLUSIVE
    assert "appended since" in r["detail"]


def test_a_present_leaf_still_points_at_the_proof_it_needs():
    leaves = log_of(5)
    r = absence_state(leaves[2], leaves, 5)
    assert r["state"] == PRESENT
    assert "worth proving" in r["detail"]


def test_the_schema_is_declared():
    assert absence_state(leaf_hash(b"x"), log_of(2), 2)["schema"] == SCHEMA


def test_the_runner_reports_the_gap():
    out = subprocess.run([sys.executable, "tools/run_absence.py"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    assert "present leaves named: 27/27" in out
    assert "naive says ABSENT 9/9, this module says INCONCLUSIVE 9/9" in out
    assert "claims absence in 3/3 truncated copies, 4/4 grown logs" in out
    assert out.strip().endswith("OK")
