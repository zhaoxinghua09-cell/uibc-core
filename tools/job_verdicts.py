"""Turn a workflow run's job list into a verdict a person does not have to eyeball.

Round 61. Round 60's push produced run 48158889935: 19 `success`, 3 `skipped`, and
one `test-macos` that GitHub reported as `cancelled` with an empty `runner_name`
after exactly fifteen minutes in the queue. The tree was not judged on macOS at all,
yet the run's conclusion was `failure` - and the only way to tell "the code is red"
from "no machine ever ran the code" was to open the job and look at `runner_name`.

That difference is not cosmetic. A cancelled-for-no-runner job must not be spent as
evidence of either a pass or a regression. This tool reads the jobs JSON (the answer
from `/actions/runs/<id>/jobs`) and sorts every job into one of:

  green            success
  declared-skip    skipped, and named on the command line as a skip by design
  not-judged       cancelled without ever having a runner, or no conclusion yet
  red              failure / timed_out, or cancelled after a runner had it
  unjustified-skip skipped without being named on the command line

Round 63: a red job is named by the step that failed. The API's jobs answer carries each
step's number, name and conclusion, so "which step was red" does not need the log endpoint
(that needs a cross-domain approval and timed out twice). The `needs` view inside the
workflow carries no steps and no runner names, and the tool says so instead of guessing.

Exit codes follow the repository's habit: 0 all green, 3 something could not be judged
(a skip or a runner that never came), 1 something is red. A run that is `failure`
only because nobody ran it therefore reports 3, not 1 - "cannot judge" is its own
answer and does not borrow the word "regression".

Input: a file holding either the API answer (an object with `jobs`) or a bare list of
jobs. No network, no token: the machine that holds the token checks the JSON to disk.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# A cancelled job that never had a runner, or one that ended inside this window,
# is a statement about the queue rather than about the commit. Measured on
# 48158889935: started 20:53:20Z, completed 21:08:21Z, runner_name "".
#
# Round 71: the number is no longer only a constant in this file. It lives in
# docs/queue-window.json with the reasoning beside it, and the constant is the fallback
# for a tree that does not carry the document. A threshold that decides whether a red run
# is "cannot judge" or "regression" has to be a thing a reader can find and date.
#
# Round 75: the constant used to read 3600 while the document said the same, so nothing
# noticed that neither number had been measured - the widest observation was 914 s.
# Both moved to 1200 together, and a test now asserts they are equal, so the fallback
# cannot quietly become a second answer.
NO_RUNNER_WINDOW_S = 1200
QUEUE_WINDOW = Path(__file__).resolve().parent.parent / "docs" / "queue-window.json"


WINDOW_FACTOR = 1.3
WINDOW_STEP = 100


def derive_window(measurements) -> int:
    """The window the measurements imply, rather than a number somebody liked.

    Round 75 cut the window from 3600 s to 1200 s and wrote that the new number sat
    286 s above the widest observation. True, and still a choice: 1200 is round, 1188
    is not. So the rule is written down and made executable - ceiling of 1.3 x the
    widest measurement to the next hundred. Round 76 keeps `queue_window()` honest by
    recomputing the document's number from the document's own measurements and
    refusing to answer when they disagree.
    """
    widest = max(int(row["queued_seconds"]) for row in measurements)
    scaled = WINDOW_FACTOR * widest
    return int(-(-scaled // WINDOW_STEP) * WINDOW_STEP)


def queue_window() -> tuple:
    """(seconds, source). The declared number if the document is there, else the constant."""
    try:
        doc = json.loads(QUEUE_WINDOW.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return NO_RUNNER_WINDOW_S, "built-in constant"
    seconds = doc.get("window_seconds")
    if not isinstance(seconds, int) or seconds <= 0 or not doc.get("why"):
        raise SystemExit("JOB-VERDICTS: docs/queue-window.json needs a positive integer "
                         "`window_seconds` and a `why`")
    if doc.get("derived") is not None:
        computed = derive_window(doc.get("measured") or [])
        if computed != seconds:
            raise SystemExit("JOB-VERDICTS: docs/queue-window.json says %d s, but its own "
                             "measurements derive %d s - the rule and the number disagree"
                             % (seconds, computed))
    return seconds, str(QUEUE_WINDOW)


def _jobs(raw) -> list:
    if isinstance(raw, dict):
        for key in ("jobs", "workflow_jobs"):
            if key in raw:
                return raw[key]
        raise SystemExit("JOB-VERDICTS: the JSON has no `jobs` list")
    if isinstance(raw, list):
        return raw
    raise SystemExit("JOB-VERDICTS: expected an object with `jobs` or a list")


def _drop(jobs: list, ignored: list) -> list:
    """Remove jobs that must not be counted - in practice, the judge itself.

    A run whose code is red has a red `verdict` job too (exit 1 is a failure by design), so
    the API dump of that run lists N+1 red jobs. Counting the tool's own job would make the
    number depend on the tool, which is the one number it must not depend on.
    """
    if not ignored:
        return jobs
    return [j for j in jobs if j.get("name") not in ignored]


def _seconds(job: dict):
    a, b = job.get("started_at"), job.get("completed_at")
    if not a or not b:
        return None
    from datetime import datetime
    try:
        t0 = datetime.fromisoformat(a.replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(b.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t1 - t0).total_seconds()


def _failed_step(job: dict):
    """The first step that did not pass, as (number, name), when the dump carries steps.

    The API's jobs answer includes each step's number, name and conclusion - that is
    available without downloading a log. Round 62 recorded that a red job's *reason*
    was out of reach (the log endpoint needs a cross-domain approval); the step name
    is not: `--from-needs` has no steps at all, but the API view does.
    """
    for step in job.get("steps") or []:
        if step.get("conclusion") in ("failure", "timed_out", "startup_failure", "cancelled"):
            name = step.get("name") or "(unnamed step)"
            return step.get("number"), name
    return None, None


def classify(job: dict, window: int | None = None) -> tuple:
    """(verdict, why). Verdict is one of green / not-judged / red / unjustified-skip."""
    conclusion = job.get("conclusion") or job.get("status") or "pending"
    if conclusion == "success":
        return "green", ""
    if conclusion == "skipped":
        return "unjustified-skip", "skipped, and not named on the command line"
    if conclusion in ("failure", "timed_out", "startup_failure"):
        number, name = _failed_step(job)
        if name:
            return "red", "conclusion %s at step %s: %s" % (conclusion, number, name)
        return "red", "conclusion %s" % conclusion
    if conclusion == "cancelled":
        runner = (job.get("runner_name") or "").strip()
        took = _seconds(job)
        if not runner:
            # Either it never got a machine, or it had one that GitHub will not name.
            if took is None:
                # Seen from `needs` inside the workflow: no times at all.
                return "not-judged", ("cancelled and no runner is named - the commit was never "
                                      "run here (this view carries no times)")
            if took <= (NO_RUNNER_WINDOW_S if window is None else window):
                return "not-judged", ("cancelled with no runner named (%.0fs in the queue) - "
                                      "the commit was never run here" % took)
            return "red", ("cancelled with no runner named after %.0fs - too long to be a queue"
                           % took)
        return "red", "cancelled after a runner (%s) had it" % runner
    return "not-judged", "status %s, no conclusion yet" % conclusion


def verdicts(jobs: list, expected_skips: list, window: int | None = None) -> dict:
    rows = []
    for job in jobs:
        verdict, why = classify(job, window)
        if verdict == "unjustified-skip" and job.get("name") in expected_skips:
            verdict, why = "declared-skip", "skip declared on the command line"
        number, _ = _failed_step(job) if verdict == "red" else (None, None)
        rows.append({"job": job.get("name"), "conclusion": job.get("conclusion"),
                     "runner": (job.get("runner_name") or "") or None,
                     "step": number, "verdict": verdict, "why": why})
    counts = {}
    for r in rows:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    if counts.get("red") or counts.get("unjustified-skip"):
        code = 1
    elif counts.get("not-judged"):
        code = 3
    else:
        code = 0
    return {"schema": "uibc-job-verdicts/1", "jobs": len(rows), "counts": counts,
            "code": code, "rows": rows}


def run_reading(conclusion, counts: dict) -> dict:
    """Round 71: the platform colours a run, and the jobs say whether anything failed.

    Round 70's run 48333622025 is `failure` with 20 success, 3 declared-skip and one
    cancelled leg that ran no step at all. Every step that ran passed. The two statements
    are both true and they are not the same statement, so the tool now writes both down
    and says whether they agree, instead of leaving a reader to notice.
    """
    red = counts.get("red", 0)
    unjust = counts.get("unjustified-skip", 0)
    not_judged = counts.get("not-judged", 0)
    if not conclusion:
        return {"conclusion": None, "red_jobs": red, "not_judged_jobs": not_judged,
                "agreement": "unknown", "reading": "no run conclusion was supplied"}
    green = conclusion == "success"
    if green and not (red or unjust):
        return {"conclusion": conclusion, "red_jobs": red, "not_judged_jobs": not_judged,
                "agreement": "agree", "reading": "the run is green and no job failed"}
    if green:
        return {"conclusion": conclusion, "red_jobs": red, "not_judged_jobs": not_judged,
                "agreement": "disagree",
                "reading": ("the run is green while %d job(s) failed or were skipped without "
                            "a reason - the platform's colour is not a verdict on the code"
                            % (red + unjust))}
    if red or unjust:
        return {"conclusion": conclusion, "red_jobs": red, "not_judged_jobs": not_judged,
                "agreement": "agree",
                "reading": "the run is not green and %d job(s) failed" % (red + unjust)}
    return {"conclusion": conclusion, "red_jobs": 0, "not_judged_jobs": not_judged,
            "agreement": "platform-only",
            "reading": ("the run is `%s` while no job failed: the colour came from %d job(s) "
                        "that never ran" % (conclusion, not_judged))}


def possible_run_colours(counts: dict) -> dict:
    """Which run conclusions the jobs themselves make possible - round 79.

    The payload in a fixture is `/runs/<id>/jobs`, which carries jobs and not the run's
    own colour. So every `agreement` this project prints is "the jobs" against "a
    conclusion somebody wrote beside them", and until round 79 the fixtures left that
    half of the comparison unexamined: the tests passed `run_reading("success", ...)`
    because the round that took the payload had seen a green run page.

    This function turns the payload into a *constraint* on the colour, which is as far
    as the bytes can reach:

      a run with a red job cannot be `success`   (the platform colours it red)
      a run with a leg that never got a machine cannot be `success`
      a run where every job is green or a declared skip cannot be `failure`

    So a fixture can be checked for "the conclusion we claim is at least possible",
    which catches the case that matters - a claim invented for a tree where it could
    not have happened - without pretending the payload confirms it.
    """
    red = counts.get("red", 0) + counts.get("unjustified-skip", 0)
    not_judged = counts.get("not-judged", 0)
    return {
        "success": red == 0 and not_judged == 0,
        "failure": red > 0 or not_judged > 0,
        "cancelled": not_judged > 0,
        "based_on": {"red": red, "not_judged": not_judged},
    }


def render(doc: dict) -> str:  # noqa: C901 - one linear walk over the counts
    head = "JOB-VERDICTS: %d job(s) - %s" % (
        doc["jobs"], ", ".join("%s %d" % (k, v) for k, v in sorted(doc["counts"].items())))
    if doc["code"] == 0:
        head += " | every job passed%s" % (
            "" if not doc["counts"].get("declared-skip")
            else " (and %d skipped by declaration, which is not a pass)" % doc["counts"]["declared-skip"])
    elif doc["code"] == 3:
        head += " | cannot judge: something was skipped or never got a machine"
    else:
        head += " | RED: at least one job failed or was skipped without a reason"
    # Round 65: the note also belongs in the line a reader keeps, not only on stderr.
    # A "red 7" that includes the judge is a different sentence from a "red 7" about code.
    if doc.get("judge_in_dump") and "verdict" not in doc.get("ignored", []):
        head += " | the judge is in this dump and is being counted"
    lines = [head]
    run = doc.get("run")
    if run and run.get("conclusion"):
        lines.append("  RUN %-10s %s" % (run["conclusion"], run["reading"]))
    for r in doc["rows"]:
        if r["verdict"] in ("green", "declared-skip"):
            continue
        lines.append("  %-16s %-12s %s%s" % (r["verdict"], r["conclusion"] or "-", r["job"],
                                             (" - " + r["why"]) if r["why"] else ""))
    return "\n".join(lines)


def from_needs(raw: dict) -> list:
    """Turn GitHub's `toJSON(needs)` into the same shape the API answers with.

    Inside a workflow the only view of the other jobs is `needs.<id>.result`. It
    carries no runner name, which is exactly the field round 60 had to open the API
    for - so a cancellation seen from here is `not-judged`, and this function says why
    rather than pretending the two views are the same.
    """
    jobs = []
    for name, value in raw.items():
        result = value.get("result") if isinstance(value, dict) else value
        jobs.append({"name": name, "conclusion": result, "runner_name": ""})
    return jobs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?", help="jobs JSON: the API answer, or a bare list of jobs")
    ap.add_argument("--from-needs", metavar="FILE",
                    help="a file holding `toJSON(needs)`: {job: {result: ...}}")
    ap.add_argument("--expect-skip", action="append", default=[], metavar="JOB",
                    help="a job whose skip is by design (PR-only, dispatch-only, schedule-only)")
    ap.add_argument("--declare-from", metavar="FILE",
                    help="a declarations file (docs/volatile-jobs.json): every job listed there "
                         "is treated as an expected skip. A table that lives in the repository can "
                         "be reviewed and dated; three flags in a Makefile recipe cannot.")
    ap.add_argument("--ignore", action="append", default=[], metavar="JOB",
                    help="a job that must not be counted: the judge itself, when the dump "
                         "contains it (a red run otherwise reports red N+1 - its own verdict job)")
    ap.add_argument("--json", action="store_true", help="print the verdict document instead of the lines")
    ap.add_argument("--run-conclusion", metavar="RESULT",
                    help="the run's own conclusion from the API (`success`, `failure`, `cancelled`). "
                         "Without it the tool judges jobs only, and one thing stays unsaid: a run "
                         "can be `failure` while every job that ran passed")
    args = ap.parse_args()
    expected = list(args.expect_skip)
    declared_from = None
    if args.declare_from:
        table = json.loads(Path(args.declare_from).read_text(encoding="utf-8"))
        names = [row["job"] for row in table.get("jobs", [])]
        for row in table.get("jobs", []):
            if not row.get("why"):
                print("usage: every declared skip needs a `why` in %s" % args.declare_from,
                      file=sys.stderr)
                return 2
        expected += names
        declared_from = str(args.declare_from)
    if bool(args.path) == bool(args.from_needs):
        print("usage: job_verdicts.py <jobs.json> | --from-needs <needs.json>", file=sys.stderr)
        return 2
    if args.from_needs:
        raw_needs = json.loads(Path(args.from_needs).read_text(encoding="utf-8"))
        window, window_from = queue_window()
        doc = verdicts(_drop(from_needs(raw_needs), args.ignore), expected, window)
        doc["view"] = "needs"
        doc["ignored"] = sorted(args.ignore)
        doc["view_note"] = ("seen from inside the workflow: no runner name and no step name are "
                            "available here, so a cancelled job is judged not-judged, not red, "
                            "and a red one is named by its job only")
    else:
        raw = json.loads(Path(args.path).read_text(encoding="utf-8"))
        jobs = _jobs(raw)
        judge = [j for j in jobs if j.get("name") == "verdict"]
        window, window_from = queue_window()
        doc = verdicts(_drop(jobs, args.ignore), expected, window)
        doc["view"] = "api"
        doc["ignored"] = sorted(args.ignore)
        # Round 64: the count must not be able to include the tool that wrote it. Say so
        # where it happens rather than in a comment nobody reads: a red run's dump carries
        # a red `verdict` job, and "red 7" with one of them being the judge looks exactly
        # like "red 7" without. The note does not change the number - the caller does.
        doc["judge_in_dump"] = bool(judge)
        if judge and "verdict" not in args.ignore:
            print("note: this dump contains the `verdict` job (the judge itself: %s).\n"
                  "      Counting it makes the tool's own verdict part of the evidence; pass\n"
                  "      --ignore verdict when the question is about the code."
                  % (judge[0].get("conclusion") or "pending"), file=sys.stderr)
    doc["queue_window_seconds"] = window
    doc["queue_window_from"] = window_from
    doc["run"] = run_reading(args.run_conclusion, doc["counts"])
    if declared_from:
        doc["declared_from"] = declared_from
        doc["declared_jobs"] = sorted(set(expected))
    print(json.dumps(doc, indent=2, sort_keys=True) if args.json else render(doc))
    return doc["code"]


if __name__ == "__main__":
    sys.exit(main())
