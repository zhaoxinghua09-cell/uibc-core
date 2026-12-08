"""The difference between "the code is red" and "no machine ran the code".

Run 48158889935 (round 60, cb49cec): 19 success, 3 skipped, and `test-macos`
`cancelled` with an empty `runner_name` after 901 s in the queue. The run's conclusion
was `failure`. These tests pin the reading that keeps those two apart.
"""

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import job_verdicts  # noqa: E402


def job(name, conclusion, runner=None, started=None, completed=None):
    return {"name": name, "conclusion": conclusion, "runner_name": runner,
            "started_at": started, "completed_at": completed}


MACOS_CANCELLED = job("test-macos", "cancelled", "", "2026-12-08T20:53:20Z", "2026-12-08T21:08:21Z")


def test_a_run_that_was_only_cancelled_for_want_of_a_runner_is_not_a_regression():
    doc = job_verdicts.verdicts([job("test", "success", "4"), MACOS_CANCELLED], [])
    assert doc["counts"] == {"green": 1, "not-judged": 1}
    assert doc["code"] == 3, "cannot judge must not borrow the word regression"
    row = [r for r in doc["rows"] if r["job"] == "test-macos"][0]
    assert row["verdict"] == "not-judged"
    assert "no runner" in row["why"]


def test_a_cancelled_job_that_had_a_runner_is_red():
    doc = job_verdicts.verdicts([job("test-macos", "cancelled", "macOS 14 arm64",
                                     "2026-12-08T20:53:20Z", "2026-12-08T21:08:21Z")], [])
    assert doc["code"] == 1
    assert "had it" in doc["rows"][0]["why"]


def test_a_failure_is_red():
    doc = job_verdicts.verdicts([job("lint", "failure")], [])
    assert doc["code"] == 1 and doc["counts"]["red"] == 1


def test_a_skip_needs_to_be_named():
    undeclared = job_verdicts.verdicts([job("pin-recompute", "skipped")], [])
    assert undeclared["code"] == 1, "a silent skip is a skip nobody agreed to"
    declared = job_verdicts.verdicts([job("pin-recompute", "skipped")], ["pin-recompute"])
    # Declared, so it is not a gap - but it is still not a pass, and the line says so.
    assert declared["code"] == 0
    assert declared["rows"][0]["verdict"] == "declared-skip"


def test_everything_green_exits_zero():
    doc = job_verdicts.verdicts([job("a", "success", "x"), job("b", "success", "y")], [])
    assert doc["code"] == 0 and doc["counts"] == {"green": 2}


def test_a_declared_skip_does_not_make_a_green_run_red_or_unjudged():
    # Run 48181356801: 20 success and the three design skips. That is a run a person
    # may call green, as long as the three are counted as "not a pass".
    doc = job_verdicts.verdicts([job("test", "success", "4"), job("reseal-gate", "skipped")],
                                ["reseal-gate"])
    assert doc["code"] == 0
    assert doc["counts"] == {"green": 1, "declared-skip": 1}
    assert "not a pass" in job_verdicts.render(doc)


def test_a_job_still_running_cannot_be_judged():
    doc = job_verdicts.verdicts([{"name": "test", "status": "queued", "conclusion": None}], [])
    assert doc["code"] == 3
    assert "no conclusion yet" in doc["rows"][0]["why"]


def test_the_command_prints_the_same_verdict_from_a_file():
    dump = {"total_count": 2, "jobs": [job("test", "success", "4"), MACOS_CANCELLED]}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(dump, fh)
        path = fh.name
    try:
        proc = subprocess.run([sys.executable, "tools/job_verdicts.py", path],
                              cwd=ROOT, capture_output=True, text=True)
        assert proc.returncode == 3, proc.stdout + proc.stderr
        assert "JOB-VERDICTS: 2 job(s)" in proc.stdout
        assert "cannot judge" in proc.stdout
    finally:
        os.unlink(path)


def test_the_row_keeps_the_runner_it_saw():
    doc = job_verdicts.verdicts([MACOS_CANCELLED], [])
    assert doc["rows"][0]["runner"] is None and doc["rows"][0]["conclusion"] == "cancelled"
