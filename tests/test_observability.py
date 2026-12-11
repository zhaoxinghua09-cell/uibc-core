"""Tests for the observability pack of execution order 21.

The interesting cases are not "does it return a dict". They are: can an edited event
survive, can a missing artifact turn into a green line, and does the gate fail when
the monitor itself is broken.
"""

import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from uibc_core import observability as obs  # noqa: E402


def _anchor():
    return obs.make_event("ADDED", "x", "y", "z") if False else obs.make_event(
        "IDENTITY", "fixture", "test/fixture", "0" * 64)


def test_the_ten_kinds_are_the_ones_the_order_names():
    assert len(obs.KINDS) == 10
    for kind in ("IDENTITY", "AUTHORIZATION", "VERIFICATION", "TEST_RESULT",
                 "EVIDENCE", "RELEASE", "RULE", "SECURITY", "INTEROP", "PUBLISH"):
        assert kind in obs.KINDS


def test_an_event_without_a_source_is_refused():
    with pytest.raises(ValueError):
        obs.make_event("RELEASE", "v1", "", "0" * 64)
    with pytest.raises(ValueError):
        obs.make_event("RELEASE", "", "a", "0" * 64)
    with pytest.raises(ValueError):
        obs.make_event("NOT_A_KIND", "v1", "a", "0" * 64)


def test_event_ids_are_derived_so_a_regeneration_is_not_a_diff():
    a = obs.make_event("IDENTITY", "s", "p", "0" * 64, at="2026-12-11")
    b = obs.make_event("IDENTITY", "s", "p", "0" * 64, at="2026-12-11")
    assert a["event_id"] == b["event_id"]
    assert a["digest"] == b["digest"]


def test_a_missing_date_is_recorded_as_absent_not_invented():
    ev = obs.make_event("IDENTITY", "s", "p", "0" * 64)
    assert ev["at"] is None
    assert ev["at_source"] == "absent"


def test_editing_an_event_is_a_violation():
    evs = obs.chain([_anchor()])
    evs[0]["payload"]["injected"] = True
    assert any(e.startswith("E6") for e in obs.verify_events(evs))


def test_dropping_an_event_breaks_the_chain():
    evs = obs.chain([obs.make_event("IDENTITY", f"s{i}", "p", "0" * 64)
                     for i in range(3)])
    del evs[1]
    assert any(e.startswith("E4") for e in obs.verify_events(evs))


def test_a_backwards_clock_is_a_violation():
    a = obs.make_event("IDENTITY", "a", "p", "0" * 64, at="2026-12-11T00:00:00")
    b = obs.make_event("IDENTITY", "b", "p", "0" * 64, at="1970-01-01T00:00:00")
    errs = obs.verify_events(obs.chain([a, b]))
    assert any(e.startswith("E5") for e in errs)


def test_a_duplicate_id_is_a_violation():
    a = obs.make_event("IDENTITY", "s", "p", "0" * 64, at="2026-12-11")
    errs = obs.verify_events(obs.chain([a, dict(a)]))
    assert any(e.startswith("E3") for e in errs)


def test_an_undated_event_must_say_why_it_is_undated():
    ev = obs.make_event("IDENTITY", "s", "p", "0" * 64)
    ev.pop("at_source")
    ev["digest"] = obs.event_digest(ev)
    assert any("does not say why" in e for e in obs.verify_events([ev]))


def test_ingest_reads_real_artifacts_and_seals_the_chain():
    evs = obs.ingest(ROOT)
    assert evs, "no events were ingested from the repository"
    assert obs.verify_events(evs) == []
    for ev in evs:
        assert ev["source"]["path"]
        assert ev["source"]["sha256"]
        assert os.path.exists(os.path.join(ROOT, ev["source"]["path"]))


def test_ingest_is_deterministic():
    a = obs.ingest(ROOT)
    b = obs.ingest(ROOT)
    assert [e["event_id"] for e in a] == [e["event_id"] for e in b]
    assert [e["digest"] for e in a] == [e["digest"] for e in b]


def test_a_missing_artifact_produces_no_event():
    evs = obs.ingest(os.path.join(ROOT, "__nothing_here__"))
    assert evs == []


def test_components_without_their_record_are_reported_missing():
    rows = obs.component_state(os.path.join(ROOT, "__nothing_here__"))
    assert len(rows) == 6
    assert all(not r["present"] for r in rows)


def test_a_release_without_provenance_raises_the_alert():
    assert obs._a4_fires([obs.make_event(
        "RELEASE", "r", "p", "0" * 64, {"provenance": {"status": "ABSENT"}})])


def test_a_release_with_provenance_does_not():
    assert not obs._a4_fires([obs.make_event(
        "RELEASE", "r", "p", "0" * 64, {"provenance": {"status": "SIGNED"}})])


def test_rules_never_pass_without_a_file():
    alerts = obs.evaluate_alerts(os.path.join(ROOT, "__nothing_here__"), [])
    assert len(alerts) == 9
    assert all(a["state"] == "UNKNOWN" for a in alerts)
    assert all(a["evidence"] for a in alerts)


def test_every_alert_state_is_one_of_three():
    for a in obs.evaluate_alerts(ROOT, obs.ingest(ROOT)):
        assert a["state"] in ("PASS", "ALERT", "UNKNOWN")


def test_no_aggregate_score_is_produced():
    v = obs.verdict(obs.ingest(ROOT), obs.evaluate_alerts(ROOT), [], [])
    assert "score" not in json.dumps(v).lower().split("no_composite")[0]


def test_the_monitor_tests_itself_and_passes():
    tests = obs.self_test(ROOT)
    assert len(tests) >= 7
    failed = [t for t in tests if not t["ok"]]
    assert not failed, failed


def test_an_incident_with_an_empty_field_names_it():
    inc = obs.incident(incident_id="INC-1", severity="P2")
    assert "root_cause" in inc["gaps"]
    assert "incident_id" not in inc["gaps"]


def test_the_shipped_incident_ledger_has_all_ten_fields():
    data = json.load(open(os.path.join(ROOT, "governance", "incidents.json"),
                          encoding="utf-8"))
    assert data["incidents"], "the ledger should record the real 2026-12-10 outage"
    for inc in data["incidents"]:
        missing = [f for f in obs.INCIDENT_FIELDS if not inc.get(f)]
        assert not missing, (inc["incident_id"], missing)


def test_a_trend_needs_two_points():
    one = {"points": [{"events": 3, "alerts": 0, "unknown": 2, "interop_dead": 0}]}
    assert all(t["state"] == "UNKNOWN" for t in obs.trends(one).values())
    two = {"points": one["points"] * 2}
    assert obs.trends(two)["test_pass_rate"]["state"] == "MEASURED"


def _fixture(tmp_path):
    """A small tree with the artifacts the gate reads, so a test run cannot rewrite
    a tracked page. The gate writes relative to its root; pointing it at a copy is
    the difference between testing it and changing the repository under test."""
    root = tmp_path / "repo"
    (root / "governance").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "governance" / "releases.json").write_text(json.dumps({"releases": [
        {"tag": "v0.1", "version": "0.1", "commit": "abc",
         "provenance": {"status": "SIGNED"}}]}), encoding="utf-8")
    (root / "governance" / "transparency-report.json").write_text(
        json.dumps({"entries": 1, "root": "00", "append_only": True, "witnesses": 0}),
        encoding="utf-8")
    (root / "governance" / "published-identities.json").write_text(
        json.dumps({"declared": [{"value": "a@b"}]}), encoding="utf-8")
    return root


def test_the_gate_writes_and_then_checks_clean(tmp_path):
    root = _fixture(tmp_path)
    subprocess.run([sys.executable, os.path.join("tools", "observability_gate.py"),
                    "--root", str(root)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    # The fixture is thinner than the real repository, so the verdict may be
    # ATTENTION; what must hold is that a second pass sees the tree it just wrote.
    assert (root / "governance" / "observability-report.json").exists()
    chk = subprocess.run([sys.executable, os.path.join("tools", "observability_gate.py"),
                          "--root", str(root), "--check"], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert chk.returncode == 0, chk.stdout + chk.stderr
    assert "STALE" not in chk.stdout


def test_a_missing_artifact_degrades_instead_of_passing(tmp_path):
    root = tmp_path / "empty"
    (root / "governance").mkdir(parents=True)
    subprocess.run([sys.executable, os.path.join("tools", "observability_gate.py"),
                    "--root", str(root)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    rep = json.load(open(root / "governance" / "observability-report.json",
                         encoding="utf-8"))
    # Nothing to observe is not health. With every source absent the verdict may fall
    # to BROKEN as well as ATTENTION; what it may never be is OK.
    assert rep["verdict"]["state"] in ("ATTENTION", "BROKEN")
    assert len(rep["verdict"]["components_missing"]) == 6


def test_the_gate_refuses_to_call_a_degraded_monitor_ok(tmp_path):
    # Also pointed at a copy: --require-ok still writes before it judges, and a
    # judge that edits the repository it is judging is the defect this test file
    # was fixed for.
    root = _fixture(tmp_path)
    out = subprocess.run([sys.executable, os.path.join("tools", "observability_gate.py"),
                          "--root", str(root), "--require-ok"], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    # A published release with ABSENT provenance is a standing alert, so "OK" is not
    # available. The gate must say so rather than print it.
    assert out.returncode == 2, out.stdout + out.stderr
    assert "NOT OK" in out.stdout