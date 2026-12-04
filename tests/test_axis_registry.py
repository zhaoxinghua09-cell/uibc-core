"""The registry gate: an object on record may change state, it may not vanish.

The five rows found on 2026-12-01 that had scores and no address (duvera,
useorgx, uibc-bench, UIBC/vectors, scvd) were handled by *dropping* them from
the table. Dropping is not a state change a reader can audit - it looks exactly
like the row was never there. These tests pin the other way: on record or
declared unresolved, never silently absent.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "axis_registry.py"
SNAPSHOT = ROOT / "docs" / "repro-axis-snapshot.json"
REGISTRY = ROOT / "docs" / "axis-registry.json"

sys.path.insert(0, str(ROOT / "tools"))
import axis_registry  # noqa: E402


def _snap():
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))["rows"]


def _reg():
    return json.loads(REGISTRY.read_text(encoding="utf-8"))["objects"]


def test_the_committed_pair_passes_its_own_gate():
    # The counts are not pinned to numbers. A neighbour added to the record is a
    # legitimate change; the earlier literal `20 / 15 / 5` went red on 2026-12-03
    # for exactly that reason, which is the test shouting at the wrong thing -
    # the record grew, the gate still held. What has to hold is the relation:
    # every object on record is counted once, every measured row is in the
    # snapshot, and the unresolved ones are declared as such.
    r = axis_registry.coverage(_snap(), _reg())
    assert r["ok"], r
    reg = _reg()
    assert r["on_record"] == len(reg) == len({o["name"] for o in reg}), r
    assert r["measured_today"] == len(_snap()), r
    assert len(r["unresolved"]) == sum(1 for o in reg if o.get("status") == "unresolved"), r


def test_a_measured_row_cannot_be_dropped_from_the_snapshot():
    rows = [r for r in _snap() if r["name"] != "ccs-vectors(第三方: 守规向量集)"]
    r = axis_registry.coverage(rows, _reg())
    assert r["missing"] == ["ccs-vectors(第三方: 守规向量集)"], r
    assert not r["ok"]


def test_an_unresolved_row_may_be_absent_but_may_not_be_scored():
    # absent is fine
    assert axis_registry.coverage(_snap(), _reg())["ok"]
    # present with a number is not: "cannot open it" and "it scored 2" cannot both hold
    rows = _snap() + [{"name": "useorgx", "url": None, "status": "OK", "score": 2}]
    r = axis_registry.coverage(rows, _reg())
    assert r["scored_while_unresolved"] == ["useorgx"], r
    assert not r["ok"]


def test_a_new_row_cannot_enter_the_snapshot_unregistered():
    rows = _snap() + [{"name": "brand-new-rival", "url": "https://github.com/x/y", "status": "OK", "score": 3}]
    r = axis_registry.coverage(rows, _reg())
    assert r["unregistered"] == ["brand-new-rival"], r


def test_a_measured_entry_without_a_url_is_a_violation():
    reg = [dict(o) for o in _reg()]
    for o in reg:
        if o["name"] == "sigstore":
            o["url"] = None
    r = axis_registry.coverage(_snap(), reg)
    assert "sigstore" in r["url_missing"], r


def test_the_same_object_cannot_be_on_record_twice():
    reg = _reg() + [dict(_reg()[0])]
    r = axis_registry.coverage(_snap(), reg)
    assert r["duplicates"], r


def test_the_ci_workflow_calls_the_registry_gate():
    # Repo-only guard, same reason as the snapshot one: the sdist ships docs/
    # but not .github/ (2026-12-02, sdist-self-check).
    import pytest
    ci = ROOT / ".github" / "workflows" / "ci.yml"
    if not ci.is_file():
        pytest.skip("sdist does not ship .github/workflows; repo-only guard")
    assert "tools/axis_registry.py --check docs/repro-axis-snapshot.json docs/axis-registry.json" in \
        ci.read_text(encoding="utf-8")


def test_the_cli_exits_two_on_a_dropped_row(tmp_path):
    rows = [r for r in _snap() if r["name"] != "aikr(我方)"]
    (tmp_path / "s.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
    r = subprocess.run([sys.executable, str(TOOL), "--check", str(tmp_path / "s.json"), str(REGISTRY)],
                       capture_output=True, text=True)
    assert r.returncode == 2, (r.returncode, r.stdout, r.stderr)
    assert "MISSING" in r.stdout and "FAIL" in r.stdout


def test_the_cli_exits_zero_on_the_committed_pair():
    r = subprocess.run([sys.executable, str(TOOL), "--check", str(SNAPSHOT), str(REGISTRY)],
                       capture_output=True, text=True)
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    assert "PASS" in r.stdout
