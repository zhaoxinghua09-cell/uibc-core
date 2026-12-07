"""The reseal plan is read by a job now; the job must not turn normal staleness into a wall.

Two things are asserted, and the difference between them is the whole point:

  * **stale is spoken, not raised.** A plan with three stale files exits 0 and prints a
    warning. If this ever starts failing, the check has become "you may only merge a
    resealed tree", which is a rule about workflow dressed as a rule about evidence.
  * **a plan that writes is a failure.** `writes: true` means the tool that tells you what
    to do next is also editing the tree you are confused about. That is a fact about the
    tool and it exits 1.
"""
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "reseal_plan_gate.py")


def _run(tmp_path, plan, raw=None):
    path = tmp_path / "plan.json"
    path.write_text(raw if raw is not None else json.dumps(plan), encoding="utf-8")
    return subprocess.run([sys.executable, TOOL, "--plan-file", str(path)],
                          capture_output=True, text=True)


def test_a_stale_plan_speaks_and_exits_zero(tmp_path):
    r = _run(tmp_path, {"head": "abc", "ok": False, "stale": ["index", "trust"],
                        "blocked": ["matrix"], "writes": False, "steps": []})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "::warning title=Reseal outstanding::2" in r.stdout
    assert "writes=False" in r.stdout


def test_a_clean_plan_says_so_and_exits_zero(tmp_path):
    r = _run(tmp_path, {"head": "abc", "ok": True, "stale": [], "blocked": [],
                        "writes": False, "steps": []})
    assert r.returncode == 0
    assert "stale=0" in r.stdout
    assert "::warning" not in r.stdout


def test_a_plan_that_writes_is_a_failure(tmp_path):
    r = _run(tmp_path, {"head": "abc", "ok": True, "stale": [], "blocked": [],
                        "writes": True, "steps": []})
    assert r.returncode == 1
    assert "::error title=--plan writes::" in r.stdout


def test_a_missing_writes_key_is_not_assumed_safe(tmp_path):
    """Absent is not false. A plan that does not say cannot claim it does not write."""
    r = _run(tmp_path, {"head": "abc", "ok": True, "stale": [], "blocked": [], "steps": []})
    assert r.returncode == 1


def test_output_that_is_not_json_is_a_failure(tmp_path):
    r = _run(tmp_path, None, raw="REBUILD OK\n")
    assert r.returncode == 1
    assert "::error title=The plan is not JSON::" in r.stdout


def test_the_steps_are_printed_so_the_log_is_actionable(tmp_path):
    r = _run(tmp_path, {"head": "abc", "ok": True, "stale": [], "blocked": [], "writes": False,
                        "steps": [{"order": 1, "run": "python3 tools/rebuild.py --all"},
                                  {"order": 2, "run": "python3 tools/rebuild.py --stable"}]})
    assert "next 1: python3 tools/rebuild.py --all" in r.stdout
    assert "next 2: python3 tools/rebuild.py --stable" in r.stdout


@pytest.mark.skipif(
    not os.path.isfile(os.path.join(ROOT, ".github", "workflows", "ci.yml")),
    reason="sdist does not ship .github/workflows; repo-only guard")
def test_the_workflow_actually_calls_it():
    """A gate that no job runs is the defect this round set out to fix, one level up."""
    text = open(os.path.join(ROOT, ".github", "workflows", "ci.yml"), encoding="utf-8").read()
    # Since 2026-12-07 the reading is reached through `make ci-docs-claims`, so the yml no
    # longer spells the tool out. Both spellings are the same promise; a third one - a
    # step that re-implements the reading - is what the second assertion rejects.
    if "python tools/reseal_plan_gate.py" not in text:
        makefile = open(os.path.join(ROOT, "Makefile"), encoding="utf-8").read()
        assert "make ci-docs-claims" in text, (
            "no CI step calls the reseal-plan reading, by either spelling")
        target = re.search(r"(?m)^ci-docs-claims:\n((?:\t.*\n)+)", makefile)
        assert target and "tools/reseal_plan_gate.py" in target.group(1), (
            "ci-docs-claims does not run tools/reseal_plan_gate.py")
    runs = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("run:")]
    offending = [r for r in runs if "--plan --json" in r or "python - <<" in r]
    assert not offending, (
        "the workflow re-implements the reading instead of calling the tool: %r" % offending)
