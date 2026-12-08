"""A grid over interpreters is a fact about the machine, so the machine is declared.

Measured 2026-09-12-09 (round 58): CI run 48112446433 failed on `docs/trust-matrix.json`
moving under a pinned commit, because the same tree was judged on a runner holding three
usable interpreters and on a host holding four. `docs/foreign-to-product.json` records
that grid's `reading_sha256`, so the ledger moved with it.

The answer these tests hold is not "loosen the check". It is: the grid may only be
written on a host that can run *and read the bytes on* every version the pin names; any
other host says so and writes nothing.
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))

import trust_matrix as tm  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_the_pin_names_the_versions_the_grid_claims():
    doc = json.loads((ROOT / "docs" / "py-pin.json").read_text(encoding="utf-8"))
    assert doc["schema"] == "uibc-py-pin/1"
    assert doc["must_run"] == list(tm.VERSIONS)
    # A pin with no reason is a number someone will "tidy" later.
    assert len(doc["why"]) > 80


def test_a_host_without_the_version_cannot_write():
    pin = {"must_run": ["3.10", "3.13"], "sha256": "x"}
    envs = [{"version": "3.10", "ran": True, "ok": True},
            {"version": "3.13", "ran": False, "why_not": "not installed on this host"}]
    r = tm.pin_report(pin, envs)
    assert r["absent"] == ["3.13"]
    assert r["ok"] is False


def test_a_host_that_ran_but_could_not_read_the_bytes_cannot_write_either():
    # The subtler half: the interpreter exists, so "absent" is empty, yet it could not
    # judge - and two hosts like that disagree byte-for-byte depending on site-packages.
    pin = {"must_run": ["3.12", "3.13"], "sha256": "x"}
    envs = [{"version": "3.12", "ran": True, "ok": True},
            {"version": "3.13", "ran": True, "ok": False, "blocked": True}]
    r = tm.pin_report(pin, envs)
    assert r["absent"] == []
    assert r["cannot_judge"] == ["3.13"]
    assert r["ok"] is False


def test_a_complete_host_may_write():
    pin = {"must_run": ["3.12"], "sha256": "x"}
    r = tm.pin_report(pin, [{"version": "3.12", "ran": True, "ok": True, "blocked": False}])
    assert r["ok"] is True and r["absent"] == [] and r["cannot_judge"] == []


def test_the_reading_records_which_pin_it_answers_for():
    # Without this field the committed grid cannot be traced back to a declared set,
    # and the next reader has to guess whether it was made here or on a runner.
    doc = tm.build({}, run=False, pin={"must_run": ["3.10"], "sha256": "abc", "why": "w"})
    assert doc["pin"]["sha256"] == "abc"
    assert doc["pin"]["must_run"] == ["3.10"]
    assert "absent" in doc["pin"] and "cannot_judge" in doc["pin"]
