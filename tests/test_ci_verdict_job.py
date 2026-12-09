"""The run judges itself, and the wiring cannot quietly lose a job.

Round 62: `verdict` is a last job that takes the workflow's own `needs` map and sorts
every job into green / declared-skip / not-judged / red. These tests hold two things:
the tool's view-from-inside behaviour, and the fact that a newly added job must be
added to `needs:` or the gate stops covering the run.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import job_verdicts  # noqa: E402

CI = os.path.join(ROOT, ".github", "workflows", "ci.yml")
DECLARED = ["reseal-gate", "pin-recompute", "chase-nightly"]


def workflow():
    with open(CI, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def test_every_other_job_is_in_needs():
    doc = workflow()
    jobs = doc["jobs"]
    verdict = jobs["verdict"]
    covered = set(verdict["needs"])
    others = set(jobs) - {"verdict"}
    assert covered == others, (
        "jobs missing from verdict.needs: %s | jobs listed but not defined: %s"
        % (sorted(others - covered), sorted(covered - others)))


def test_the_verdict_job_runs_even_when_another_job_failed():
    assert workflow()["jobs"]["verdict"]["if"] == "always()"


def test_the_verdict_job_declares_the_three_design_skips():
    # Round 62: the declaration lives in `make ci-verdicts`, so a person running the
    # verdict by hand and the job use one line. The step here only calls the target.
    steps = workflow()["jobs"]["verdict"]["steps"]
    run = " ".join(s["run"] for s in steps if "ci-verdicts" in s.get("run", ""))
    assert "make ci-verdicts" in run
    with open(os.path.join(ROOT, "Makefile"), encoding="utf-8") as fh:
        make = fh.read()
    for name in DECLARED:
        assert "--expect-skip %s" % name in make, name


def test_a_run_that_was_only_cancelled_is_not_made_red_by_the_gate():
    # The gate keeps 3 distinct from 1; 3 becomes a warning, 1 fails. The code arrives
    # in a file, not in make's exit status - see the next test for why.
    steps = workflow()["jobs"]["verdict"]["steps"]
    say = [s["run"] for s in steps if "::warning::" in s.get("run", "")]
    assert say, "no step turns 3 into a warning"
    assert '"$rc" -eq 3' in say[0] and 'exit "$rc"' in say[0]
    assert "verdicts.rc" in say[0], "the code is not read back from the file the target wrote"


def test_the_target_carries_the_code_because_make_loses_it():
    """GNU make returns 2 for any failing recipe, so `make` alone cannot say 3.

    Measured here rather than assumed: a recipe exiting 3 and a recipe exiting 1 both
    come back as 2. That is the distinction this whole job exists to keep, so the target
    writes `verdicts.rc` and exits 0, and the workflow reads the file.
    """
    make_bin = shutil.which("make")
    if not make_bin:
        pytest.skip("no make binary on this machine, so GNU make's flattening cannot be measured here")
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "Makefile"), "w", encoding="utf-8") as fh:
            fh.write('three:\n\t@sh -c "exit 3"\none:\n\t@sh -c "exit 1"\n')
        for target, wanted in (("three", 2), ("one", 2)):
            rc = subprocess.run([make_bin, "-s", target], cwd=d,
                                capture_output=True).returncode
            assert rc == wanted, "make did not flatten %s to %d" % (target, wanted)
    with open(os.path.join(ROOT, "Makefile"), encoding="utf-8") as fh:
        block = fh.read().split("\nci-verdicts:", 1)[1].split("\n\n", 1)[0]
    assert "verdicts.rc" in block and "cat verdicts.txt" in block


def test_from_needs_sees_the_same_shapes_as_the_api():
    needs = {"test": {"result": "success"}, "test-macos": {"result": "cancelled"},
             "reseal-gate": {"result": "skipped"}, "lint": {"result": "failure"}}
    doc = job_verdicts.verdicts(job_verdicts.from_needs(needs), DECLARED)
    assert doc["counts"] == {"green": 1, "not-judged": 1, "red": 1, "declared-skip": 1}
    assert doc["code"] == 1, "a failure among the needs is still red"
    row = [r for r in doc["rows"] if r["job"] == "test-macos"][0]
    assert row["verdict"] == "not-judged" and "never run here" in row["why"]


def test_from_needs_says_that_it_cannot_see_a_runner():
    needs = {"test-macos": {"result": "cancelled"}, "test": {"result": "success"}}
    doc = job_verdicts.verdicts(job_verdicts.from_needs(needs), [])
    assert doc["code"] == 3
    assert "no runner" in doc["rows"][0]["why"]


def test_the_command_accepts_a_needs_file_and_keeps_exit_three():
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump({"test": {"result": "success"}, "test-macos": {"result": "cancelled"}}, fh)
        path = fh.name
    try:
        proc = subprocess.run([sys.executable, "tools/job_verdicts.py", "--from-needs", path],
                              cwd=ROOT, capture_output=True, text=True)
        assert proc.returncode == 3, proc.stdout + proc.stderr
        assert "JOB-VERDICTS: 2 job(s)" in proc.stdout
    finally:
        os.unlink(path)


def test_one_view_at_a_time():
    proc = subprocess.run([sys.executable, "tools/job_verdicts.py", "x.json", "--from-needs", "y.json"],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 2
    assert "usage:" in proc.stderr + proc.stdout
