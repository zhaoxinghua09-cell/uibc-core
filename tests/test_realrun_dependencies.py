"""A real run is only worth as much as the dependency state it was run against.

These tests hold the record to the same rule it asks of every number on the
page: say which dependencies, or say you cannot. The three digitalbazaar
repositories have no lockfile at their pin, so their installs are resolved from
semver ranges - a re-run next month may resolve differently. The page has to
carry that, and the gate has to refuse a record that quietly claims otherwise.
"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import parity_realrun as pr  # noqa: E402


def _fixture():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    rec = json.load(open(os.path.join(root, "docs", "competitor-realrun.json"), encoding="utf-8"))
    snap = json.load(open(os.path.join(root, "docs", "competitor-parity.json"), encoding="utf-8"))
    page = open(os.path.join(root, "docs", "COMPETITOR-REALRUN.md"), encoding="utf-8").read()
    return rec, snap, page


def _pinned_row(rec):
    for r in rec["records"]:
        if r.get("lockfile"):
            return r
    raise AssertionError("no pinned run in the fixture")


def test_every_run_records_a_dependency_lock_or_an_explicit_none():
    rec, _, _ = _fixture()
    for r in rec["records"]:
        assert "lockfile" in r, "%s says nothing about its dependencies" % r["repo"]


def test_the_page_prints_every_lock_it_measured():
    rec, _, page = _fixture()
    for r in rec["records"]:
        if r["lockfile"]:
            assert r["lockfile"]["sha256"][:8] in page, r["repo"]


def test_pinned_runs_are_more_than_one():
    rec, _, _ = _fixture()
    pinned = [r for r in rec["records"] if r["lockfile"]]
    assert len(pinned) >= 4, "the record must be able to show what a pinned install looks like"


def test_gate_is_quiet_on_the_real_record():
    rec, snap, page = _fixture()
    assert pr.check(rec, snap, page) == 0


def test_gate_refuses_a_run_that_omits_its_dependencies():
    rec, snap, page = _fixture()
    bad = copy.deepcopy(rec)
    del _pinned_row(bad)["lockfile"]
    assert pr.check(bad, snap, page) != 0


def test_gate_refuses_a_lock_that_does_not_match_the_pin():
    rec, snap, page = _fixture()
    bad = copy.deepcopy(rec)
    row = _pinned_row(bad)
    row["lockfile"] = dict(row["lockfile"], sha256="0" * 64)
    assert pr.check(bad, snap, page) != 0


def test_gate_refuses_a_page_that_hides_the_lock():
    rec, snap, page = _fixture()
    row = _pinned_row(rec)
    hidden = page.replace(row["lockfile"]["sha256"][:8], "deadbeef")
    assert pr.check(rec, snap, hidden) != 0


def test_gate_refuses_a_run_that_claims_a_lock_the_tarball_lacks():
    rec, snap, page = _fixture()
    bad = copy.deepcopy(rec)
    bare = [r for r in bad["records"] if not r["lockfile"]][0]
    bare["lockfile"] = {"name": "package-lock.json", "sha256": "a" * 64, "bytes": 10}
    page2 = page + "\n" + "a" * 8
    assert pr.check(bad, snap, page2) != 0


def test_a_run_without_a_lockfile_must_be_read_as_unpinned():
    _, _, page = _fixture()
    assert "无锁文件" in page
    assert "没有被钉死" in page
