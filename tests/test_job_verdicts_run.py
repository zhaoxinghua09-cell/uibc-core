"""Two things round 70 taught, turned into checks that fail by themselves.

1. A run's colour and its jobs' failures are different statements. Run 48333622025 is
   `failure`: 20 success, 3 declared-skip, one leg cancelled with no runner and no step.
   Every step that ran passed. Before round 71 the tool judged the jobs and said nothing
   about the run, so "failure" and "cannot judge" could be read as the same thing by
   anyone who only saw the colour.

2. The number deciding whether a cancellation is a queue statement or a regression was a
   constant inside classify(). 914 seconds in the queue is under one hour, so it is
   "cannot judge"; a number that decides red versus not red belongs in a document with a
   reason, and the document has to disagree with the code loudly if they drift apart.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import job_verdicts  # noqa: E402

WINDOW_DOC = os.path.join(ROOT, "docs", "queue-window.json")


def _window_doc():
    with open(WINDOW_DOC, encoding="utf-8") as fh:
        return json.load(fh)


def test_the_queue_window_is_a_dated_document_not_only_a_constant():
    doc = _window_doc()
    assert doc.get("schema") == "uibc-queue-window/1"
    assert isinstance(doc["window_seconds"], int) and doc["window_seconds"] > 0
    assert doc["why"].strip(), "a threshold that decides red needs a reason beside it"
    assert job_verdicts.queue_window()[0] == doc["window_seconds"], (
        "docs/queue-window.json and what the tool reads have drifted apart")
    for row in doc["measured"]:
        assert 0 < row["queued_seconds"] < doc["window_seconds"], (
            "every measurement must sit inside the window it justifies, or the number is "
            "wider than what was measured without saying so")


def test_the_measured_queue_time_is_judged_and_a_longer_one_is_red():
    """914 s (run 48333622025) is under the declared window; 3601 s is over it."""
    job = {"name": "test-macos", "conclusion": "cancelled", "runner_name": "",
           "started_at": "2026-12-09T15:13:43Z", "completed_at": "2026-12-09T15:28:57Z"}
    assert job_verdicts.classify(job) == (
        "not-judged", "cancelled with no runner named (914s in the queue) - the commit was "
        "never run here")
    longer = dict(job, completed_at="2026-12-09T16:13:44Z")
    assert job_verdicts.classify(longer)[0] == "red"
    # The window is an argument, not a fact about the world: narrowing it turns the same
    # job red without touching the payload, which is what makes it testable.
    assert job_verdicts.classify(job, window=800)[0] == "red"
    assert job_verdicts.classify(job, window=1000)[0] == "not-judged"


def test_a_cancelled_job_that_had_a_runner_is_red_whatever_the_window():
    job = {"name": "test-macos", "conclusion": "cancelled", "runner_name": "macOS-14",
           "started_at": "2026-12-09T15:13:43Z", "completed_at": "2026-12-09T15:28:57Z"}
    assert job_verdicts.classify(job)[0] == "red"


@pytest.mark.parametrize("conclusion,counts,agreement", [
    ("success", {"green": 20}, "agree"),
    ("failure", {"red": 1}, "agree"),
    ("failure", {"green": 19, "declared-skip": 3, "not-judged": 1}, "platform-only"),
    ("success", {"red": 2}, "disagree"),
    ("success", {"unjustified-skip": 1}, "disagree"),
    (None, {"green": 20}, "unknown"),
])
def test_the_run_colour_is_compared_with_the_jobs_and_not_folded_into_them(conclusion, counts,
                                                                           agreement):
    reading = job_verdicts.run_reading(conclusion, counts)
    assert reading["agreement"] == agreement
    assert reading["red_jobs"] == counts.get("red", 0)
    assert reading["reading"]


def test_the_platform_only_case_says_where_the_colour_came_from():
    reading = job_verdicts.run_reading("failure", {"green": 19, "not-judged": 1})
    assert "no job failed" in reading["reading"]
    assert "never ran" in reading["reading"]


def test_the_command_prints_the_run_line_and_keeps_its_exit_code():
    import gzip
    fixture = os.path.join(ROOT, "tests", "fixtures", "jobs", "jobs-48333622025.json.gz")
    with gzip.open(fixture, "rb") as fh:
        raw = fh.read().decode("utf-8")
    d = tempfile.mkdtemp()
    path = os.path.join(d, "jobs.json")
    with open(path, "w", encoding="utf-8") as out:
        out.write(raw)
    try:
        plain = subprocess.run([sys.executable, "tools/job_verdicts.py", path, "--ignore", "verdict",
                                "--declare-from", "docs/volatile-jobs.json"], cwd=ROOT,
                               capture_output=True, text=True)
        withrun = subprocess.run([sys.executable, "tools/job_verdicts.py", path, "--ignore", "verdict",
                                  "--declare-from", "docs/volatile-jobs.json",
                                  "--run-conclusion", "failure"], cwd=ROOT,
                                 capture_output=True, text=True)
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    assert "RUN failure" in withrun.stdout, "the run's own colour is not written down"
    assert "no job failed" in withrun.stdout
    assert "RUN " not in plain.stdout, "a run line appeared without a run conclusion"
    assert plain.returncode == withrun.returncode == 3, (
        "adding the run's colour must not change the judge's exit code")
