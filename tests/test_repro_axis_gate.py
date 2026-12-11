"""The score gate: no number may sit next to an unmeasured state.

Round 57 found the disease on one row (the 4/4 third-party vector set carried
url=null, so the only competitor ahead of us was the only row nobody could
re-open). This pins the cure, and it pins both directions: a failed clone is
NOT a zero, and a scored row MUST have been opened.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "repro_axis.py"
sys.path.insert(0, str(ROOT / "tools"))

import repro_axis  # noqa: E402


def _row(**kw):
    base = {"name": "r", "url": "https://github.com/o/r", "status": "OK", "score": 2}
    base.update(kw)
    return base


def test_a_scored_measured_row_passes():
    assert repro_axis.gate_rows([_row()]) == []


def test_a_score_next_to_a_null_url_is_a_violation():
    bad = repro_axis.gate_rows([_row(url=None, score=4)])
    assert any("no url recorded" in b for b in bad), bad


def test_a_failed_clone_may_not_carry_a_zero():
    # the old code returned CLONE_FAILED with no score, but down-stream tables
    # printed 0 anyway; a 0 that came from a timeout reads like a finding.
    bad = repro_axis.gate_rows([_row(status="NOT_REACHABLE", score=0)])
    assert any("only OK rows may carry a score" in b for b in bad), bad


def test_unmeasured_rows_are_allowed_when_the_score_is_null():
    rows = [_row(status="NOT_REACHABLE", score=None),
            _row(status="NO_PUBLIC_ADDRESS", score=None, url=None)]
    assert repro_axis.gate_rows(rows) == [], "not-yet-measured rows must not be rejected for being honest"


def test_a_bad_url_is_not_a_zero(tmp_path):
    """A clone that never happened must not be reported as 'this repo scores 0'."""
    m = repro_axis.measure("file:///nonexistent/definitely-not-a-repo", "main", tmp_path / "x")
    assert m["status"] in ("NOT_REACHABLE", "ERROR")
    assert m["score"] is None, m


def test_a_leftover_work_directory_does_not_kill_the_row(tmp_path, monkeypatch):
    """Windows locks .git/objects/pack for a moment; rmtree then raised and the
    row came back as ERROR. The fallback must clone beside the stale directory."""
    stale = tmp_path / "repo"
    stale.mkdir()
    (stale / "leftover").write_text("x", encoding="utf-8")
    monkeypatch.setattr(repro_axis.shutil, "rmtree", lambda *a, **k: None)
    _ok, _err, used = repro_axis.clone("file:///nonexistent/nothing", "main", stale)
    assert Path(used) != stale, "clone reused a directory it could not clear"


def test_a_score_outside_the_ruler_is_a_violation():
    bad = repro_axis.gate_rows([_row(score=5)])
    assert any("outside 0..4" in b for b in bad), bad


def test_the_cli_gate_catches_the_2026_12_01_receipt(tmp_path):
    receipt = tmp_path / "old.json"
    receipt.write_text(json.dumps({"rows": [
        {"name": "uibc-core", "url": "https://github.com/zhaoxinghua09-cell/uibc-core",
         "status": "OK", "score": 3},
        {"name": "ccs-vectors", "url": None, "status": "OK", "score": 4},
    ]}), encoding="utf-8")
    r = subprocess.run([sys.executable, str(TOOL), "--gate", str(receipt)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 2, (r.returncode, r.stdout, r.stderr)
    assert "ccs-vectors" in r.stdout and "FAIL" in r.stdout


def test_the_cli_gate_exits_zero_on_a_clean_receipt(tmp_path):
    receipt = tmp_path / "ok.json"
    receipt.write_text(json.dumps({"rows": [_row()]}), encoding="utf-8")
    r = subprocess.run([sys.executable, str(TOOL), "--gate", str(receipt)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    assert "PASS" in r.stdout
