"""Four pages summarise the competitor snapshot, and each prints a date.

Nothing compared those dates to the snapshot's, so on 2026-12-09
docs/PARITY-SENSITIVITY.md could be backdated to 2026-11-26 by hand and
`parity_sensitivity.py --check` still printed SENSITIVITY OK. The same day,
docs/competitor-realrun.json was still dated 2026-11-26 while the snapshot it
summarises had moved to 2026-12-09 -- 11 days of drift, unnoticed.

The rule these tests hold: every derived record carries both the day its own
numbers were taken (`audited_at`) and the date of the snapshot it was read
against (`snapshot_audited_at`); the second must equal the snapshot's date, and
the page must print both.
"""

from __future__ import annotations

import copy
import importlib
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

SNAPSHOT = os.path.join(ROOT, "docs", "competitor-parity.json")

TARGETS = [
    ("parity_sensitivity", "docs/parity-sensitivity.json", "docs/PARITY-SENSITIVITY.md", "DOC"),
    ("parity_d3_bracket", "docs/parity-d3-bracket.json", "docs/D3-BRACKET.md", "PAGE"),
    ("parity_evidence_lines", "docs/competitor-evidence-lines.json", "docs/COMPETITOR-EVIDENCE-LINES.md", "PAGE"),
    ("parity_realrun", "docs/competitor-realrun.json", "docs/COMPETITOR-REALRUN.md", "PAGE"),
]


def _snap():
    return json.load(open(SNAPSHOT, encoding="utf-8"))


def _mod(name):
    return importlib.import_module(name)


def _rec(name):
    return json.load(open(os.path.join(ROOT, "docs", name.split("docs/")[-1]), encoding="utf-8"))


@pytest.mark.parametrize("mod_name,rec_path,page_path,page_var", TARGETS)
def test_record_names_the_snapshot_it_was_read_against(mod_name, rec_path, page_path, page_var):
    rec = _rec(rec_path)
    assert rec.get("snapshot_audited_at") == _snap()["audited_at"], (
        "%s was read against %r but docs/competitor-parity.json is dated %r"
        % (rec_path, rec.get("snapshot_audited_at"), _snap()["audited_at"]))


@pytest.mark.parametrize("mod_name,rec_path,page_path,page_var", TARGETS)
def test_the_page_prints_both_dates(mod_name, rec_path, page_path, page_var, capsys):
    mod = _mod(mod_name)
    assert mod.check() == 0, "%s --check does not pass on the shipped files" % mod_name
    rec = _rec(rec_path)
    page = open(os.path.join(ROOT, page_path), encoding="utf-8").read()
    assert _snap()["audited_at"] in page
    if rec["audited_at"] != _snap()["audited_at"]:
        assert rec["audited_at"] in page, (
            "%s was taken on %s and the page must say so, not only the snapshot's date"
            % (rec_path, rec["audited_at"]))


@pytest.mark.parametrize("mod_name,rec_path,page_path,page_var", TARGETS)
def test_check_refuses_a_record_read_against_another_snapshot(
        mod_name, rec_path, page_path, page_var, tmp_path, monkeypatch, capsys):
    mod = _mod(mod_name)
    rec = copy.deepcopy(_rec(rec_path))
    rec["snapshot_audited_at"] = "2026-11-26"
    bad = tmp_path / "rec.json"
    bad.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(mod, "RECORD", str(bad))
    rc = mod.check()
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "different table" in out, out


@pytest.mark.parametrize("mod_name,rec_path,page_path,page_var", TARGETS)
def test_check_refuses_a_page_that_dropped_the_date(
        mod_name, rec_path, page_path, page_var, tmp_path, monkeypatch, capsys):
    mod = _mod(mod_name)
    page = open(os.path.join(ROOT, page_path), encoding="utf-8").read()
    page = page.replace(_snap()["audited_at"], "2026-11-26")
    bad = tmp_path / "page.md"
    bad.write_text(page, encoding="utf-8")
    monkeypatch.setattr(mod, page_var, str(bad))
    rc = mod.check()
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "does not print" in out, out


def test_the_realrun_page_does_not_claim_its_runs_are_from_the_newer_snapshot():
    """The real runs were made 2026-11-26; the page must not now read as 12-09 runs."""
    rec = _rec("docs/competitor-realrun.json")
    page = open(os.path.join(ROOT, "docs", "COMPETITOR-REALRUN.md"), encoding="utf-8").read()
    assert rec["audited_at"] != rec["snapshot_audited_at"], (
        "this test only means something while the runs predate the snapshot")
    assert "真跑于 %s" % rec["audited_at"] in page
    assert "本页对照的竞品快照为 %s" % rec["snapshot_audited_at"] in page
