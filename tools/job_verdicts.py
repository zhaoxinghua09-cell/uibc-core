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
NO_RUNNER_WINDOW_S = 3600


def _jobs(raw) -> list:
    if isinstance(raw, dict):
        for key in ("jobs", "workflow_jobs"):
            if key in raw:
                return raw[key]
        raise SystemExit("JOB-VERDICTS: the JSON has no `jobs` list")
    if isinstance(raw, list):
        return raw
    raise SystemExit("JOB-VERDICTS: expected an object with `jobs` or a list")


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


def classify(job: dict) -> tuple:
    """(verdict, why). Verdict is one of green / not-judged / red / unjustified-skip."""
    conclusion = job.get("conclusion") or job.get("status") or "pending"
    if conclusion == "success":
        return "green", ""
    if conclusion == "skipped":
        return "unjustified-skip", "skipped, and not named on the command line"
    if conclusion in ("failure", "timed_out", "startup_failure"):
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
            if took <= NO_RUNNER_WINDOW_S:
                return "not-judged", ("cancelled with no runner named (%.0fs in the queue) - "
                                      "the commit was never run here" % took)
            return "red", ("cancelled with no runner named after %.0fs - too long to be a queue"
                           % took)
        return "red", "cancelled after a runner (%s) had it" % runner
    return "not-judged", "status %s, no conclusion yet" % conclusion


def verdicts(jobs: list, expected_skips: list) -> dict:
    rows = []
    for job in jobs:
        verdict, why = classify(job)
        if verdict == "unjustified-skip" and job.get("name") in expected_skips:
            verdict, why = "declared-skip", "skip declared on the command line"
        rows.append({"job": job.get("name"), "conclusion": job.get("conclusion"),
                     "runner": (job.get("runner_name") or "") or None,
                     "verdict": verdict, "why": why})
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


def render(doc: dict) -> str:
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
    lines = [head]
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
    ap.add_argument("--json", action="store_true", help="print the verdict document instead of the lines")
    args = ap.parse_args()
    if bool(args.path) == bool(args.from_needs):
        print("usage: job_verdicts.py <jobs.json> | --from-needs <needs.json>", file=sys.stderr)
        return 2
    if args.from_needs:
        raw_needs = json.loads(Path(args.from_needs).read_text(encoding="utf-8"))
        doc = verdicts(from_needs(raw_needs), args.expect_skip)
        doc["view"] = "needs"
        doc["view_note"] = ("seen from inside the workflow: no runner name is available here, "
                            "so a cancelled job is judged not-judged, not red")
    else:
        raw = json.loads(Path(args.path).read_text(encoding="utf-8"))
        doc = verdicts(_jobs(raw), args.expect_skip)
        doc["view"] = "api"
    print(json.dumps(doc, indent=2, sort_keys=True) if args.json else render(doc))
    return doc["code"]


if __name__ == "__main__":
    sys.exit(main())
