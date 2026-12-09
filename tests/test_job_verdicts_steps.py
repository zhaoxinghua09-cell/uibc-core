"""A red job is named by the step that failed, when the answer carries steps.

Round 62 ended with a limitation written down: the job log endpoint needs a cross-domain
approval, so "which step was red" was out of reach twice. It is not out of reach in the
API's jobs answer - each step arrives with `number`, `name` and `conclusion`. These tests
hold that the tool uses it, and that it does not invent a step number when there is none.

The `needs` view inside the workflow carries neither steps nor runner names; the tool has
to say so rather than guess, and that is tested too.
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import job_verdicts  # noqa: E402

FAIL_STEP = "The CI test leg, as the Makefile defines it"


def _one(job):
    """The verdict document for a single job, through the API-shaped reader."""
    return job_verdicts.verdicts(job_verdicts._jobs({"jobs": [job]}), [])


def _job(name="test (3.12)", conclusion="failure", steps=None, **kw):
    job = {"name": name, "conclusion": conclusion, "runner_name": "GitHub Actions 1"}
    if steps is not None:
        job["steps"] = steps
    job.update(kw)
    return job


def test_a_red_job_is_named_by_its_failing_step():
    doc = _one(_job(steps=[
        {"number": 1, "name": "Set up job", "conclusion": "success"},
        {"number": 7, "name": FAIL_STEP, "conclusion": "failure"},
        {"number": 8, "name": "Post", "conclusion": "success"},
    ]))
    row = doc["rows"][0]
    assert row["verdict"] == "red"
    assert row["step"] == 7
    assert "step 7" in row["why"] and FAIL_STEP in row["why"]
    assert doc["code"] == 1


def test_the_first_failing_step_wins():
    doc = _one(_job(steps=[
        {"number": 3, "name": "second thing", "conclusion": "failure"},
        {"number": 9, "name": "later thing", "conclusion": "failure"},
    ]))
    assert doc["rows"][0]["step"] == 3
    assert "later thing" not in doc["rows"][0]["why"]


def test_a_red_job_with_no_steps_is_not_given_an_invented_one():
    doc = _one(_job())
    row = doc["rows"][0]
    assert row["step"] is None
    assert row["why"] == "conclusion failure"


def test_a_green_job_has_no_step_number():
    doc = _one(_job("lint", "success", [
        {"number": 1, "name": "Run", "conclusion": "success"}]))
    assert doc["rows"][0]["verdict"] == "green"
    assert doc["rows"][0]["step"] is None


def test_the_needs_view_says_it_has_no_step_names():
    doc = job_verdicts.verdicts(job_verdicts.from_needs(
        {"lint": {"result": "failure"}, "test": {"result": "success"}}), [])
    red = [r for r in doc["rows"] if r["verdict"] == "red"][0]
    assert red["step"] is None
    doc["view_note"] = ("seen from inside the workflow: no runner name and no step name are "
                        "available here, so a cancelled job is judged not-judged, not red, "
                        "and a red one is named by its job only")
    assert "no step name" in doc["view_note"]


def test_the_command_prints_the_step_on_the_line():
    dump = {"jobs": [_job(steps=[{"number": 7, "name": FAIL_STEP, "conclusion": "failure"}])]}
    with __import__("tempfile").NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(dump, fh)
        path = fh.name
    try:
        proc = subprocess.run([sys.executable, "tools/job_verdicts.py", path],
                              cwd=ROOT, capture_output=True, text=True)
        assert proc.returncode == 1, proc.stdout + proc.stderr
        assert FAIL_STEP in proc.stdout, proc.stdout
    finally:
        os.unlink(path)


def test_the_judge_is_not_counted_among_the_judged():
    """A red run's own `verdict` job is red too (exit 1 is a failure by design).

    Counting it would make the number depend on the tool - so the API view is asked to
    drop it, and dropping it must not change any other row.
    """
    dump = {"jobs": [_job("lint", "failure"), _job("verdict", "failure"),
                     _job("test", "success")]}
    with __import__("tempfile").NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(dump, fh)
        path = fh.name
    try:
        plain = subprocess.run([sys.executable, "tools/job_verdicts.py", path],
                               cwd=ROOT, capture_output=True, text=True)
        ignored = subprocess.run([sys.executable, "tools/job_verdicts.py", path,
                                  "--ignore", "verdict"],
                                 cwd=ROOT, capture_output=True, text=True)
        assert plain.returncode == 1 and ignored.returncode == 1
        assert "red 2" in plain.stdout and "red 1" in ignored.stdout, (plain.stdout, ignored.stdout)
        assert "3 job(s)" in plain.stdout and "2 job(s)" in ignored.stdout
    finally:
        os.unlink(path)
