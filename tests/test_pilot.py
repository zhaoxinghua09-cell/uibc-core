"""Order 20: a trial with a blank fact is not a trial, and a pilot with eight
of nine is not a pilot. These tests hold the schema to that."""
import importlib.util
import json
import os

import pytest

from uibc_core import adoption as A
from uibc_core import pilot as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "pilot_gate_for_tests", os.path.join(ROOT, "tools", "pilot_gate.py"))
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)


def test_a_trial_needs_all_five_facts():
    with pytest.raises(ValueError):
        P.trial("agent_team", "ship an agent", "pip in a venv", "", "worked")


def test_a_trial_with_an_unknown_kind_is_rejected():
    with pytest.raises(ValueError):
        P.trial("random_person", "x", "y", "z", "w")


def test_a_complete_trial_is_stored_with_its_date():
    t = P.trial("university", "grade student submissions", "lab machine", "none", "passed")
    assert t["kind"] == "university" and t["recorded"]


def test_a_pilot_with_eight_of_nine_is_not_complete():
    p = P.pilot("acme", scenario="s", deployment_record="d", version_and_config="v",
                risk_assessment="r", permission_boundary="p", test_and_run_log="l",
                incident_record="i", user_feedback="f")
    assert p["complete"] is False
    assert p["gaps"] == ["exit_and_erasure"]


def test_a_pilot_with_all_nine_is_complete():
    p = P.pilot("acme", scenario="s", deployment_record="d", version_and_config="v",
                risk_assessment="r", permission_boundary="p", test_and_run_log="l",
                incident_record="i", user_feedback="f", exit_and_erasure="e")
    assert p["complete"] is True and p["gaps"] == []


def test_no_pilots_means_no_pilot():
    assert P.verdict([])["state"] == P.NO_PILOT


def test_an_incomplete_pilot_blocks_the_verdict():
    p = P.pilot("acme", scenario="s")
    v = P.verdict([p])
    assert v["state"] == P.PILOT_INCOMPLETE and v["reasons"]


def test_operations_without_an_sla_says_none_rather_than_blank():
    doc = P.operations("1.0", maintainer="a", support_window="b", security_response="c",
                       sla="none", migration_note="d", backup_and_restore="e",
                       end_of_life_notice="f")
    assert doc["complete"] is True


def test_operations_missing_an_answer_names_it():
    doc = P.operations("1.0", maintainer="a")
    assert "security_response" in doc["gaps"] and not doc["complete"]


def test_independence_counts_only_outsiders():
    trials = [
        {"who": "maintainer"}, {"who": ""}, {"who": "Prof. Li"},
    ]
    assert P.independence(trials) == 1


def test_summarise_says_zero_trials_even_when_the_record_is_clean():
    assert "trials=0" in P.summarise([], [], {"1.0": {"complete": True}})


# --- the eight operating numbers ---------------------------------------------

def _ledger(value=0, party="", ident="ADOPT-10"):
    rows = {ident: {"id": ident, "value": value, "party": party, "label": "x",
                    "evidence": [{"ref": "governance/x.json", "note": "n"}]}}
    return {"metrics": list(rows.values())}


def test_a_missing_ledger_row_becomes_unknown_not_zero():
    m = A.metrics_from_ledger(_ledger())
    by = {x["metric"]: x for x in m}
    assert by["external_deployments"]["status"] == A.ZERO
    assert by["third_party_implementations"]["status"] == A.UNKNOWN


def test_a_positive_value_is_measured():
    m = A.metrics_from_ledger(_ledger(value=3))
    by = {x["metric"]: x for x in m}
    assert by["external_deployments"]["status"] == A.MEASURED


def test_adoption_is_not_established_by_one_deployment():
    doc = {"metrics": [
        {"id": "ADOPT-10", "value": 1, "party": "", "evidence": [{"ref": "a"}]},
        {"id": "ADOPT-03", "value": 1, "party": "", "evidence": [{"ref": "b"}]},
        {"id": "ADOPT-06", "value": 1, "party": "maintainer", "evidence": [{"ref": "c"}]},
    ]}
    v = A.verdict(A.metrics_from_ledger(doc))
    assert v["established"] is False
    assert any("non-maintainer" in r for r in v["reasons"])


def test_adoption_is_established_only_with_an_outside_run():
    doc = {"metrics": [
        {"id": "ADOPT-10", "value": 1, "party": "", "evidence": [{"ref": "a"}]},
        {"id": "ADOPT-03", "value": 1, "party": "", "evidence": [{"ref": "b"}]},
        {"id": "ADOPT-06", "value": 2, "party": "Prof. Li", "evidence": [{"ref": "c"}]},
    ]}
    v = A.verdict(A.metrics_from_ledger(doc))
    assert v["established"] is True


def test_the_summary_never_prints_a_number_it_does_not_have():
    line = A.summarise(A.metrics_from_ledger({"metrics": []}))
    assert "ADOPTION NOT_MET" in line and "deployments=UNKNOWN" in line


# --- the gate ----------------------------------------------------------------

def _gate(tmp_path, monkeypatch, trials=(), pilots=(), releases=None, ledger=None):
    repo = tmp_path
    (repo / "governance").mkdir()
    (repo / "docs").mkdir()
    (repo / "governance" / "trials.json").write_text(
        json.dumps({"trials": list(trials)}), encoding="utf-8")
    (repo / "governance" / "pilots.json").write_text(
        json.dumps({"pilots": list(pilots)}), encoding="utf-8")
    (repo / "governance" / "operations.json").write_text(
        json.dumps({"releases": releases or {}}), encoding="utf-8")
    (repo / "governance" / "adoption.json").write_text(
        json.dumps(ledger or {"metrics": []}), encoding="utf-8")
    for name in ("TRIALS", "PILOTS", "OPS", "REPORT", "PAGE", "LEDGER"):
        monkeypatch.setattr(G, name, str(getattr(G, name).replace(G.HERE, str(repo))))
    return repo


def test_an_empty_record_still_passes_and_says_no_pilot(tmp_path, monkeypatch, capsys):
    _gate(tmp_path, monkeypatch)
    code, rep = G.check()
    out = capsys.readouterr().out
    assert code == 0 and rep["state"] == P.NO_PILOT
    assert "PILOT OK" in out and rep["state"] == P.NO_PILOT


def test_a_pilot_naming_a_missing_document_is_caught(tmp_path, monkeypatch, capsys):
    pilot = {"name": "acme", "scenario": "s", "deployment_record": "does/not/exist.md",
             "version_and_config": "v", "risk_assessment": "r", "permission_boundary": "p",
             "test_and_run_log": "l", "incident_record": "i", "user_feedback": "f",
             "exit_and_erasure": "e"}
    _gate(tmp_path, monkeypatch, pilots=[pilot])
    code, rep = G.check()
    assert code == 1 and any("not here" in p for p in rep["problems"])


def test_a_trial_missing_a_fact_is_caught(tmp_path, monkeypatch):
    _gate(tmp_path, monkeypatch, trials=[{"kind": "agent_team", "scenario": "s"}])
    code, rep = G.check()
    assert code == 1 and any("trial[0]" in p for p in rep["problems"])


def test_require_pilot_fails_while_none_exists(tmp_path, monkeypatch):
    _gate(tmp_path, monkeypatch)
    assert G.main(["--require-pilot"]) == 1


def test_a_complete_pilot_makes_require_pilot_pass(tmp_path, monkeypatch):
    pilot = P.pilot("acme", scenario="s", deployment_record="r", version_and_config="v",
                    risk_assessment="r", permission_boundary="p", test_and_run_log="l",
                    incident_record="i", user_feedback="f", exit_and_erasure="e")
    _gate(tmp_path, monkeypatch, pilots=[pilot])
    assert G.main(["--require-pilot"]) == 0


def test_the_gate_reports_the_adoption_line_from_the_ledger(tmp_path, monkeypatch, capsys):
    _gate(tmp_path, monkeypatch, ledger=_ledger(value=0))
    G.check()
    out = capsys.readouterr().out
    assert "ADOPTION NOT_MET" in out and "deployments=ZERO" in out