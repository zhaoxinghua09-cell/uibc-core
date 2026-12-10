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

Round 75 added the third measurement and then found the shallow part of round 71: the
document and the constant both said 3600, so "they are aligned" was true and empty - two
numbers that were never measured, agreeing with each other. The window is 1200 s now, the
fallback carries the same number, and this file asserts that equality and the presence of
all three measurements.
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
    assert doc.get("schema") == "uibc-queue-window/4"  # /1 said 3600, which was never measured
    assert isinstance(doc["window_seconds"], int) and doc["window_seconds"] > 0
    assert doc["why"].strip(), "a threshold that decides red needs a reason beside it"
    assert job_verdicts.queue_window()[0] == doc["window_seconds"], (
        "docs/queue-window.json and what the tool reads have drifted apart")
    for row in doc["measured"]:
        assert 0 < row["queued_seconds"] < doc["window_seconds"], (
            "every measurement must sit inside the window it justifies, or the number is "
            "wider than what was measured without saying so")


def test_the_window_is_derived_from_its_own_measurements():
    """Round 75 wrote "286 s above the widest observation" and still chose 1200 - a round
    number, not a computed one. Round 76 writes the rule down and checks that the number is
    what the rule produces: 1.3 x the widest measurement, ceiling to the next hundred.

    When this goes red the question is not "which number is right" but "was a measurement
    added or removed without re-deriving".
    """
    doc = _window_doc()
    widest = max(row["queued_seconds"] for row in doc["measured"])
    assert job_verdicts.derive_window(doc["measured"]) == doc["window_seconds"], (
        "the document's number is not what its measurements derive: %d vs %d"
        % (doc["window_seconds"], job_verdicts.derive_window(doc["measured"])))
    assert doc["derived"]["widest_measurement"] == widest
    assert doc["derived"]["value_from_rule"] == doc["window_seconds"]
    assert doc["window_seconds"] < 2 * widest, (
        "a window more than twice the widest observation is not derived from anything a "
        "reader can see")
    assert "1.3" in doc["derived"]["rule"], "the factor is not written down in the rule"


def test_the_tool_refuses_a_document_whose_number_does_not_follow_its_rule():
    """A rule that only a test enforces is a rule the reader still has to trust at read time.

    `queue_window()` now recomputes the number from the same file's measurements and exits
    when they disagree, so a hand edit to `window_seconds` fails where it is read, not only
    in CI.
    """
    import pathlib
    import shutil

    doc = _window_doc()
    doc["window_seconds"] = doc["window_seconds"] + 600
    d = tempfile.mkdtemp()
    path = os.path.join(d, "queue-window.json")
    with open(path, "w", encoding="utf-8") as out:
        json.dump(doc, out)
    old = job_verdicts.QUEUE_WINDOW
    job_verdicts.QUEUE_WINDOW = pathlib.Path(path)
    try:
        with pytest.raises(SystemExit) as failed:
            job_verdicts.queue_window()
    finally:
        job_verdicts.QUEUE_WINDOW = old
        shutil.rmtree(d, ignore_errors=True)
    assert "disagree" in str(failed.value), str(failed.value)


def test_the_fallback_constant_is_the_number_in_the_document():
    """Two numbers answering one question is one number too many.

    Round 71 said the constant and the document must agree, and a test compared
    `queue_window()[0]` with the document - which is trivially true whenever the document
    exists, because that function reads the document. The constant was never compared with
    anything. Round 75 moved both to 1200 and compares them directly.
    """
    assert job_verdicts.NO_RUNNER_WINDOW_S == _window_doc()["window_seconds"], (
        "the fallback for a tree without docs/ disagrees with the document: %r vs %r"
        % (job_verdicts.NO_RUNNER_WINDOW_S, _window_doc()["window_seconds"]))


def test_the_window_is_ours_and_the_platforms_timeout_is_a_different_number():
    """Until round 77 the number had two readers and no neighbour: ours, derived from our
    measurements, with nothing to compare it against.

    The platform does publish a queue timeout - 24 hours in the self-hosted runner reference -
    and that is the number this window is *not*. Writing both down, with the source and the
    quotes, is what stops the next round from saying "GitHub gives up at 1200 s" as if the
    platform had said it, and what keeps a future edit from quietly importing the 24-hour
    figure into a judge that is supposed to be skeptical within two pushes.

    It also pins the 60-second re-queue rule: a leg queued for 901 s means either no runner
    matched the labels or the match kept being lost, and the reader can tell which question
    to ask from that number alone.
    """
    doc = _window_doc()
    platform = doc.get("platform")
    assert platform, "the document no longer says which number is the platform's"
    assert platform["source"] == ("https://docs.github.com/en/actions/reference/runners/"
                                  "self-hosted-runners"), platform["source"]
    assert platform["queue_timeout_seconds"] == 24 * 3600, platform["queue_timeout_seconds"]
    assert platform["requeue_after_seconds"] == 60, platform["requeue_after_seconds"]
    quoted = " ".join(platform["quoted"])
    for phrase in ("more than 24 hours", "within 60 seconds", "remain queued until a runner "
                   "comes online"):
        assert phrase in quoted, "the platform block no longer quotes %r" % phrase
    assert doc["window_seconds"] < platform["queue_timeout_seconds"], (
        "the window is at or past the platform's own timeout, so it would no longer be a "
        "skepticism threshold - it would be the platform's deadline, misquoted")
    assert (platform["queue_timeout_seconds"] // doc["window_seconds"]) == 72, (
        "the ratio recorded in `relation` no longer matches the two numbers")
    assert "/72" in platform["relation"], platform["relation"]


def test_the_window_rests_on_three_measurements_and_says_it_is_not_wider_than_them():
    """3600 s was never measured; the widest observation is 914 s.

    The window is allowed to be wider than the data - a threshold has to leave room - but
    it is not allowed to be wider than the data *silently*. This asserts both facts: three
    measurements are on file, and the document admits there is nothing outside the window.
    """
    doc = _window_doc()
    runs = [row["run"] for row in doc["measured"]]
    assert runs == ["48158889935", "48333622025", "48410666734"], runs
    widest = max(row["queued_seconds"] for row in doc["measured"])
    assert doc["window_seconds"] > widest, "a measurement sits outside the window it justifies"
    assert doc["window_seconds"] - widest < widest, (
        "the window is more than double the widest observation (%d s over %d s), which is "
        "headroom the data does not support" % (doc["window_seconds"] - widest, widest))
    assert "outside" in doc["why"] or "no measurement" in doc["why"], (
        "the document does not say that nothing has been seen beyond the window")


def test_the_measured_queue_time_is_judged_and_a_longer_one_is_red():
    """914 s (run 48333622025) is under the declared window; 1201 s is over it."""
    job = {"name": "test-macos", "conclusion": "cancelled", "runner_name": "",
           "started_at": "2026-12-09T15:13:43Z", "completed_at": "2026-12-09T15:28:57Z"}
    assert job_verdicts.classify(job) == (
        "not-judged", "cancelled with no runner named (914s in the queue) - the commit was "
        "never run here")
    longer = dict(job, completed_at="2026-12-09T16:13:44Z")  # 3601 s: over any window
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
